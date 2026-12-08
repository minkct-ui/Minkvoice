#!/bin/bash
# Chạy chương trình Windows bằng Wine trong môi trường sạch (dùng để thử MinkVoice.exe trên Linux).
# Ví dụ:  MINKVOICE_DATA='Z:\tmp\mv-data' tools/winrun.sh dist/MinkVoice/MinkVoice.exe --selftest
# Cần: wine64 (apt install wine64); muốn chạy bộ cài 32-bit (Setup.exe) thì cần thêm wine32:i386.
# Biến tuỳ chọn: WINEPREFIX (mặc định ~/.wine), MINKVOICE_PIPER_DIR (thư mục giọng offline, đường dẫn kiểu Windows).
exec env -i LANG=C.UTF-8 HOME="$HOME" PATH=/usr/bin:/bin WINEPREFIX="${WINEPREFIX:-$HOME/.wine}" WINEDEBUG=-all \
  PYTHONUTF8=1 PYTHONIOENCODING=utf-8 MINKVOICE_DATA="${MINKVOICE_DATA:-}" MINKVOICE_PIPER_DIR="${MINKVOICE_PIPER_DIR:-}" \
  /usr/lib/wine/wine64 "$@"
