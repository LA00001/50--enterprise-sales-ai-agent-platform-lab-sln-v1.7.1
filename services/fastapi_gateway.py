"""Optional FastAPI REST + WebSocket gateway. Core UI does not require it."""
from __future__ import annotations
import asyncio
from enterprise_sales_ai_lab.application import EnterpriseSalesApplication

def create_app():
    from fastapi import FastAPI,WebSocket
    app=FastAPI(title='Enterprise Sales AI Agent Gateway',version='1.6.8');lab=EnterpriseSalesApplication()
    @app.get('/health')
    async def health():return lab.health()
    @app.post('/runs')
    async def runs(payload:dict):return lab.submit(payload)
    @app.websocket('/ws/runs/{run_id}')
    async def stream(ws:WebSocket,run_id:str):
        await ws.accept();sent=0
        while True:
            row=lab.store.get(run_id)
            if row is None:await ws.send_json({'error':'not_found'});break
            for event in row.get('events',[])[sent:]:await ws.send_json(event);sent+=1
            if row['status'] in {'completed','failed'}:await ws.send_json({'event_type':'terminal','status':row['status']});break
            await asyncio.sleep(.25)
        await ws.close()
    return app
app=create_app()
