from __future__ import annotations

import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from ._support import import_pure


transport = import_pure("transport")
openlist_module = import_pure("openlist")
smartstrm = import_pure("smartstrm")


class ServerState:
    def __init__(self):
        self.existing_files: set[str] = set()
        self.existing_dirs: set[str] = set()
        self.puts: list[dict] = []
        self.mkdirs: list[str] = []
        self.list_calls: list[dict] = []
        self.get_calls: list[dict] = []
        self.webhooks: list[dict] = []
        self.login_requests: list[dict] = []
        self.redirect_targets_hit = 0
        self.fail_hash_puts = False
        self.fail_first_mkdir = False
        self._mkdir_failed_once = False


def make_handler(state: ServerState):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            return

        def _body(self) -> bytes:
            length = int(self.headers.get("Content-Length") or 0)
            return self.rfile.read(length) if length else b""

        def _send_json(self, value: dict, status: int = 200):
            payload = json.dumps(value, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_POST(self):
            if self.path == "/api/auth/login":
                request = json.loads(self._body() or b"{}")
                state.login_requests.append(request)
                self._send_json({"code": 200, "data": {"token": "session-token"}})
                return
            if self.path == "/api/fs/get":
                request = json.loads(self._body() or b"{}")
                state.get_calls.append(request)
                if request.get("path") in state.existing_files or request.get("path") in state.existing_dirs:
                    self._send_json({"code": 200, "data": {}})
                else:
                    self._send_json({"code": 404, "message": "not found"})
                return
            if self.path == "/api/fs/list":
                request = json.loads(self._body() or b"{}")
                state.list_calls.append(request)
                path = str(request.get("path") or "")
                if path not in state.existing_dirs:
                    self._send_json({"code": 404, "message": "not found"})
                    return
                prefix = path.rstrip("/") + "/"
                all_names: set[str] = set()
                for remote in state.existing_files | state.existing_dirs:
                    if remote.startswith(prefix):
                        name = remote[len(prefix):]
                        if name and "/" not in name:
                            all_names.add(name)
                names = sorted(all_names)
                total = len(names)
                per_page = int(request.get("per_page") or 0)
                page = max(1, int(request.get("page") or 1))
                if per_page > 0:
                    start = (page - 1) * per_page
                    names = names[start:start + per_page]
                self._send_json(
                    {
                        "code": 200,
                        "data": {
                            "content": [{"name": name, "is_dir": False} for name in names],
                            "total": total,
                        },
                    }
                )
                return
            if self.path == "/api/fs/mkdir":
                request = json.loads(self._body() or b"{}")
                path = str(request.get("path") or "")
                state.mkdirs.append(path)
                if state.fail_first_mkdir and not state._mkdir_failed_once:
                    state._mkdir_failed_once = True
                    self._send_json({"code": 500, "message": "mkdir fallback"})
                    return
                state.existing_dirs.add(path)
                self._send_json({"code": 200, "message": "ok"})
                return
            if self.path == "/webhook/tokensecret":
                body = json.loads(self._body() or b"{}")
                state.webhooks.append(body)
                self._send_json({"ok": True})
                return
            if self.path == "/redirect":
                self._body()
                self.send_response(302)
                self.send_header("Location", "/redirect-target")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if self.path == "/redirect-target":
                state.redirect_targets_hit += 1
                self._send_json({"ok": True})
                return
            if self.path == "/status/500":
                self._body()
                self._send_json({"error": True}, status=500)
                return
            if self.path == "/status/404":
                self._body()
                self._send_json({"error": True}, status=404)
                return
            self._body()
            self._send_json({"error": "not found"}, status=404)

        def do_GET(self):
            if self.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", "/redirect-target")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if self.path == "/redirect-target":
                state.redirect_targets_hit += 1
                self._send_json({"ok": True})
                return
            if self.path == "/status/500":
                self._send_json({"error": True}, status=500)
                return
            if self.path == "/status/404":
                self._send_json({"error": True}, status=404)
                return
            self._send_json({"error": "not found"}, status=404)

        def do_PUT(self):
            if self.path != "/api/fs/put":
                self._body()
                self._send_json({"error": "not found"}, status=404)
                return
            body = self._body()
            headers = {key.lower(): value for key, value in self.headers.items()}
            remote_path = unquote(headers.get("file-path", ""))
            state.puts.append(
                {
                    "path": remote_path,
                    "headers": headers,
                    "body": body,
                }
            )
            if state.fail_hash_puts and "x-file-md5" in headers:
                self._send_json({"code": 500, "message": "rapid unavailable"})
                return
            state.existing_files.add(remote_path)
            self._send_json({"code": 200, "message": "success"})

    return Handler


class LocalHttpServer:
    def __init__(self):
        self.state = ServerState()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.state))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        host, port = self.server.server_address
        return f"http://{host}:{port}", self.state

    def __exit__(self, exc_type, exc, tb):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2.0)


