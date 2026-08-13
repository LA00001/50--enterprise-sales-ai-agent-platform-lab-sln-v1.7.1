# Generated-compatible protobuf module for contracts/proto/agent_orchestrator.proto.
from google.protobuf import descriptor_pb2 as _descriptor_pb2
from google.protobuf import descriptor_pool as _descriptor_pool
from google.protobuf import symbol_database as _symbol_database
from google.protobuf.internal import builder as _builder

_sym_db = _symbol_database.Default()
_file = _descriptor_pb2.FileDescriptorProto()
_file.name = "agent_orchestrator.proto"
_file.package = "enterprise.sales.agent.v1"
_file.syntax = "proto3"


def _message(name, fields):
    msg = _file.message_type.add(); msg.name = name
    for number, field_name, field_type in fields:
        field = msg.field.add(); field.name = field_name; field.number = number
        field.label = _descriptor_pb2.FieldDescriptorProto.LABEL_OPTIONAL
        field.type = field_type
    return msg


T = _descriptor_pb2.FieldDescriptorProto
_message("SubmitRunRequest", [
    (1, "account_id", T.TYPE_STRING), (2, "goal", T.TYPE_STRING),
    (3, "strategy", T.TYPE_STRING), (4, "idempotency_key", T.TYPE_STRING),
    (5, "max_discount_pct", T.TYPE_DOUBLE), (6, "runtime", T.TYPE_STRING),
])
_message("RunAccepted", [(1, "run_id", T.TYPE_STRING), (2, "status", T.TYPE_STRING), (3, "correlation_id", T.TYPE_STRING)])
_message("GetRunRequest", [(1, "run_id", T.TYPE_STRING)])
_message("RunRecord", [(1, "run_id", T.TYPE_STRING), (2, "status", T.TYPE_STRING), (3, "json_payload", T.TYPE_STRING)])
_message("AgentEvent", [
    (1, "event_id", T.TYPE_STRING), (2, "run_id", T.TYPE_STRING),
    (3, "event_type", T.TYPE_STRING), (4, "source", T.TYPE_STRING),
    (5, "json_payload", T.TYPE_STRING),
])

service = _file.service.add(); service.name = "AgentOrchestrator"
for name, input_type, output_type, server_streaming in [
    ("SubmitRun", ".enterprise.sales.agent.v1.SubmitRunRequest", ".enterprise.sales.agent.v1.RunAccepted", False),
    ("GetRun", ".enterprise.sales.agent.v1.GetRunRequest", ".enterprise.sales.agent.v1.RunRecord", False),
    ("StreamRun", ".enterprise.sales.agent.v1.GetRunRequest", ".enterprise.sales.agent.v1.AgentEvent", True),
]:
    method = service.method.add(); method.name = name; method.input_type = input_type; method.output_type = output_type; method.server_streaming = server_streaming

DESCRIPTOR = _descriptor_pool.Default().AddSerializedFile(_file.SerializeToString())
_builder.BuildMessageAndEnumDescriptors(DESCRIPTOR, globals())
_builder.BuildTopDescriptorsAndMessages(DESCRIPTOR, __name__, globals())
