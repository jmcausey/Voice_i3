# Voice-i3

Offline, voice-first desktop control for the i3 window manager on Linux/X11.

This initial release combines Vosk speech recognition, configurable YAML commands,
i3 IPC, X11 pointer/keyboard injection, voice dictation, and a numbered screen grid.

> **Scope:** targets a normal X11 i3 session. Wayland is not supported in this
> release. Speech recognition runs locally; after installation, ordinary use
> does not require an internet connection.

## Features

- Offline Vosk speech recognition and microphone capture.
- Configurable wake phrase (default: "computer"), sleep, and wake controls.
- i3 workspace, focus, move, fullscreen, and close-window commands.
- Configurable application launching.
- Voice dictation into the focused application.
- Voice-triggered Enter, Escape, Tab, Backspace, Delete, Ctrl+C, and Ctrl+L keys.
- Pointer movement, clicking, scrolling, and translucent numbered screen grid.
- User-defined YAML commands and declarative multi-step scripts.
- Optional spoken feedback using espeak-ng.
- Confirmation before closing windows or executing configured scripts.

## Install (Debian/Ubuntu)

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-dev python3-tk build-essential \
  portaudio19-dev xdotool xclip x11-utils x11-xserver-utils i3 espeak-ng curl unzip
./install.sh
```

The installer creates `.venv`, installs the Python package, and downloads the
small English Vosk model to `models/vosk-model-small-en-us-0.15`.

## Run

From the project directory inside an i3 X11 session:

```bash
.venv/bin/voice-i3 --config config/settings.yaml --commands config/commands.yaml
```

## Microphone configuration

List available input devices and their current PortAudio indices:

```bash
.venv/bin/python -m sounddevice
```

You can set a numeric `device` index, but indices may change after reboot.
Prefer `device_name`, which selects the first input device whose name contains
the configured text and resolves its current index at startup. For example:

```yaml
sample_rate: 48000
device: null
device_name: "USB Condenser Microphone: Audio"
```

Use a distinctive part of the name shown by the device listing. If multiple
devices match, Voice-i3 logs which one it selected; make `device_name` more
specific if needed. When `device_name` is omitted or null, the numeric
`device` setting is used as before.

Choose a sample rate supported by the microphone. Your USB microphone has
previously reported support for 44100 and 48000 Hz; 48000 Hz is a good starting
point. The Vosk recognizer uses the same configured sample rate as the input
stream.

## First-use commands

- "Computer help"
- "Computer open terminal"
- "Computer workspace three"
- "Computer show grid", then say a number from one to nine
- "Computer dictate", speak, then say "stop dictation"
- After dictation, say "Computer press enter", "Computer press escape",
  "Computer press tab", "Computer press backspace", or "Computer press delete".
- Say "Computer press control c" to send Ctrl+C in the focused terminal, or
  "Computer press control l" to clear the terminal line.
- "Computer sleep"; say "computer wake up" to resume

With wake-word mode enabled, command phrases must be prefixed with "computer".
Dictation remains active until stopped. Partial recognition results are ignored
to reduce accidental actions.

## Customize

Edit `config/commands.yaml`. Supported action types are `i3`, `launch`,
`type`, `key`, `pointer`, `mode`, `speak`, and `script`. The built-in
keyboard action is restricted to the documented key allowlist. Application commands
must be argv arrays, for example `command: ["firefox"]`; shell strings are
not executed. Add your own phrases and actions without changing the engine.

## Start automatically with systemd

The included unit assumes the project directory is `~/Voice_i3`. If yours is
elsewhere, update the paths in `systemd/voice-i3.service` first.

Install the unit:

```bash
mkdir -p ~/.config/systemd/user
cp systemd/voice-i3.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user disable --now voice-i3.service 2>/dev/null || true
```

Start it from the i3 session so the user service manager receives the correct
X11 environment. Add this once to `~/.config/i3/config`:

```i3
exec --no-startup-id sh -c 'systemctl --user import-environment DISPLAY XAUTHORITY XDG_CURRENT_DESKTOP; systemctl --user start voice-i3.service'
```

Do not also add a direct `voice-i3` launch command to i3; systemd owns the
process and restarts it after failures. Check it with:

```bash
systemctl --user status voice-i3.service
journalctl --user -u voice-i3.service -f
```

## Recognition monitor

The daemon exposes completed recognition results over a per-user Unix socket.
The monitor is read-only and does not open the microphone or start another
recognizer. After installing or updating the package and restarting the daemon,
run this in another terminal:

```bash
.venv/bin/voice-i3-monitor
```

Use JSON Lines for scripts and pipelines:

```bash
.venv/bin/voice-i3-monitor --json
.venv/bin/voice-i3-monitor --json | jq -r '.text'
```

Press Ctrl+C to disconnect the monitor; the background daemon keeps running.

## Troubleshooting

- Microphone: run `python -m sounddevice`; check PipeWire/PulseAudio/ALSA permissions.
- Recognition: verify model path and microphone level; try a quiet room.
- i3 actions: verify `i3-msg -t get_workspaces` works in the same session.
- Pointer/text input: verify `xdotool getmouselocation` works and the session is X11.
- Grid overlay: ensure `python3-tk` is installed.

## Security and limitations

Commands are allowlisted in YAML; arbitrary shell execution is not provided.
Closing windows requires spoken confirmation. Recognition can mishear, so do not
configure destructive actions as immediate commands. A wake phrase is not
authentication: anyone nearby may issue commands. The screen grid is a generic
fallback; automatic semantic clicking of application controls via AT-SPI is
not included yet. Multi-monitor grid targeting is currently limited to the
primary X11 screen.
