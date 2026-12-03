from __future__ import annotations

import logging
import subprocess
import time
from typing import Any

from . import pointer

LOG = logging.getLogger("voice_i3")


class Dispatcher:
    def __init__(self, settings: dict[str, Any], config: dict[str, Any]):
        self.settings = settings
        self.commands = config.get("commands", {})
        self.mode = "command"
        self.grid_active = False
        self.pending = None
        self.pending_until = 0.0
        self.confirm_timeout = int(settings.get("confirmation_timeout_seconds", 8))
        self.feedback = bool(settings.get("feedback", True))
        self._phrase_map = {}
        for name, spec in self.commands.items():
            for phrase in spec.get("phrases", []):
                self._phrase_map[phrase.lower()] = name

    def say(self, message: str):
        LOG.info("%s", message)
        if self.feedback:
            subprocess.Popen(["espeak-ng", message],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def set_mode(self, mode: str):
        self.mode = mode
        self.grid_active = False
        if mode == "dictation":
            self.say("Dictation started. Say stop dictation to finish.")
        elif mode == "sleep":
            self.say("Sleeping. Say computer wake up to resume.")
        elif mode == "awake":
            self.mode = "command"
            self.say("Listening")
        else:
            self.say("Command mode")

    def type_text(self, text: str):
        if text:
            subprocess.run(["xdotool", "type", "--clearmodifiers", "--", text], check=False)

    def dispatch(self, phrase: str):
        if self.pending:
            if phrase in {"confirm", "yes", "do it"}:
                name = self.pending
                self.pending = None
                self._execute(self.commands[name].get("action", {}))
            else:
                self.cancel_confirmation()
            return
        name = self._phrase_map.get(phrase)
        if not name:
            self.say("I did not understand that command")
            return
        spec = self.commands[name]
        if spec.get("confirm"):
            self.pending = name
            self.pending_until = time.monotonic() + self.confirm_timeout
            self.say("Confirm? Say yes or cancel")
            return
        self._execute(spec.get("action", {}))

    def cancel_confirmation(self):
        if self.pending:
            self.pending = None
            self.say("Cancelled")

    def expire_confirmation(self):
        if self.pending and time.monotonic() > self.pending_until:
            self.pending = None
            self.say("Confirmation expired")

    def select_grid(self, number: int):
        self.grid_active = False
        pointer.select_grid(number, int(self.settings.get("grid_size", 3)))
        self.say(f"Pointer moved to cell {number}")

    def _execute(self, action: dict[str, Any]):
        kind = action.get("type")
        try:
            if kind == "i3":
                subprocess.run(["i3-msg", action["command"]], check=False, capture_output=True)
            elif kind == "launch":
                command = action["command"]
                if not isinstance(command, list) or not command:
                    raise ValueError("launch command must be a non-empty argv list")
                subprocess.Popen(command, start_new_session=True)
            elif kind == "type":
                self.type_text(str(action.get("text", "")))
            elif kind == "pointer":
                operation = action.get("operation")
                if operation == "grid":
                    self.grid_active = True
                    pointer.show_grid(int(self.settings.get("grid_size", 3)))
                    self.say("Say a grid number from one to nine")
                else:
                    pointer.perform(operation, action)
            elif kind == "mode":
                self.set_mode(action["value"])
            elif kind == "speak":
                self.say(str(action.get("text", "")))
            elif kind == "script":
                for step in action.get("steps", []):
                    self._execute(step)
            else:
                raise ValueError(f"unsupported action type: {kind}")
        except Exception:
            LOG.exception("Command action failed")
            self.say("That action failed")
