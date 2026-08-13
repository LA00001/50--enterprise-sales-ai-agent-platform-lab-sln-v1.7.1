"""TaskIQ adapter backed by RabbitMQ.

Start with: ``taskiq worker services.taskiq_worker:broker``.
"""
from __future__ import annotations

import os
import time
from typing import Any

try:
    from taskiq import SimpleRetryMiddleware
    from taskiq_aio_pika import AioPikaBroker
except ImportError:  # allows core source inspection without enterprise extras
    AioPikaBroker = None

from enterprise_sales_ai_lab.application import EnterpriseSalesApplication


broker = (
    AioPikaBroker(os.getenv("RABBITMQ_URL", "amqp://guest:guest@127.0.0.1/"))
    .with_middlewares(SimpleRetryMiddleware(default_retry_count=3))
    if AioPikaBroker else None
)


if broker is not None:

    @broker.task(retry_on_error=True, max_retries=3)
    async def submit_sales_workflow(payload: dict[str, Any]) -> dict[str, Any]:
        app = EnterpriseSalesApplication()
        try:
            accepted = app.submit(payload)
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                row = app.store.get(accepted["run_id"])
                if row and row["status"] in {"completed", "failed"}:
                    return row
                await __import__("asyncio").sleep(0.2)
            raise TimeoutError("workflow_timeout")
        finally:
            app.close()
else:

    async def submit_sales_workflow(payload: dict[str, Any]) -> dict[str, Any]:
        del payload
        raise RuntimeError("Install requirements-enterprise.txt to enable TaskIQ")
