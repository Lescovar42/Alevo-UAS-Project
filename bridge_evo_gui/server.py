"""Threaded HTTP/1.1 + REST JSON + SSE server for BridgeEvo Web GUI."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import sys
from typing import Any
from urllib.parse import unquote, urlsplit

from bridge_evo.config import BridgeSpec

from .artifacts_loader import ArtifactsRepository, DEFAULT_ARTIFACTS_DIR, sanitize_json
from .live_runner import RunConflictError, RunManager, ValidationError

DEFAULT_STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_POST_BYTES = 64 * 1024

_MIME_OVERRIDES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
}


def _reject_json_constant(token: str) -> Any:
    raise ValueError(f"Invalid non-finite JSON constant: {token}")


class BridgeEvoHTTPServer(ThreadingHTTPServer):
    """Multi-threaded HTTP/1.1 server with clean socket shutdown and disconnect handling."""

    daemon_threads = True
    allow_reuse_address = os.name != "nt"
    protocol_version = "HTTP/1.1"

    def __init__(
        self,
        server_address: tuple[str, int],
        RequestHandlerClass: type[BaseHTTPRequestHandler],
        artifacts_repo: ArtifactsRepository,
        run_manager: RunManager,
        static_dir: Path,
    ) -> None:
        self.artifacts_repo = artifacts_repo
        self.run_manager = run_manager
        self.static_dir = static_dir.resolve()
        super().__init__(server_address, RequestHandlerClass)

    def handle_error(self, request: Any, client_address: Any) -> None:
        exc = sys.exc_info()[1]
        if isinstance(exc, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError)):
            return
        super().handle_error(request, client_address)

    def server_close(self) -> None:
        try:
            self.run_manager.shutdown(timeout=2.0)
        finally:
            super().server_close()


class BridgeEvoRequestHandler(BaseHTTPRequestHandler):
    """Handles static files, REST JSON endpoints, and live GA SSE streams."""

    protocol_version = "HTTP/1.1"
    server: BridgeEvoHTTPServer

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_bytes(
        self,
        status: int,
        content_type: str,
        body: bytes,
        cache_control: str = "no-store",
    ) -> None:
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache_control)
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            return

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(sanitize_json(payload), allow_nan=False).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", body, cache_control="no-store")

    def _serve_file(self, file_path: Path) -> None:
        if not file_path.is_file():
            self._send_json(404, {"error": "File not found."})
            return
        ext = file_path.suffix.lower()
        ctype = _MIME_OVERRIDES.get(ext)
        if ctype is None:
            guessed, _ = mimetypes.guess_type(str(file_path))
            ctype = guessed or "application/octet-stream"
        data = file_path.read_bytes()
        self._send_bytes(200, ctype, data, cache_control="no-cache")

    def _drain_optional_body(self) -> None:
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            return
        try:
            content_length = int(raw_len.strip())
        except ValueError as exc:
            raise ValidationError("Invalid Content-Length header.") from exc
        if content_length < 0:
            raise ValidationError("Invalid negative Content-Length header.")
        if content_length > MAX_POST_BYTES:
            raise ValidationError(f"Request payload exceeds {MAX_POST_BYTES} bytes limit.")
        if content_length > 0:
            self.rfile.read(content_length)

    def _read_json_body(self) -> Any:
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            raise ValidationError("Missing Content-Length header.")
        try:
            content_length = int(raw_len.strip())
        except ValueError as exc:
            raise ValidationError("Invalid Content-Length header.") from exc
        if content_length < 0:
            raise ValidationError("Invalid negative Content-Length header.")
        if content_length > MAX_POST_BYTES:
            raise ValidationError(f"Request payload exceeds {MAX_POST_BYTES} bytes limit.")
        raw_bytes = self.rfile.read(content_length)
        if len(raw_bytes) > MAX_POST_BYTES:
            raise ValidationError(f"Request payload exceeds {MAX_POST_BYTES} bytes limit.")
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValidationError("Request body must be valid UTF-8.") from exc
        try:
            return json.loads(text, parse_constant=_reject_json_constant)
        except ValueError as exc:
            raise ValidationError(f"Malformed JSON payload: {exc}") from exc

    def do_GET(self) -> None:
        path = urlsplit(self.path).path

        if path == "/":
            self._serve_file(self.server.static_dir / "index.html")
            return

        if path.startswith("/static/"):
            rel_raw = unquote(path[len("/static/") :])
            if not rel_raw or "\\" in rel_raw or "\x00" in rel_raw:
                self._send_json(404, {"error": "Not found."})
                return
            try:
                candidate = (self.server.static_dir / rel_raw).resolve()
            except OSError:
                self._send_json(404, {"error": "Not found."})
                return
            if not candidate.is_relative_to(self.server.static_dir):
                self._send_json(404, {"error": "Not found."})
                return
            self._serve_file(candidate)
            return

        if path == "/api/health":
            self._send_json(
                200,
                {
                    "status": "ok",
                    "package": "bridge_evo_gui",
                    "cases": self.server.artifacts_repo.list_case_keys(),
                    "active_run_id": self.server.run_manager.active_run_id(),
                },
            )
            return

        if path == "/api/cases":
            self._send_json(200, self.server.artifacts_repo.get_cases_payload())
            return

        if path.startswith("/api/cases/") and path.endswith("/replay"):
            parts = path.strip("/").split("/")
            if len(parts) == 4 and parts[0] == "api" and parts[1] == "cases" and parts[3] == "replay":
                case_key = unquote(parts[2])
                bundle = self.server.artifacts_repo.get_replay_bundle(case_key)
                if bundle is None:
                    self._send_json(404, {"error": f"Unknown case study '{case_key}'."})
                    return
                self._send_json(200, bundle)
                return

        if path.startswith("/api/algorithms/") and path.endswith("/replay"):
            parts = path.strip("/").split("/")
            if len(parts) == 4 and parts[0] == "api" and parts[1] == "algorithms" and parts[3] == "replay":
                algo_key = unquote(parts[2])
                bundle = self.server.artifacts_repo.get_algorithm_replay_bundle(algo_key)
                if bundle is None:
                    self._send_json(404, {"error": f"Unknown algorithm '{algo_key}'."})
                    return
                self._send_json(200, bundle)
                return

        if path.startswith("/api/runs/"):
            parts = path.strip("/").split("/")
            if len(parts) == 3 and parts[0] == "api" and parts[1] == "runs":
                run_id = unquote(parts[2])
                snap = self.server.run_manager.get_run_snapshot(run_id)
                if snap is None:
                    self._send_json(404, {"error": f"Unknown run '{run_id}'."})
                    return
                self._send_json(200, snap)
                return

            if len(parts) == 4 and parts[0] == "api" and parts[1] == "runs" and parts[3] == "stream":
                run_id = unquote(parts[2])
                last_event_id = self.headers.get("Last-Event-ID")
                chunks = self.server.run_manager.iter_sse_chunks(run_id, last_event_id=last_event_id)
                if chunks is None:
                    self._send_json(404, {"error": f"Unknown run '{run_id}'."})
                    return
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "close")
                    self.send_header("X-Accel-Buffering", "no")
                    self.end_headers()
                    for chunk in chunks:
                        self.wfile.write(chunk)
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                    return
                return

        self._send_json(404, {"error": "Not found."})

    def do_POST(self) -> None:
        path = urlsplit(self.path).path

        if path == "/api/runs":
            try:
                payload = self._read_json_body()
                created = self.server.run_manager.start_run(payload)
            except ValidationError as exc:
                err_body: dict[str, Any] = {"error": str(exc)}
                if exc.precheck_failures is not None:
                    err_body["precheck_failures"] = exc.precheck_failures
                self._send_json(exc.status_code, err_body)
                return
            except RunConflictError as exc:
                self._send_json(409, {"error": str(exc)})
                return
            self._send_json(201, created)
            return

        if path.startswith("/api/runs/") and path.endswith("/cancel"):
            parts = path.strip("/").split("/")
            if len(parts) == 4 and parts[0] == "api" and parts[1] == "runs" and parts[3] == "cancel":
                try:
                    self._drain_optional_body()
                except ValidationError as exc:
                    self._send_json(exc.status_code, {"error": str(exc)})
                    return
                run_id = unquote(parts[2])
                result = self.server.run_manager.cancel_run(run_id)
                if result is None:
                    self._send_json(404, {"error": f"Unknown run '{run_id}'."})
                    return
                self._send_json(200, result)
                return

        try:
            self._drain_optional_body()
        except ValidationError as exc:
            self._send_json(exc.status_code, {"error": str(exc)})
            return
        self._send_json(404, {"error": "Not found."})


def create_server(
    host: str = "127.0.0.1",
    port: int = 8080,
    artifacts_dir: str | Path | None = None,
    static_dir: str | Path | None = None,
) -> BridgeEvoHTTPServer:
    """Create and configure a BridgeEvoHTTPServer instance without starting serve_forever()."""
    art_path = Path(artifacts_dir) if artifacts_dir is not None else DEFAULT_ARTIFACTS_DIR
    stat_path = Path(static_dir) if static_dir is not None else DEFAULT_STATIC_DIR
    repo = ArtifactsRepository(art_path)
    run_manager = RunManager(spec=BridgeSpec.from_dict(repo.get_cases_payload()["spec"]))
    return BridgeEvoHTTPServer(
        (host, int(port)),
        BridgeEvoRequestHandler,
        artifacts_repo=repo,
        run_manager=run_manager,
        static_dir=stat_path,
    )
