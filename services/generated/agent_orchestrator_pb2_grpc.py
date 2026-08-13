# Generated-compatible gRPC bindings for agent_orchestrator.proto.
import grpc
from . import agent_orchestrator_pb2 as agent__orchestrator__pb2


class AgentOrchestratorStub:
    def __init__(self, channel):
        self.SubmitRun = channel.unary_unary(
            "/enterprise.sales.agent.v1.AgentOrchestrator/SubmitRun",
            request_serializer=agent__orchestrator__pb2.SubmitRunRequest.SerializeToString,
            response_deserializer=agent__orchestrator__pb2.RunAccepted.FromString,
        )
        self.GetRun = channel.unary_unary(
            "/enterprise.sales.agent.v1.AgentOrchestrator/GetRun",
            request_serializer=agent__orchestrator__pb2.GetRunRequest.SerializeToString,
            response_deserializer=agent__orchestrator__pb2.RunRecord.FromString,
        )
        self.StreamRun = channel.unary_stream(
            "/enterprise.sales.agent.v1.AgentOrchestrator/StreamRun",
            request_serializer=agent__orchestrator__pb2.GetRunRequest.SerializeToString,
            response_deserializer=agent__orchestrator__pb2.AgentEvent.FromString,
        )


class AgentOrchestratorServicer:
    async def SubmitRun(self, request, context):
        raise NotImplementedError()
    async def GetRun(self, request, context):
        raise NotImplementedError()
    async def StreamRun(self, request, context):
        raise NotImplementedError()


def add_AgentOrchestratorServicer_to_server(servicer, server):
    rpc_method_handlers = {
        "SubmitRun": grpc.unary_unary_rpc_method_handler(
            servicer.SubmitRun,
            request_deserializer=agent__orchestrator__pb2.SubmitRunRequest.FromString,
            response_serializer=agent__orchestrator__pb2.RunAccepted.SerializeToString,
        ),
        "GetRun": grpc.unary_unary_rpc_method_handler(
            servicer.GetRun,
            request_deserializer=agent__orchestrator__pb2.GetRunRequest.FromString,
            response_serializer=agent__orchestrator__pb2.RunRecord.SerializeToString,
        ),
        "StreamRun": grpc.unary_stream_rpc_method_handler(
            servicer.StreamRun,
            request_deserializer=agent__orchestrator__pb2.GetRunRequest.FromString,
            response_serializer=agent__orchestrator__pb2.AgentEvent.SerializeToString,
        ),
    }
    generic_handler = grpc.method_handlers_generic_handler(
        "enterprise.sales.agent.v1.AgentOrchestrator", rpc_method_handlers
    )
    server.add_generic_rpc_handlers((generic_handler,))
