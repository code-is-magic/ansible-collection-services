# SPDX-License-Identifier: GPL-3.0-or-later
"""prove_mcp_app passes an app that works, fails each broken one at the right task, and prints no secret.

What exactly is wrong with an answer is tested in tests/unit/test_mcp_proof.py: here one case per
task is enough.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOST = "example.apps.example.test"
ADDRESS = "203.0.113.9"
# The case, what else it is given, the task that has to fail and what it has to say.
CASES = [
    ("works", {}, "passed", ""),
    ("no-secret", {"access_secret": ""}, "HARD GATE — what an optional check needs is given", ""),
    ("other-image", {"image": "registry.example/app:2"}, "Every container runs the image its definition pins", ""),
    ("not-ready", {}, "The app says that it is ready", ""),
    ("writes", {}, "Each path lists the tools it must, and none that it must not", "delete is served"),
    ("open", {}, "A tool call without a valid token is refused on every path", "200, not 401"),
    ("no-address", {}, "The app has a public address", HOST),
    ("stranger", {}, "Cloudflare Access keeps a stranger out", ""),
    ("token-refused", {}, "Cloudflare Access lets the service token in, and the app answers", "302, not 200"),
    ("app-down", {}, "Cloudflare Access lets the service token in, and the app answers", "502, not 200"),
    ("gateway-401", {}, "The gateway's call works", "401, not 200"),
]
DOCKER = "#!/bin/sh\necho 'running registry.example/app:1'\n"
# Like curl, it prints the status only. What it is asked for must name the public address.
CURL = f"""#!/bin/sh
case "$*" in *"--resolve {HOST}:443:{ADDRESS} https://{HOST}/"*) ;; *) exit 2;; esac
for url; do :; done
case "$*" in *"--config -"*) url="${{*%% --config -}}"; url="${{url##* }}"; given=$(cat);; *) given=;; esac
case "$given" in
  "") case "$url" in */stranger) echo 200;; *) echo 302;; esac;;
  *'Id: SECRET-id"'*'Secret: SECRET-access"'*)
    case "$url" in */token-refused) echo 302;; */app-down) echo 502;; *) echo 200;; esac;;
  *) echo 403;;
esac
"""


class App(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def say(self, status, body):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_GET(self):
        case, _slash, path = self.path.strip("/").partition("/")
        if path.startswith(f"dns-query?name={HOST}&"):
            self.say(200, {"Status": 0} if case == "no-address" else {"Answer": [{"type": 1, "data": ADDRESS}]})
        elif path == "readyz" and self.headers["Host"] == HOST:
            failing = ["store"] if case == "not-ready" else []
            self.say(503 if failing else 200, {"status": "ok", "failing": failing})
        else:
            self.say(404, {})

    def do_POST(self):
        case, _slash, path = self.path.strip("/").partition("/")
        call = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        token = self.headers["Authorization"]
        mail = {"content": [{"type": "text", "text": "SECRET-mail"}]}
        if path == "gateway":
            asked = {"name": "app-search", "arguments": {"query": "x"}}
            good = self.headers["x-key"] == "SECRET-gateway" and call["params"] == asked
            status, result = (200 if good and case != "gateway-401" else 401), mail
        elif self.headers["Host"] != HOST:
            status, result = 404, {}
        elif call["method"] == "tools/call":
            status, result = (200 if case == "open" and path == "readonly" and token else 401), mail
        else:
            names = ["search"] if path == "readonly" and case != "writes" else ["search", "delete"]
            status = 200 if path == "all" or token == "Bearer SECRET-list" else 401
            result = {"tools": [{"name": name} for name in names]}
        self.say(status, {"jsonrpc": "2.0", "id": call["id"], "result": result})


class Proof(unittest.TestCase):
    def test_each_case_ends_where_it_should_and_no_secret_is_printed(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), App)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory() as scratch:
            for name, script in {"docker": DOCKER, "curl": CURL}.items():
                Path(scratch, name).write_text(script, encoding="utf-8")
                Path(scratch, name).chmod(0o755)
            given = {
                "port": server.server_port,
                "ansible_python_interpreter": sys.executable,
                "cases": [{"name": name, **more} for name, more, _task, _says in CASES],
            }
            Path(scratch, "vars.json").write_text(json.dumps(given), encoding="utf-8")
            ran = subprocess.run(
                [
                    sys.executable, "-m", "ansible.cli.playbook", "-i", "localhost,", "-c", "local", "-vvv",
                    "-e", f"@{scratch}/vars.json", str(HERE / "cases.yml"),
                ],
                env={**os.environ, "PATH": f"{scratch}:{os.environ['PATH']}", "ANSIBLE_NOCOLOR": "1", "ANSIBLE_FORCE_COLOR": "0"},
                capture_output=True, text=True, timeout=600, check=False,
            )
        said = ran.stdout + ran.stderr
        self.assertEqual(ran.returncode, 0, said[-6000:])
        ended = {}
        for line in said.splitlines():
            if '"msg": "CASE|' in line:
                name, task, message = line.split("CASE|", 1)[1].rstrip('"').split("|", 2)
                ended[name] = (task, message)
        for name, _more, task, says in CASES:
            with self.subTest(name):
                self.assertEqual(ended[name][0], task, ended[name][1])
                self.assertIn(says, ended[name][1])
        printed = [line.strip()[:300] for line in said.splitlines() if "SECRET-" in line]
        self.assertEqual(printed, [])


if __name__ == "__main__":
    unittest.main()