class TransportTests(unittest.TestCase):
    def test_webhook_post_sends_exact_minimal_payload(self):
        with LocalHttpServer() as (base, state):
            payload = smartstrm.build_payload("movie_task")
            response = transport.HttpClient().request(
                "POST",
                f"{base}/webhook/tokensecret",
                json_body=payload,
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(state.webhooks, [{"event": "a_task", "task": {"name": "movie_task"}}])

    def test_redirect_is_not_followed_and_statuses_are_classified(self):
        with LocalHttpServer() as (base, state):
            client = transport.HttpClient()
            with self.assertRaises(transport.TransportError) as ctx:
                client.request("GET", f"{base}/redirect")
            self.assertEqual(ctx.exception.status_code, 302)
            self.assertEqual(state.redirect_targets_hit, 0)
            with self.assertRaises(transport.TransportError) as ctx:
                client.request("GET", f"{base}/status/500")
            self.assertTrue(ctx.exception.retryable)
            self.assertEqual(ctx.exception.status_code, 500)
            with self.assertRaises(transport.TransportError) as ctx:
                client.request("GET", f"{base}/status/404")
            self.assertFalse(ctx.exception.retryable)
            self.assertEqual(ctx.exception.status_code, 404)


class OpenListClientTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.file = Path(self.temp_dir.name) / "movie.mkv"
        self.content = b"abcdefghij" * 128
        self.file.write_bytes(self.content)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _client(self, base: str, token: str = "secret-token", **kwargs) -> openlist_module.OpenListClient:
        return openlist_module.OpenListClient(base, token, **kwargs)

    def test_skip_existing_without_upload(self):
        with LocalHttpServer() as (base, state):
            state.existing_files.add("/Remote/Movies/Film/movie.mkv")
            result = self._client(base).upload(
                self.file,
                "/Remote/Movies/Film/movie.mkv",
                "skip",
            )
            self.assertEqual(result["status"], "skipped")
            self.assertEqual(state.puts, [])

    def test_skip_existing_uses_cached_directory_listing(self):
        with LocalHttpServer() as (base, state):
            state.existing_dirs.add("/Remote/Movies/Film")
            state.existing_files.update(
                {
                    "/Remote/Movies/Film/movie.mkv",
                    "/Remote/Movies/Film/movie.srt",
                }
            )
            client = self._client(base)
            first = client.upload(self.file, "/Remote/Movies/Film/movie.mkv", "skip")
            second = client.upload(self.file, "/Remote/Movies/Film/movie.srt", "skip")
            self.assertEqual(first["status"], "skipped")
            self.assertEqual(second["status"], "skipped")
            self.assertEqual(state.puts, [])
            self.assertEqual(len(state.list_calls), 1)
            self.assertEqual(state.list_calls[0]["path"], "/Remote/Movies/Film")
            self.assertEqual(state.get_calls, [])

    def test_missing_listing_entry_falls_back_to_single_file_probe(self):
        with LocalHttpServer() as (base, state):
            state.existing_dirs.add("/Remote/Movies/Film")
            state.existing_files.add("/Remote/Movies/Film/movie.mkv")
            result = self._client(base).upload(
                self.file,
                "/Remote/Movies/Film/another-name.mkv",
                "skip",
            )
            self.assertEqual(result["status"], "success")
            self.assertEqual(len(state.list_calls), 1)
            self.assertEqual(
                [item["path"] for item in state.get_calls],
                ["/Remote/Movies/Film/another-name.mkv"],
            )
            self.assertEqual(len(state.puts), 1)

    def test_directory_listing_paginates_to_find_later_name(self):
        with LocalHttpServer() as (base, state):
            state.existing_dirs.add("/Remote/Movies/Film")
            state.existing_files.update(
                f"/Remote/Movies/Film/file-{index:03d}.mkv" for index in range(150)
            )
            result = self._client(base).upload(
                self.file,
                "/Remote/Movies/Film/file-149.mkv",
                "skip",
            )
            self.assertEqual(result["status"], "skipped")
            self.assertEqual(state.puts, [])
            self.assertEqual(state.get_calls, [])
            self.assertEqual([item["page"] for item in state.list_calls], [1, 2])

    def test_rename_returns_actual_remote_path_and_uploads_body(self):
        with LocalHttpServer() as (base, state):
            state.existing_files.add("/Remote/Movies/Film/movie.mkv")
            result = self._client(base).upload(
                self.file,
                "/Remote/Movies/Film/movie.mkv",
                "rename",
            )
            self.assertEqual(result["status"], "success")
            self.assertEqual(result["remote_path"], "/Remote/Movies/Film/movie (1).mkv")
            self.assertEqual(len(state.puts), 1)
            self.assertEqual(state.puts[0]["path"], "/Remote/Movies/Film/movie (1).mkv")
            self.assertEqual(state.puts[0]["body"], self.content)
            self.assertEqual(state.puts[0]["headers"].get("authorization"), "secret-token")
            self.assertEqual(state.puts[0]["headers"].get("overwrite"), "false")
            self.assertIn("x-file-md5", state.puts[0]["headers"])
            self.assertEqual(state.mkdirs, ["/Remote/Movies/Film"])

    def test_rapid_failure_falls_back_to_streaming_upload(self):
        with LocalHttpServer() as (base, state):
            state.fail_hash_puts = True
            result = self._client(base).upload(
                self.file,
                "/Remote/Movies/Film/movie.mkv",
                "overwrite",
            )
            self.assertEqual(result["status"], "success")
            self.assertEqual(result["upload_mode"], "stream")
            self.assertEqual(len(state.puts), 3)
            self.assertIn("x-file-md5", state.puts[0]["headers"])
            self.assertIn("x-file-md5", state.puts[1]["headers"])
            self.assertNotIn("x-file-md5", state.puts[2]["headers"])
            self.assertEqual(state.puts[2]["headers"].get("overwrite"), "true")
            self.assertEqual(state.puts[2]["body"], self.content)

    def test_mkdir_falls_back_to_stepwise_creation(self):
        with LocalHttpServer() as (base, state):
            state.fail_first_mkdir = True
            result = self._client(base).upload(
                self.file,
                "/Remote/A/B/movie.mkv",
                "skip",
            )
            self.assertEqual(result["status"], "success")
            self.assertEqual(state.mkdirs[0], "/Remote/A/B")
            self.assertIn("/Remote", state.mkdirs)
            self.assertIn("/Remote/A", state.mkdirs)
            self.assertIn("/Remote/A/B", state.mkdirs)

    def test_username_password_login_then_upload_uses_session_token(self):
        with LocalHttpServer() as (base, state):
            client = self._client(base, "", username="alice", password="login-password")
            self.assertTrue(client.available())
            result = client.upload(self.file, "/Remote/Movies/Film/movie.mkv", "skip")
            self.assertEqual(result["status"], "success")
            self.assertEqual(state.login_requests, [{"username": "alice", "password": "login-password"}])
            self.assertEqual(state.puts[0]["headers"].get("authorization"), "session-token")

    def test_guest_mode_logs_in_without_permanent_credentials(self):
        with LocalHttpServer() as (base, state):
            client = self._client(base, "")
            self.assertTrue(client.available())
            result = client.upload(self.file, "/Remote/Movies/Film/movie.mkv", "skip")
            self.assertEqual(result["status"], "success")
            self.assertEqual(state.login_requests, [{"username": None, "password": None}])
            self.assertEqual(state.puts[0]["headers"].get("authorization"), "session-token")


if __name__ == "__main__":
    unittest.main()
