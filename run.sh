#!/usr/bin/env bash
# Chạy MinkVoice trên macOS / Linux
set -e
cd "$(dirname "$0")"
command -v ffmpeg >/dev/null || { echo "Chưa cài ffmpeg (macOS: brew install ffmpeg, Ubuntu: sudo apt install ffmpeg)"; exit 1; }
if [ ! -d .venv ]; then
  echo "Đang cài đặt lần đầu, vui lòng đợi..."
  python3 -m venv .venv
  .venv/bin/pip install -q --upgrade pip
  .venv/bin/pip install -q -r requirements.txt
fi
exec .venv/bin/python -m minkvoice.server "$@"
