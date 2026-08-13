"""Async gRPC adapter for the enterprise agent application.

Generate stubs once with ``python scripts/generate_grpc.py`` and start with
``python -m services.grpc_service``.
"""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any

from enterprise_sales_ai_lab.application import EnterpriseSalesApplication


def _load_stubs():
    try:
        from services.generated import agent_orchestrator_pb2 as pb2
        from services.generated import agent_orchestrator_pb2_grpc as pb2_grpc
    except ImportError as exc:
        raise RuntimeError("Generate gRPC stubs with: python scripts/generate_grpc.py") from exc
    return pb2, pb2_grpc


class AgentOrchestratorService:
    """Implementation is kept framework-light so its methods are unit-testable."""

    def __init__(self, app: EnterpriseSalesApplication, pb2: Any):
        self.app = app
        self.pb2 = pb2

    async def SubmitRun(self, request, context):  # noqa: N802
        try:
            row = self.app.submit(
                {
                    "account_id": request.account_id,
                    "goal": request.goal,
                    "strategy": request.strategy or "parallel_reflection",
                    "runtime": request.runtime or "custom_async",
                    "idempotency_key": request.idempotency_key,
                    "max_discount_pct": request.max_discount_pct or 8.0,
                }
            )
            return self.pb2.RunAccepted(
                run_id=row["run_id"],
                status=row["status"],
                correlation_id=row["correlation_id"],
            )
        except Exception as exc:
            if context is not None:
                import grpc

                await context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(exc))
            raise

    async def GetRun(self, request, context):  # noqa: N802
        row = self.app.store.get(request.run_id)
        if row is None:
            if context is not None:
                import grpc

                await context.abort(grpc.StatusCode.NOT_FOUND, "run_not_found")
            raise KeyError(request.run_id)
        return self.pb2.RunRecord(
            run_id=row["run_id"],
            status=row["status"],
            json_payload=json.dumps(row, ensure_ascii=False),
        )

    async def StreamRun(self, request, context):  # noqa: N802
        sent = 0
        while True:
            row = self.app.store.get(request.run_id)
            if row is None:
                return
            events = row.get("events", [])
            for event in events[sent:]:
                sent += 1
                yield self.pb2.AgentEvent(
                    event_id=event["event_id"],
                    run_id=event["run_id"],
                    event_type=event["event_type"],
                    source=event["source"],
                    json_payload=json.dumps(event, ensure_ascii=False),
                )
            if row.get("status") in {"completed", "failed"}:
                return
            await asyncio.sleep(0.2)


async def serve(address: str = "0.0.0.0:50051", root: Path | None = None):
    import grpc

    pb2, pb2_grpc = _load_stubs()
    app = EnterpriseSalesApplication(root)
    server = grpc.aio.server(options=(("grpc.max_concurrent_streams", 128),))
    implementation = AgentOrchestratorService(app, pb2)

    class Servicer(pb2_grpc.AgentOrchestratorServicer):
        SubmitRun = implementation.SubmitRun
        GetRun = implementation.GetRun
        StreamRun = implementation.StreamRun

    pb2_grpc.add_AgentOrchestratorServicer_to_server(Servicer(), server)
    server.add_insecure_port(address)
    await server.start()
    print(f"gRPC AgentOrchestrator listening on {address}", flush=True)
    try:
        await server.wait_for_termination()
    finally:
        app.close()


if __name__ == "__main__":
    asyncio.run(serve(os.getenv("GRPC_ADDRESS", "0.0.0.0:50051")))
