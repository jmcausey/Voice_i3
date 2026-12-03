from __future__ import annotations

import subprocess
import sys

_overlay = None


def _run(*args: str):
    subprocess.run(["xdotool", *args], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _screen_size():
    out = subprocess.run(["xrandr"], capture_output=True, text=True, check=False).stdout
    for line in out.splitlines():
        if " connected" in line:
            import re
            match = re.search(r"(\d+)x(\d+)\+", line)
            if match:
                return int(match.group(1)), int(match.group(2))
    out = subprocess.run(["xwininfo", "-root"], capture_output=True, text=True, check=False).stdout
    import re
    w = re.search(r"Width:\s+(\d+)", out)
    h = re.search(r"Height:\s+(\d+)", out)
    if w and h:
        return int(w.group(1)), int(h.group(1))
    raise RuntimeError("Cannot determine X11 screen dimensions")


def show_grid(size: int = 3):
    global _overlay
    hide_grid()
    _overlay = subprocess.Popen(
        [sys.executable, "-m", "voice_i3.grid_overlay", str(size)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
    )


def hide_grid():
    global _overlay
    if _overlay and _overlay.poll() is None:
        _overlay.terminate()
    _overlay = None


def select_grid(number: int, size: int = 3):
    hide_grid()
    if number < 1 or number > size * size:
        return
    width, height = _screen_size()
    row, col = divmod(number - 1, size)
    x = int((col + 0.5) * width / size)
    y = int((row + 0.5) * height / size)
    _run("mousemove", str(x), str(y))


def perform(operation: str, action: dict):
    if operation == "click":
        _run("click", "1")
    elif operation == "right_click":
        _run("click", "3")
    elif operation == "double_click":
        _run("click", "--repeat", "2", "--delay", "100", "1")
    elif operation == "scroll_up":
        _run("click", "4")
    elif operation == "scroll_down":
        _run("click", "5")
    elif operation == "move":
        _run("mousemove_relative", "--", str(int(action.get("dx", 0))),
             str(int(action.get("dy", 0))))
