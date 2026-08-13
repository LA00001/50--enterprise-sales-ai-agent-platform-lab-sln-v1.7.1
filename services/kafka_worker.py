"""Kafka command worker: consumes run commands and publishes accepted records."""
from __future__ import annotations

import asyncio
import json
import os

from enterprise_sales_ai_lab.application import EnterpriseSalesApplication


async def run():
    from aiokafka import AIOKafkaConsumer, AIOKafkaProducer

    bootstrap = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "127.0.0.1:9092")
    commands = os.getenv("KAFKA_COMMAND_TOPIC", "sales-agent-commands")
    accepted = os.getenv("KAFKA_ACCEPTED_TOPIC", "sales-agent-accepted")
    consumer = AIOKafkaConsumer(
        commands,
        bootstrap_servers=bootstrap,
        group_id=os.getenv("KAFKA_CONSUMER_GROUP", "sales-agent-workers-v1"),
        enable_auto_commit=False,
        auto_offset_reset="earliest",
        value_deserializer=lambda data: json.loads(data.decode("utf-8")),
    )
    producer = AIOKafkaProducer(
        bootstrap_servers=bootstrap,
        enable_idempotence=True,
        acks="all",
        value_serializer=lambda row: json.dumps(row, ensure_ascii=False).encode("utf-8"),
    )
    app = EnterpriseSalesApplication()
    await consumer.start()
    await producer.start()
    try:
        async for message in consumer:
            try:
                record = app.submit(message.value)
                await producer.send_and_wait(accepted, record, key=record["run_id"].encode("utf-8"))
                await consumer.commit()
            except Exception as exc:
                failure = {"command": message.value, "error": f"{type(exc).__name__}: {exc}"}
                await producer.send_and_wait(f"{commands}.dlq", failure)
                await consumer.commit()
    finally:
        app.close()
        await consumer.stop()
        await producer.stop()


if __name__ == "__main__":
    asyncio.run(run())
