from __future__ import annotations

import logging
import subprocess
import time
from typing import Any

from . import pointer

LOG = logging.getLogger("voice_i3")


class Dispatcher:
    # Keep voice-triggered key injection limited to intentional, documented keys.
    ALLOWED_KEYS = {
        "Return", "Escape", "Tab", "BackSpace", "Delete", "ctrl+c", "ctrl+l",
    }

    def __init__(self, settings: dict[str, Any], config: dict[str, Any]):
        self.settings = settings
        self.commands = config.get("commands", {})
        self.mode = "command"
        self.grid_active = False
        self.pending = None
        self.pending_until = 0.0
        self.confirm_timeout = int(settings.get("confirmation_timeout_seconds", 8))
        self.feedback = bool(settings.get("feedback", True))
        self.speak_unrecognized = bool(settings.get("speak_unrecognized", False))
        self.speech_cooldown_seconds = float(
            settings.get("speech_cooldown_seconds", 0.6)
        )
        self._speech_process: subprocess.Popen | None = None
        self._last_speech_end = 0.0
        self._phrase_map = {}
        for name, spec in self.commands.items():
            for phrase in spec.get("phrases", []):
                self._phrase_map[phrase.lower()] = name

    @property
    def is_speaking(self) -> bool:
        """Return whether espeak-ng is active and record when playback ends."""
        if self._speech_process is None:
            return False
        if self._speech_process.poll() is None:
            return True
        self._speech_process = None
        self._last_speech_end = time.monotonic()
        return False

    @property
    def audio_suppressed(self) -> bool:
        """Suppress mic input during TTS and briefly after it finishes."""
        if self.is_speaking:
            return True
        return (
            self._last_speech_end > 0
            and time.monotonic() - self._last_speech_end
            < self.speech_cooldown_seconds
        )

    def say(self, message: str):
        LOG.info("%s", message)
        if not self.feedback:
            return
        # Do not allow overlapping speech processes.
        if self._speech_process is not None:
            self._speech_process.terminate()
            try:
                self._speech_process.wait(timeout=0.25)
            except subprocess.TimeoutExpired:
                self._speech_process.kill()
                self._speech_process.wait()
            self._speech_process = None
        try:
            self._speech_process = subprocess.Popen(
                ["espeak-ng", message],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except FileNotFoundError:
            LOG.exception("espeak-ng is not installed; spoken feedback disabled")
            self.feedback = False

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
            LOG.info("Unrecognized command (not spoken): %s", phrase)
            if self.speak_unrecognized:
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
            elif kind == "key":
                key = str(action.get("key", ""))
                if key not in self.ALLOWED_KEYS:
                    raise ValueError(f"unsupported keyboard key: {key}")
                subprocess.run(
                    ["xdotool", "key", "--clearmodifiers", key],
                    check=True,
                    capture_output=True,
                )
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
