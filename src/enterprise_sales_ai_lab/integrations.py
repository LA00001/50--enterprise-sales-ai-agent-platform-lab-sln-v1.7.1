from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def module_ready(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def status():
    return [
        {"name": "REST API", "protocol": "HTTP/JSON", "ready": True, "mode": "core", "contract": "contracts/openapi/enterprise-sales-agent.yaml"},
        {"name": "Server-Sent Events", "protocol": "SSE", "ready": True, "mode": "core", "endpoint": "/api/runs/{run_id}/stream"},
        {"name": "OpenAI-compatible LLM", "protocol": "HTTP/JSON", "ready": True, "mode": "core_adapter", "file": "src/enterprise_sales_ai_lab/llm.py"},
        {"name": "WebSocket gateway", "protocol": "WS", "ready": module_ready("fastapi"), "mode": "optional", "file": "services/fastapi_gateway.py"},
        {"name": "gRPC service", "protocol": "HTTP/2 protobuf", "ready": module_ready("grpc") and (ROOT / "services/generated/agent_orchestrator_pb2.py").exists(), "mode": "optional", "file": "services/grpc_service.py"},
        {"name": "Kafka", "protocol": "event streaming", "ready": module_ready("aiokafka"), "mode": "optional", "file": "services/kafka_worker.py"},
        {"name": "RabbitMQ", "protocol": "AMQP", "ready": module_ready("aio_pika"), "mode": "optional", "file": "services/rabbitmq_worker.py"},
        {"name": "TaskIQ", "protocol": "distributed task queue", "ready": module_ready("taskiq"), "mode": "optional", "file": "services/taskiq_worker.py"},
        {"name": "PostgreSQL", "protocol": "SQL", "ready": module_ready("psycopg"), "mode": "optional", "schema": "deploy/postgres/schema.sql"},
        {"name": "OpenTelemetry", "protocol": "OTLP", "ready": module_ready("opentelemetry"), "mode": "optional"},
        {"name": "LangGraph", "protocol": "agent graph", "ready": module_ready("langgraph"), "mode": "optional", "file": "src/enterprise_sales_ai_lab/langgraph_runtime.py"},
    ]
