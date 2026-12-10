"""serve_and_run with a fake model server started as a real subprocess (no vLLM, no GPU): it waits for the server,
builds dev items from the templates, scores them, writes the result and stops the server."""
import json
import socket
import subprocess
import sys

import pytest

from tastealign.eval import serve_and_run as sr

FAKE = r'''
import json, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
time.sleep(1.0)                                    # like a real server: not ready at once
class H(BaseHTTPRequestHandler):
    def _send(self, obj):
        b = json.dumps(obj).encode(); self.send_response(200); self.send_header("Content-Type", "application/json")
        self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        self._send({"data": [{"id": "fake"}]})
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self._send({"choices": [{"message": {"role": "assistant", "content": "Applying (for you): vegan\nDish: Dal\nIngredients: lentils, rice"}}]})
    def log_message(self, *a): pass
HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
'''


def _free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def test_server_command_is_vllm_openai_server():
    cmd = sr.server_command("Qwen/Qwen3-4B-Instruct-2507", 8000, 4096, 1, 0.85)
    assert cmd[1:3] == ["-m", "vllm.entrypoints.openai.api_server"] and "--seed" in cmd and "1" in cmd


def test_serves_scores_and_stops(tmp_path):
    port = _free_port()
    script = tmp_path / "fake.py"; script.write_text(FAKE)
    out = tmp_path / "res.json"
    rc = sr.main(["--model", "fake", "--dev-items", "6", "--port", str(port), "--wait", "30", "--out", str(out)],
                 server_cmd=[sys.executable, str(script), str(port)])
    assert rc == 0
    res = json.loads(out.read_text())
    assert res["summary"]["n"] == 6 and len(res["items"]) == 6
    with pytest.raises(OSError):                     # the server was stopped
        socket.create_connection(("127.0.0.1", port), timeout=1)


def test_a_server_that_dies_is_reported(tmp_path):
    with pytest.raises(RuntimeError, match="exited"):
        sr.main(["--model", "x", "--dev-items", "2", "--port", str(_free_port()), "--wait", "20", "--out", str(tmp_path / "o.json")],
                server_cmd=[sys.executable, "-c", "raise SystemExit(3)"])
