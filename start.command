#!/bin/bash
# Voiceover Studio - Mac launcher (double-click, or the Dock icon)
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 nahi mila. https://www.python.org/downloads/macos/ se install karo, phir dobara chalao."
  read -p "Enter dabao..." ; exit 1
fi

# Python 3.11 environment (needed for the offline Studio voices)
if [ ! -x ".venv311/bin/python" ]; then
  echo "Setup ho raha hai (sirf pehli dafa, 2-5 minute)..."
  [ -x ".bootstrap/bin/uv" ] || { python3 -m venv .bootstrap && .bootstrap/bin/python -m pip install -q --upgrade pip uv; }
  .bootstrap/bin/uv venv --python 3.11 .venv311 >/dev/null 2>&1 || rm -rf .venv311
fi

if [ -x ".venv311/bin/python" ]; then
  .bootstrap/bin/uv pip install -q --python .venv311/bin/python edge-tts certifi kokoro-onnx lameenc numpy \
    || echo "(Kuch packages install nahi hue - internet check karo. Online voices phir bhi chalengi.)"
  exec .venv311/bin/python voiceover.py
fi

# Fallback: old setup (online voices only)
echo "Studio voices setup nahi ho saka - purane setup se chala raha hoon."
[ -x ".venv/bin/python" ] || python3 -m venv .venv
.venv/bin/python -m pip install --quiet --upgrade pip certifi edge-tts
exec .venv/bin/python voiceover.py
