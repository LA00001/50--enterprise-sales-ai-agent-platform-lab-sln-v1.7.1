from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any


class EventBus:
    backend = "in_memory"

    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    async def publish(self, event: dict[str, Any]) -> None:
        self.events.append(dict(event))

    async def close(self) -> None:
        return None

    def status(self) -> dict[str, Any]:
        return {"backend": self.backend, "ready": True, "mode": "local", "published": len(self.events)}


class KafkaEventBus(EventBus):
    backend = "kafka"

    def __init__(self, bootstrap: str, topic: str = "sales-agent-events"):
        super().__init__()
        self.bootstrap = bootstrap
        self.topic = topic
        self._producer = None
        self._lock = asyncio.Lock()

    async def _get_producer(self):
        async with self._lock:
            if self._producer is None:
                from aiokafka import AIOKafkaProducer

                self._producer = AIOKafkaProducer(
                    bootstrap_servers=self.bootstrap,
                    enable_idempotence=True,
                    acks="all",
                    value_serializer=lambda row: json.dumps(row, ensure_ascii=False).encode("utf-8"),
                )
                await self._producer.start()
            return self._producer

    async def publish(self, event: dict[str, Any]) -> None:
        producer = await self._get_producer()
        await producer.send_and_wait(self.topic, event, key=str(event.get("run_id", "")).encode("utf-8"))

    async def close(self) -> None:
        if self._producer is not None:
            await self._producer.stop()
            self._producer = None

    def status(self) -> dict[str, Any]:
        try:
            import aiokafka  # noqa: F401

            return {"backend": self.backend, "ready": True, "mode": "optional", "bootstrap": self.bootstrap, "topic": self.topic}
        except ImportError:
            return {"backend": self.backend, "ready": False, "mode": "optional", "reason": "aiokafka_not_installed"}


class RabbitEventBus(EventBus):
    backend = "rabbitmq"

    def __init__(self, url: str, exchange_name: str = "sales.agent.events"):
        super().__init__()
        self.url = url
        self.exchange_name = exchange_name
        self._connection = None
        self._channel = None
        self._exchange = None
        self._lock = asyncio.Lock()

    async def _get_exchange(self):
        async with self._lock:
            if self._exchange is None:
                import aio_pika

                self._connection = await aio_pika.connect_robust(self.url)
                self._channel = await self._connection.channel(publisher_confirms=True)
                self._exchange = await self._channel.declare_exchange(self.exchange_name, aio_pika.ExchangeType.TOPIC, durable=True)
            return self._exchange

    async def publish(self, event: dict[str, Any]) -> None:
        import aio_pika

        exchange = await self._get_exchange()
        message = aio_pika.Message(
            json.dumps(event, ensure_ascii=False).encode("utf-8"),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            correlation_id=str(event.get("run_id", "")),
        )
        await exchange.publish(message, routing_key=str(event.get("event_type", "sales.agent.event")))

    async def close(self) -> None:
        if self._connection is not None:
            await self._connection.close()
            self._connection = self._channel = self._exchange = None

    def status(self) -> dict[str, Any]:
        try:
            import aio_pika  # noqa: F401

            return {"backend": self.backend, "ready": True, "mode": "optional", "exchange": self.exchange_name}
        except ImportError:
            return {"backend": self.backend, "ready": False, "mode": "optional", "reason": "aio_pika_not_installed"}


class ReliableEventBus:
    """Outbox wrapper: broker errors never destroy the business workflow."""

    def __init__(self, inner: EventBus, outbox_path: Path):
        self.inner = inner
        self.backend = f"reliable:{inner.backend}"
        self.outbox_path = outbox_path
        self.outbox_path.parent.mkdir(parents=True, exist_ok=True)
        self.failed_publications = 0

    async def publish(self, event: dict[str, Any]) -> None:
        try:
            await self.inner.publish(event)
        except Exception as exc:
            self.failed_publications += 1
            row = {"event": event, "error": f"{type(exc).__name__}: {exc}"}
            await asyncio.to_thread(self._append, row)

    def _append(self, row: dict[str, Any]) -> None:
        with self.outbox_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")

    async def close(self) -> None:
        await self.inner.close()

    def status(self) -> dict[str, Any]:
        base = self.inner.status()
        return {
            **base,
            "wrapper": "disk_outbox",
            "outbox_path": str(self.outbox_path),
            "failed_publications": self.failed_publications,
        }
