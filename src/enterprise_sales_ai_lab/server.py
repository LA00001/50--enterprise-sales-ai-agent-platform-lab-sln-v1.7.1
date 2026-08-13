from __future__ import annotations
import json,mimetypes,os,signal,threading,time,urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from .application import EnterpriseSalesApplication

class Server(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,address,handler,app):
        super().__init__(address,handler);self.app=app;self.app.control.set_server_port(self.server_address[1])

class Handler(BaseHTTPRequestHandler):
    server:Server
    def log_message(self,format,*args):
        # One UI poll per second made the useful model/agent evidence almost
        # impossible to find. Successful run polling remains represented by
        # run events; unexpected HTTP responses are still logged.
        message=format%args
        if self.command=='GET' and self.path.startswith('/api/runs/') and ' 200 ' in message:return
        self.server.app.logger.write('http',message=message)
    def _json(self,payload,status=200):
        data=json.dumps(payload,ensure_ascii=False,indent=2).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.end_headers();self._safe(data)
    def _safe(self,data):
        try:self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
    def _file(self,path:Path,download_name:str):
        self.send_response(200);self.send_header('Content-Type','application/zip')
        self.send_header('Content-Disposition',f'attachment; filename="{download_name}"')
        self.send_header('Content-Length',str(path.stat().st_size));self.send_header('Cache-Control','no-store');self.end_headers()
        try:
            with path.open('rb') as stream:
                while True:
                    chunk=stream.read(1024*1024)
                    if not chunk:break
                    self.wfile.write(chunk)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
    def _body(self):
        size=int(self.headers.get('Content-Length','0') or 0);return json.loads(self.rfile.read(size).decode() or '{}')
    def do_GET(self):
        parsed=urllib.parse.urlparse(self.path);path=parsed.path;q=urllib.parse.parse_qs(parsed.query);app=self.server.app
        try:
            if path=='/api/health':return self._json(app.health())
            if path=='/api/status':return self._json(app.status())
            if path=='/api/accounts':return self._json(app.list_accounts())
            if path=='/api/opportunities':return self._json(app.list_opportunities(q.get('account_id',[''])[0]))
            if path=='/api/runs':return self._json(app.store.list(int(q.get('limit',['50'])[0])))
            if path.startswith('/api/runs/') and path.endswith('/stream'):return self._sse(path.split('/')[3])
            if path.startswith('/api/runs/'):
                row=app.store.get(path.split('/')[3]);return self._json(row or {'error':'not_found'},200 if row else 404)
            if path=='/api/prompts':return self._json(app.prompts)
            if path=='/api/policies':return self._json(app.policies)
            if path=='/api/integrations':return self._json(app.status()['integrations'])
            if path=='/api/benchmark/latest':return self._json(app.latest_benchmark() or {'status':'not_run'})
            if path=='/api/metrics':return self._json(app.metrics.snapshot())
            if path=='/api/control/session':return self._json({'control_token':app.control.token,'expires':'process_lifetime'})
            if path=='/api/control/summary':return self._json(app.control.summary())
            if path=='/api/control/links':return self._json(app.control.links())
            if path=='/api/control/logs/catalog':
                self._require_control_token();return self._json(app.logs_catalog())
            if path=='/api/control/logs/export':
                self._require_control_token();archive=app.export_all_logs();return self._file(archive,archive.name)
            if path=='/api/matrix/3x3/latest':return self._json(app.latest_matrix())
            if path.startswith('/api/matrix/3x3/') and path.endswith('/export'):
                matrix_id=path.split('/')[4];archive=app.export_matrix(matrix_id);return self._file(archive,archive.name)
            if path.startswith('/api/matrix/3x3/'):
                matrix_id=path.split('/')[4];return self._json(app.get_matrix(matrix_id))
            if path=='/api/control/jobs':
                self._require_control_token();return self._json(app.control.list_jobs(int(q.get('limit',['30'])[0])))
            if path=='/api/control/gateway/status':
                self._require_control_token();return self._json(app.control.gateway_status())
            if path.startswith('/api/control/jobs/'):
                self._require_control_token();return self._json(app.control.get_job(path.rsplit('/',1)[-1]))
            if path=='/metrics':
                data=app.metrics.prometheus().encode();self.send_response(200);self.send_header('Content-Type','text/plain; version=0.0.4');self.send_header('Content-Length',str(len(data)));self.end_headers();return self._safe(data)
            return self._static(path)
        except PermissionError as exc:return self._json({'error':type(exc).__name__,'detail':str(exc)},403)
        except KeyError as exc:return self._json({'error':'not_found','detail':str(exc)},404)
        except ValueError as exc:return self._json({'error':type(exc).__name__,'detail':str(exc)},400)
        except Exception as exc:return self._json({'error':type(exc).__name__,'detail':str(exc)},500)
    def do_POST(self):
        app=self.server.app;path=urllib.parse.urlparse(self.path).path
        try:
            body=self._body()
            if path=='/api/runs':return self._json(app.submit(body),202)
            if path=='/api/matrix/3x3':return self._json(app.start_matrix(body),202)
            if path.startswith('/api/matrix/3x3/') and path.endswith('/stop'):
                return self._json(app.stop_matrix(path.split('/')[4]))
            if path=='/api/benchmark':return self._json(app.benchmark())
            if path=='/api/retrieval':return self._json(app.retriever.search(str(body.get('query','')),int(body.get('limit',5))))
            if path.startswith('/api/control/jobs/') and path.endswith('/cancel'):
                self._require_control_token();return self._json(app.control.cancel_job(path.split('/')[-2]))
            if path=='/api/control/jobs':
                self._require_control_token();return self._json(app.control.start_job(str(body.get('operation','')),body.get('params') or {}),202)
            if path=='/api/control/llm/discover':
                self._require_control_token();return self._json(app.control.discover_llm(body))
            if path=='/api/control/startup/attach':
                self._require_control_token();return self._json(app.control.auto_attach_existing_ai(body))
            if path=='/api/control/gateway/start':
                self._require_control_token();return self._json(app.control.start_gateway(body))
            if path=='/api/control/gateway/auto':
                self._require_control_token();return self._json(app.control.auto_configure_gateway(body))
            if path=='/api/control/gateway/stop':
                self._require_control_token();return self._json(app.control.stop_gateway())
            if path=='/api/control/llm/test':
                self._require_control_token();return self._json(app.control.test_llm(body,activate=False))
            if path=='/api/control/llm/activate':
                self._require_control_token();return self._json(app.control.test_llm(body,activate=True))
            if path=='/api/control/llm/reset':
                self._require_control_token();return self._json(app.control.reset_llm())
            if path=='/api/system/shutdown':
                cleanup=app.prepare_shutdown(release_ai=bool(body.get('release_ai',True)))
                self._json({'status':'stopping','cleanup':cleanup});threading.Thread(target=self.server.shutdown,daemon=True).start();return
            return self._json({'error':'not_found'},404)
        except PermissionError as exc:return self._json({'error':type(exc).__name__,'detail':str(exc)},403)
        except ValueError as exc:return self._json({'error':type(exc).__name__,'detail':str(exc)},400)
        except Exception as exc:return self._json({'error':type(exc).__name__,'detail':str(exc)},500)
    def _require_control_token(self):
        supplied=self.headers.get('X-Control-Token','')
        if not self.server.app.control.authorize(supplied):
            raise PermissionError('invalid_control_token')

    def _sse(self,run_id):
        self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Cache-Control','no-cache');self.send_header('Connection','keep-alive');self.end_headers();sent=0
        for _ in range(240):
            row=self.server.app.store.get(run_id)
            if not row:break
            events=row.get('events',[])
            for event in events[sent:]:
                self._safe(f"event: {event['event_type']}\ndata: {json.dumps(event,ensure_ascii=False)}\n\n".encode());sent+=1
            if row.get('status') in {'completed','failed','invalid_output'}:
                self._safe(f"event: terminal\ndata: {json.dumps({'status':row['status']})}\n\n".encode());break
            time.sleep(.25)
    def _static(self,path):
        web=self.server.app.settings.web_dir;rel='index.html' if path in {'','/'} else path.lstrip('/');target=(web/rel).resolve()
        if web.resolve() not in target.parents and target!=web.resolve():return self._json({'error':'invalid_path'},400)
        if not target.exists() or not target.is_file():return self._json({'error':'not_found'},404)
        data=target.read_bytes();self.send_response(200);self.send_header('Content-Type',mimetypes.guess_type(str(target))[0] or 'application/octet-stream');self.send_header('Content-Length',str(len(data)));self.end_headers();self._safe(data)

def serve(root:Path|None=None,host='127.0.0.1',port=8144):
    app=EnterpriseSalesApplication(root);server=Server((host,port),Handler,app);print(f'Enterprise Sales AI Agent Platform: http://{host}:{port}',flush=True)
    try:server.serve_forever()
    finally:server.server_close();app.close()
