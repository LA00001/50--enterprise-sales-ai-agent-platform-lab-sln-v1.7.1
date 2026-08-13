from __future__ import annotations

from pathlib import Path


def main() -> int:
    try:
        from grpc_tools import protoc
    except ImportError as exc:
        raise SystemExit("Install grpcio-tools from requirements-enterprise.txt") from exc
    root = Path(__file__).resolve().parents[1]
    proto_dir = root / "contracts" / "proto"
    output = root / "services" / "generated"
    output.mkdir(parents=True, exist_ok=True)
    (output / "__init__.py").touch()
    code = protoc.main(
        [
            "grpc_tools.protoc",
            f"-I{proto_dir}",
            f"--python_out={output}",
            f"--grpc_python_out={output}",
            str(proto_dir / "agent_orchestrator.proto"),
        ]
    )
    grpc_file = output / "agent_orchestrator_pb2_grpc.py"
    if grpc_file.exists():
        text = grpc_file.read_text(encoding="utf-8")
        text = text.replace("import agent_orchestrator_pb2 as", "from . import agent_orchestrator_pb2 as")
        grpc_file.write_text(text, encoding="utf-8")
    print(f"Generated gRPC stubs in {output}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
