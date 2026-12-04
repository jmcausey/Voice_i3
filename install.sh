#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

MODEL_DIR="models/vosk-model-small-en-us-0.15"
MODEL_ZIP="models/vosk-model-small-en-us-0.15.zip"

if ! command -v python3 >/dev/null; then
  echo "python3 is required" >&2; exit 1
fi
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip wheel
.venv/bin/pip install -e .

if [[ ! -d "$MODEL_DIR" ]]; then
  mkdir -p models
  echo "Downloading offline English speech model..."
  curl -fL --retry 3 https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip -o "$MODEL_ZIP"
  unzip -q "$MODEL_ZIP" -d models
  rm -f "$MODEL_ZIP"
fi

echo
echo "Voice-i3 installed."
echo "Run: .venv/bin/voice-i3 --config config/settings.yaml --commands config/commands.yaml"
