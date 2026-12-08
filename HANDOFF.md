# MinkVoice — ghi chú bàn giao (v1.3.0)

Tài liệu này để người (hoặc phiên Claude) làm tiếp nắm nhanh: đang ở đâu, còn thiếu gì, đã biết gì.

## Hiện trạng

Đã xong và có kiểm thử (`python -m pytest -q` → 38 đạt; `MinkVoice.exe --selftest` → 15/15 trên Wine):
- Thư viện ~96 giọng (44 miễn phí), 29 giọng nhân vật, 17 hiệu ứng giọng (`voices.py`, `audio.py`).
- Giọng cao cấp qua API key: Google Cloud, FPT.AI, ElevenLabs (`cloud.py`, `config.py`).
- Lồng tiếng theo SRT/VTT, nhập .txt/.docx/.srt/.vtt, cân âm lượng -16 LUFS.
- Tạo hàng loạt (`pipeline.generate_batch`, `POST /api/batch`, tab "Hàng loạt").
- 11 chủ đề, mỗi chủ đề có bộ icon SVG riêng (`static/icons.js`, `static/themes.css`).

## Chưa kiểm chứng (nên thử trên máy thật có Internet)

- Giọng thật của Edge, FPT.AI, Google Cloud, ElevenLabs: môi trường dựng app bị chặn mạng, ảnh chụp dùng âm demo.
  Phần cloud viết theo tài liệu công khai + kiểm thử giả lập. Nếu lỗi khi nhập key, xem `cloud.py`
  (header FPT hiện gửi cả `api-key` và `api_key`; danh sách giọng Google dự phòng trong `voices.GCP_FALLBACK`).
- Bản Windows mới chỉ chạy thử dưới Wine, chưa thử trên Windows thật (SmartScreen sẽ cảnh báo vì chưa ký số).

## Việc dang dở: giọng offline bằng Piper

Mục tiêu: thêm engine `piper` để có giọng tiếng Việt chạy không cần mạng, nhiều "người đọc" (nam/nữ/tuổi khác nhau).
Đã xác minh (HTTP 200, tải được):

- Mô hình: `https://github.com/rhasspy/piper/releases/download/v0.0.2/voice-vi-vivos-x-low.tar.gz` (~25 MB)
  gồm `vi-vivos-x-low.onnx` (~28 MB), `.onnx.json`, `MODEL_CARD`. 16 kHz, `espeak.voice = "vi"`,
  **65 người đọc** (`speaker_id_map`: VIVOSSPK01…46, VIVOSDEV01…19 → id 0…64).
- Chương trình chạy Windows: `https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip`
  (~22 MB; `piper.exe` + `espeak-ng-data` + DLL). Bản Linux: `piper_linux_x86_64.tar.gz` cùng thư mục.
- Cách gọi dòng lệnh (theo tài liệu Piper, **chưa chạy thử được**): văn bản qua stdin,
  `piper -m <model>.onnx -c <model>.onnx.json -s <speaker_id> -f out.wav`
  (hoặc `--json-input` với `{"text":…, "speaker_id":…, "output_file":…}` để đọc nhiều câu một tiến trình).
- Python: `piper-tts==1.3.0` có trên PyPI (wheel cho win_amd64 và manylinux), nhưng không cần nếu dùng `piper.exe`.
- **Chất lượng thấp** (bản x_low, dựng từ dữ liệu VIVOS): kém hơn Hoài My/Nam Minh và FPT.AI. Chỉ nên là lựa chọn
  dự phòng khi mất mạng / cần nhiều giọng.
- **Chưa biết giới tính/tuổi của 65 người đọc.** Cần nghe thử từng id rồi gắn nhãn trong `voices.py`
  (hoặc để nhãn "Giọng offline #n" và cho lọc theo "Offline"). `AGE`/`REGION` trong `voices.py` đã có sẵn khóa dùng chung.

Gợi ý triển khai (theo mẫu các engine hiện có):
1. `engines.py`: thêm engine `piper` (chạy `piper.exe` bằng `subprocess`, đọc WAV, trả PCM; `needs_post=True` để tốc độ/cao độ xử lý bằng ffmpeg như engine cloud).
2. `paths.py`/`config.py`: thư mục `DATA_DIR/models/piper`; endpoint `POST /api/offline/install` tải + giải nén (có tiến độ qua `tasks.py`, kiểm tra dung lượng, không bundle vào exe để bản cài vẫn ~58 MB).
3. `voices.py`: thêm nhóm `tier="offline"` (trường `tier` đã hỗ trợ giá trị này) — hiện ẩn/khoá cho tới khi cài.
4. Giao diện: nút "Tải giọng offline" ở Cài đặt (cạnh khung API key); thẻ giọng offline trong thư viện.
5. Kiểm thử: giả lập `subprocess` trong `tests/test_core.py`; thử thật `piper` trên Linux/Windows.

## Ý tưởng còn lại

Tự tạo phụ đề từ video (nhận dạng giọng nói, cần mô hình tải thêm), sửa & đọc lại từng câu mà không tạo lại cả bài,
nhân bản giọng của chính người dùng (cần dịch vụ cloud hỗ trợ và có đồng ý rõ ràng của chủ giọng).
Zalo AI / Viettel AI chưa thêm vì chưa đọc được tài liệu API.

## Build bản Windows

- Spec: `packaging/MinkVoice.spec` (PyInstaller, onedir). Trên Windows: `pip install -r requirements.txt pyinstaller`
  rồi `pyinstaller packaging/MinkVoice.spec`.
- Bản portable = thư mục `dist/MinkVoice` + thư mục `ffmpeg/` (ffmpeg.exe bản Windows + `README-ffmpeg.txt` ghi chú GPL)
  + file `portable.txt` (đánh dấu lưu dữ liệu cạnh exe). Nén zip thành `MinkVoice-<phiên bản>-windows-portable.zip` (~58 MB).
- Workflow `.github/workflows/windows.yml` tự build khi đẩy mã (trước đó từng bị chặn vì tài khoản GitHub chưa thanh toán).
- Tự kiểm tra: `MinkVoice.exe --selftest`. Chạy thử không cần mạng: `MINKVOICE_FAKE=1 python -m minkvoice`.

## Lưu ý khi làm tiếp

- Giọng nhân vật (trẻ em, người già…) là xử lý âm thanh trên giọng gốc Edge nên kém tự nhiên hơn giọng cloud thật.
- Ảnh theme mẫu của người dùng không đưa vào repo (bản quyền); các chủ đề là bản tự vẽ lại, dùng linh vật Mink của người dùng.
- Không dùng giọng nói để mạo danh người thật.
