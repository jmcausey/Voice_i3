from __future__ import annotations

import argparse
import json
import logging
import queue
import re
import signal
import sys
from pathlib import Path

import sounddevice as sd
import yaml
from vosk import KaldiRecognizer, Model

from .dispatcher import Dispatcher
from .events import RecognitionEventServer

LOG = logging.getLogger("voice_i3")


def normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", text.lower()).strip()


def resolve_input_device(settings: dict) -> int | None:
    """Resolve a stable device-name substring to the current PortAudio index."""
    device_name = settings.get("device_name")
    if not device_name:
        return settings.get("device")

    wanted = str(device_name).strip().casefold()
    if not wanted:
        return settings.get("device")

    devices = sd.query_devices()
    matches = [
        (index, device)
        for index, device in enumerate(devices)
        if device.get("max_input_channels", 0) > 0
        and wanted in device.get("name", "").casefold()
    ]
    if not matches:
        available = [
            f"{index}: {device['name']}"
            for index, device in enumerate(devices)
            if device.get("max_input_channels", 0) > 0
        ]
        raise RuntimeError(
            f"No input device name contains {device_name!r}. "
            f"Available input devices: {', '.join(available) or 'none'}"
        )

    if len(matches) > 1:
        LOG.warning(
            "Microphone name %r matched multiple devices; using first match: %s. "
            "Use a more specific device_name to select another.",
            device_name,
            matches[0][1]["name"],
        )
    index, selected = matches[0]
    LOG.info(
        "Selected microphone: %s (current PortAudio index %d)",
        selected["name"],
        index,
    )
    return index


class VoiceDaemon:
    def __init__(self, settings_path: str, commands_path: str):
        self.settings = yaml.safe_load(Path(settings_path).read_text()) or {}
        self.command_config = yaml.safe_load(Path(commands_path).read_text()) or {}
        if not isinstance(self.settings, dict):
            raise ValueError("Settings YAML must contain a mapping")
        if not isinstance(self.command_config, dict):
            raise ValueError("Commands YAML must contain a mapping")
        if not isinstance(self.command_config.get("commands", {}), dict):
            raise ValueError("The commands.yaml 'commands' value must be a mapping")

        model_path = Path(self.settings["model_path"])
        if not model_path.exists():
            raise FileNotFoundError(
                f"Vosk model not found: {model_path}. Run ./install.sh or set model_path."
            )

        self.model = Model(str(model_path))
        self.sample_rate = int(self.settings.get("sample_rate", 16000))
        self.audio_queue: queue.Queue[bytes] = queue.Queue(maxsize=40)
        self.recognizer = KaldiRecognizer(self.model, self.sample_rate)
        self.dispatcher = Dispatcher(self.settings, self.command_config)
        self.running = True
        self.wake_word = normalize(self.settings.get("wake_word", "computer"))
        self.wake_enabled = bool(self.settings.get("wake_word_enabled", True))
        self.awake = not self.wake_enabled
        self.events = RecognitionEventServer()

    def stop(self, *_args):
        """Request a clean shutdown; safe to use as a signal handler."""
        self.running = False

    def audio_callback(self, indata, frames, time_info, status):
        if status:
            LOG.debug("Audio status: %s", status)
        try:
            self.audio_queue.put_nowait(bytes(indata))
        except queue.Full:
            LOG.warning("Audio queue full; dropping audio frame")

    def _discard_audio(self):
        """Drop buffered microphone audio so TTS cannot become a later command."""
        discarded = 0
        while True:
            try:
                self.audio_queue.get_nowait()
                discarded += 1
            except queue.Empty:
                break
        if discarded:
            LOG.debug("Discarded %d buffered audio frames", discarded)
        self.recognizer.Reset()

    def handle_text(self, raw: str):
        phrase = normalize(raw)
        if not phrase:
            return

        LOG.info("Heard: %s", phrase)
        self.events.publish(
            text=raw.strip(),
            normalized=phrase,
            mode=self.dispatcher.mode,
        )

        if self.dispatcher.mode == "dictation":
            if phrase in {
                "stop dictation",
                "end dictation",
                "command mode",
                "computer stop dictation",
                "computer command mode",
            }:
                self.dispatcher.set_mode("command")
                return
            self.dispatcher.type_text(raw.strip())
            return

        if phrase in {"computer wake up", "wake up"}:
            self.awake = True
            self.dispatcher.set_mode("command")
            self.dispatcher.say("Listening")
            return

        if self.dispatcher.mode == "sleep":
            return

        if self.wake_enabled and not self.awake:
            if self.wake_word not in phrase:
                return
            phrase = phrase.replace(self.wake_word, "", 1).strip()
            self.awake = True
            if not phrase:
                self.dispatcher.say("Yes?")
                return

        if phrase in {"cancel", "never mind"}:
            self.dispatcher.cancel_confirmation()
            return

        if self.dispatcher.grid_active:
            match = re.search(r"\\b(?:grid )?([1-9])\\b", phrase)
            words = {
                "one": 1, "two": 2, "three": 3,
                "four": 4, "five": 5, "six": 6,
                "seven": 7, "eight": 8, "nine": 9,
            }
            if match:
                self.dispatcher.select_grid(int(match.group(1)))
                return
            for word, number in words.items():
                if re.search(rf"\\b(?:grid )?{word}\\b", phrase):
                    self.dispatcher.select_grid(number)
                    return

        self.dispatcher.dispatch(phrase)

    def run(self):
        device = resolve_input_device(self.settings)

        LOG.info(
            "Voice-i3 listening; wake phrase: %s",
            self.wake_word if self.wake_enabled else "disabled",
        )

        self.events.start()
        try:
            with sd.RawInputStream(
                samplerate=self.sample_rate,
                blocksize=8000,
                device=device,
                dtype="int16",
                channels=1,
                callback=self.audio_callback,
            ):
                while self.running:
                    try:
                        data = self.audio_queue.get(timeout=0.1)
                    except queue.Empty:
                        self.dispatcher.expire_confirmation()
                        continue

                    if self.dispatcher.audio_suppressed:
                        self._discard_audio()
                        continue

                    if self.recognizer.AcceptWaveform(data):
                        result = json.loads(self.recognizer.Result())
                        self.handle_text(result.get("text", ""))
                    else:
                        self.dispatcher.expire_confirmation()
        finally:
            self.events.stop()


def main():
    parser = argparse.ArgumentParser(description="Offline voice control for i3")
    parser.add_argument("--config", default="config/settings.yaml")
    parser.add_argument("--commands", default="config/commands.yaml")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    try:
        app = VoiceDaemon(args.config, args.commands)
        signal.signal(signal.SIGINT, app.stop)
        signal.signal(signal.SIGTERM, app.stop)
        app.run()
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        LOG.exception("Voice-i3 stopped: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
