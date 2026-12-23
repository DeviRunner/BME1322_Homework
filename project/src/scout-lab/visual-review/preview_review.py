"""Serve only this self-contained local review on a loopback-only port. Self-terminate after 6 minutes."""
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from time import monotonic

BODY=(Path(__file__).resolve().parents[2]/"Atlas-MRI-landmark-review.html").read_bytes()
class LocalView(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path!="/review" or self.headers.get("Host")!=f"127.0.0.1:{self.server.server_port}":
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length",str(len(BODY)))
        self.end_headers()
        self.wfile.write(BODY)

if __name__=="__main__":
    with ThreadingHTTPServer(("127.0.0.1",0),LocalView) as server:
        print("Preview at http://127.0.0.1:%s/review"%server.server_port,flush=True)
        server.timeout=1
        deadline=monotonic()+360
        try:
            while monotonic()<deadline:server.handle_request()
        except KeyboardInterrupt:pass

