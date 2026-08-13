"""RabbitMQ worker with explicit ack/nack and durable dead-letter routing."""
from __future__ import annotations

import asyncio
import json
import os

from enterprise_sales_ai_lab.application import EnterpriseSalesApplication


async def run():
    import aio_pika

    url = os.getenv("RABBITMQ_URL", "amqp://guest:guest@127.0.0.1/")
    connection = await aio_pika.connect_robust(url)
    channel = await connection.channel()
    await channel.set_qos(prefetch_count=int(os.getenv("RABBIT_PREFETCH", "8")))
    dlx = await channel.declare_exchange("sales.agent.dlx", aio_pika.ExchangeType.TOPIC, durable=True)
    exchange = await channel.declare_exchange("sales.agent.commands", aio_pika.ExchangeType.TOPIC, durable=True)
    queue = await channel.declare_queue(
        "sales.agent.run.v1",
        durable=True,
        arguments={"x-dead-letter-exchange": dlx.name},
    )
    await queue.bind(exchange, routing_key="run.submit")
    app = EnterpriseSalesApplication()

    async def handle(message: aio_pika.IncomingMessage):
        async with message.process(requeue=False):
            payload = json.loads(message.body.decode("utf-8"))
            app.submit(payload)

    await queue.consume(handle)
    print("RabbitMQ worker is ready", flush=True)
    try:
        await asyncio.Future()
    finally:
        app.close()
        await connection.close()


if __name__ == "__main__":
    asyncio.run(run())
