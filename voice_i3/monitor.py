from __future__ import annotations

import argparse
import json
import socket
import sys

from .events import default_socket_path


def main():
    parser = argparse.ArgumentParser(
        description="Monitor recognition output from the running Voice-i3 daemon"
    )
    parser.add_argument(
        "--socket",
        default=str(default_socket_path()),
        help="Path to the daemon event socket",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print raw JSON events instead of formatted output",
    )
    args = parser.parse_args()

    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)

    try:
        client.connect(args.socket)
    except FileNotFoundError:
        print(
            "Voice-i3 event socket not found. Is the systemd service running?",
            file=sys.stderr,
        )
        return 1
    except ConnectionRefusedError:
        print(
            "Voice-i3 is not accepting connections. Restart its systemd service.",
            file=sys.stderr,
        )
        return 1
    except OSError as exc:
        print(f"Cannot connect to Voice-i3 event socket: {exc}", file=sys.stderr)
        return 1

    print("Connected to Voice-i3. Press Ctrl+C to disconnect.\n", file=sys.stderr)

    stream = client.makefile("r", encoding="utf-8")

    try:
        for line in stream:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue

            if args.json:
                print(json.dumps(event, ensure_ascii=False), flush=True)
                continue

            timestamp = event.get("timestamp", "")
            text = event.get("text", "")
            mode = event.get("mode", "unknown")

            print(f"{timestamp}  [{mode:9}]  {text}", flush=True)

    except KeyboardInterrupt:
        pass
    finally:
        stream.close()
        client.close()
        print("\nDisconnected.", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
