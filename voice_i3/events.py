from __future__ import annotations

import json
import logging
import os
import socket
import threading
from datetime import datetime, timezone
from pathlib import Path

LOG = logging.getLogger("voice_i3.events")


def default_socket_path() -> Path:
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR")
    if runtime_dir:
        directory = Path(runtime_dir) / "voice-i3"
    else:
        directory = Path(f"/tmp/voice-i3-{os.getuid()}")

    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(directory, 0o700)
    return directory / "events.sock"


class RecognitionEventServer:
    """Publish recognition events to local Unix-socket subscribers."""

    def __init__(self, path: Path | None = None):
        self.path = path or default_socket_path()
        self.server = None
        self.clients = set()
        self.lock = threading.Lock()
        self.thread = None
        self.running = False

    def start(self):
        if self.running:
            return

        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)

        # Remove only a stale socket, never an ordinary file.
        if self.path.exists():
            if not self.path.is_socket():
                raise RuntimeError(
                    f"Refusing to replace non-socket file: {self.path}"
                )
            self.path.unlink()

        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(str(self.path))
        os.chmod(self.path, 0o600)
        self.server.listen(5)
        self.server.settimeout(0.5)

        self.running = True
        self.thread = threading.Thread(
            target=self._accept_loop,
            name="voice-i3-events",
            daemon=True,
        )
        self.thread.start()
        LOG.info("Recognition event socket listening at %s", self.path)

    def _accept_loop(self):
        while self.running:
            try:
                client, _ = self.server.accept()
                client.settimeout(0.1)
                with self.lock:
                    self.clients.add(client)
                LOG.info("Recognition monitor connected")
            except socket.timeout:
                continue
            except OSError:
                if self.running:
                    LOG.exception("Recognition event socket error")
                break

    def publish(self, text: str, normalized: str, mode: str):
        event = {
            "type": "recognition",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "text": text,
            "normalized": normalized,
            "mode": mode,
        }
        message = (json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8")

        with self.lock:
            clients = list(self.clients)

        for client in clients:
            try:
                client.sendall(message)
            except (OSError, TimeoutError):
                with self.lock:
                    self.clients.discard(client)
                try:
                    client.close()
                except OSError:
                    pass

    def stop(self):
        self.running = False

        if self.server:
            try:
                self.server.close()
            except OSError:
                pass

        with self.lock:
            clients = list(self.clients)
            self.clients.clear()

        for client in clients:
            try:
                client.close()
            except OSError:
                pass

        if self.thread:
            self.thread.join(timeout=1)

        try:
            if self.path.is_socket():
                self.path.unlink()
        except OSError:
            pass
