import asyncio
import importlib.util
import shutil
import unittest

from common import make_app


@unittest.skipUnless(importlib.util.find_spec('grpc'), 'optional grpc dependency is not installed')
class TestGrpcOptional(unittest.TestCase):
    def test_submit_get_and_stream_over_real_grpc(self):
        import grpc
        from services.grpc_service import AgentOrchestratorService
        from services.generated import agent_orchestrator_pb2 as pb2
        from services.generated import agent_orchestrator_pb2_grpc as pb2_grpc

        app,temp=make_app()

        async def scenario():
            server=grpc.aio.server()
            implementation=AgentOrchestratorService(app,pb2)

            class Servicer(pb2_grpc.AgentOrchestratorServicer):
                async def SubmitRun(self,request,context): return await implementation.SubmitRun(request,context)
                async def GetRun(self,request,context): return await implementation.GetRun(request,context)
                async def StreamRun(self,request,context):
                    async for event in implementation.StreamRun(request,context): yield event

            pb2_grpc.add_AgentOrchestratorServicer_to_server(Servicer(),server)
            port=server.add_insecure_port('127.0.0.1:0')
            await server.start()
            channel=grpc.aio.insecure_channel(f'127.0.0.1:{port}')
            stub=pb2_grpc.AgentOrchestratorStub(channel)
            accepted=await stub.SubmitRun(pb2.SubmitRunRequest(account_id='acc-001',goal='Подготовить план пилота',strategy='parallel_reflection',runtime='custom_async',idempotency_key='grpc-test-1',max_discount_pct=8))
            self.assertTrue(accepted.run_id)
            final=None
            for _ in range(100):
                final=await stub.GetRun(pb2.GetRunRequest(run_id=accepted.run_id))
                if final.status in {'completed','failed'}: break
                await asyncio.sleep(.05)
            self.assertEqual(final.status,'completed')
            events=[]
            async for event in stub.StreamRun(pb2.GetRunRequest(run_id=accepted.run_id)):
                events.append(event.event_type)
            self.assertIn('run.completed',events)
            await channel.close();await server.stop(0)

        try:asyncio.run(scenario())
        finally:app.close();shutil.rmtree(temp,ignore_errors=True)
