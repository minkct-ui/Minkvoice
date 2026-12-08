#!/usr/bin/env bash
# Tạo bộ cài Windows (MinkVoice-<phiên bản>-Setup.exe) từ thư mục đã đóng gói bằng PyInstaller.
# Chạy được trên Linux (cần `makensis`: sudo apt install nsis) hoặc Git Bash trên Windows.
# Dùng: packaging/build-installer.sh <thư mục dist/MinkVoice> <thư mục xuất file>
set -euo pipefail
SRC="$(cd "${1:?thư mục dist/MinkVoice (đã gắn ffmpeg/)}" && pwd)"
OUT="$(mkdir -p "${2:-.}" && cd "${2:-.}" && pwd)"
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
VERSION="$(python3 -c "import re;print(re.search(r'\"([\d.]+)\"', open('$ROOT/minkvoice/__init__.py').read()).group(1))")"
[ -f "$SRC/MinkVoice.exe" ] || { echo "Không thấy MinkVoice.exe trong $SRC" >&2; exit 1; }
SIZE_KB=$(( $(du -sk "$SRC" | cut -f1) ))
makensis -INPUTCHARSET UTF8 -V2 \
  -DMINKVOICE_VERSION="$VERSION" -DSRC_DIR="$SRC" -DOUT_FILE="$OUT/MinkVoice-$VERSION-Setup.exe" \
  -DICON="$ROOT/assets/MinkVoice.ico" -DSIZE_KB="$SIZE_KB" "$HERE/installer.nsi"
ls -la "$OUT/MinkVoice-$VERSION-Setup.exe"
