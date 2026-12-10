# MinkVoice — ghi chú bàn giao (v1.6.0)

Tài liệu này để người (hoặc phiên Claude) làm tiếp nắm nhanh: đang ở đâu, còn thiếu gì, đã biết gì.

## v1.6.0 — sửa "giọng đọc lỗi hết, toàn miền Nam, không có giọng Bắc" (12/2026)

Chủ dự án báo như trên. Đã kiểm tra bằng đo đạc thật (mạng thật trong phiên cloud), kết quả và cách sửa:
1. **Bộ 24 giọng offline "vivos" hỏng thật** → đã BỎ. Bảng âm (`phoneme_id_map`) của mô hình `vi-vivos-x-low` không có ký hiệu
   thanh `2,4,5,6` (huyền, hỏi, ngã, nặng) mà espeak-ng xuất ra → Piper báo `Missing "2","4","5","6"` và bỏ qua, nên
   "ma / mà / mả / mã / mạ" đọc như nhau. Whisper (small) nghe lại 5 câu mẫu: vivos sai **30–38%** chữ, Edge/Google 8–12%,
   vais1000 13%. (Mô hình `vi_VN-25hours_single-low` cũng thiếu y như vậy — đừng thêm.) Còn lại 1 giọng offline: vais1000.
   Bản mới tự xoá file vivos cũ khi khởi động (`offline.remove_legacy`). Id cũ `piper|<số>` báo lỗi rõ ràng (TTSFatal).
2. **Vùng miền ghi sai**: đo cao độ thanh hỏi/ngã (Bắc: hỏi đi xuống, ngã vút lên; Nam: hai thanh như nhau, hỏi uốn lên).
   Google Dịch (gTTS) đúng kiểu Bắc (chênh ~+9 bán cung giữa ngã và hỏi). **Hoài My và Nam Minh (Microsoft) đọc hỏi uốn lên →
   miền Nam**, khớp với tai chủ dự án. Đã đổi nhãn chúng + 29 giọng nhân vật dựng từ chúng sang "Miền Nam".
   vais1000: tài liệu bộ dữ liệu VAIS-1000 ghi "northern accent" → miền Bắc.
3. **Thêm 7 giọng miền Bắc miễn phí** (nhóm "Giọng miền Bắc — miễn phí (Google)"): Nữ miền Bắc, đọc chậm, phát thanh viên,
   cô giáo, bé gái, bà cụ, loa phường Hà Nội — dựng từ giọng Google + tốc độ/cao độ/hiệu ứng ffmpeg. Whisper chấm 10–13% (ngang Edge).
   **Chưa có giọng NAM miền Bắc miễn phí** (Microsoft/Google không có; Piper không có mô hình đáng tin) — chỉ có ở nhóm cần key:
   FPT.AI Lê Minh, Google Cloud vi-VN (Wavenet/Neural2 B, D…).
4. **Giọng online lỗi kết nối**: `edge-tts` (aiohttp) và `gTTS` (requests) chỉ tin bộ chứng chỉ certifi → máy có phần mềm diệt virus
   / tường lửa quét HTTPS sẽ lỗi mọi giọng online. Thêm `truststore` (`minkvoice/certs.py`, gọi trong `server.main`): dùng kho chứng chỉ
   Windows, vẫn tin certifi. Trong phiên cloud (có proxy chèn chứng chỉ) đây chính là thứ làm Edge/Google chạy được.
   Thông báo lỗi giờ nói rõ nguyên nhân (`engines.net_hint`: chứng chỉ/diệt virus, 403/đồng hồ lệch, mất mạng, 429).
   Đối chứng: bản 1.5.0 cũ chạy `--selftest --online` dưới Wine trong phiên cloud **vẫn gọi được Edge** → không chứng minh được
   giọng online là nguyên nhân "lỗi hết"; lỗi chắc chắn đo được là bộ vivos mất dấu (mục 1). truststore chỉ là phòng ngừa.
   Nếu chủ dự án còn gặp lỗi giọng online, xin ảnh chụp thông báo (giờ đã ghi rõ nguyên nhân) hoặc file `minkvoice.log` trong thư mục dữ liệu.
5. Bản Windows 1.6.0 build lại trong phiên cloud (Wine): `MinkVoice.exe --selftest --online` → **18/18** (gồm Edge + Google gọi thật,
   giọng offline vais1000 bằng `piper.exe`). Build PyInstaller dưới Wine ở chế độ nền phải nối ra `| cat > log` (ghi thẳng file thì
   Python Windows báo "init_sys_streams: Invalid handle"). Gói `proxy_tools` cần tạo wheel bằng `/usr/local/bin/python -m pip wheel --use-pep517`.

Công cụ đo (không nằm trong repo, viết lại nếu cần): tổng hợp từng cặp từ "bả/bã, mả/mã, nghỉ/nghĩ, bảo/bão…", tách cao độ (YIN)
rồi so độ vút cuối âm tiết; và `faster-whisper` model `small` (`pip install faster-whisper`) nghe lại câu mẫu, tính tỉ lệ sai chữ.

## Hiện trạng

Đã xong và có kiểm thử (`python -m pytest -q` → 47 đạt; `--selftest --online` → 18/18 trên Linux có mạng thật):
- Thư viện ~100 giọng (50 miễn phí: 31 miền Nam từ Microsoft, 7 miền Bắc từ Google, 12 đa ngôn ngữ), 17 hiệu ứng giọng (`voices.py`, `audio.py`).
- Giọng cao cấp qua API key: Google Cloud, FPT.AI, ElevenLabs (`cloud.py`, `config.py`).
- Lồng tiếng theo SRT/VTT, nhập .txt/.docx/.srt/.vtt, cân âm lượng -16 LUFS.
- Giọng offline Piper (`offline.py`).
- Tạo hàng loạt (`pipeline.generate_batch`, `POST /api/batch`, tab "Hàng loạt").
- 11 chủ đề, mỗi chủ đề có bộ icon SVG riêng (`static/icons.js`, `static/themes.css`).

## Chưa kiểm chứng (nên thử trên máy thật có Internet)

- Edge + Google **đã gọi thật** ở v1.6.0 (mọi giọng miễn phí đều tạo được). FPT.AI, Google Cloud, ElevenLabs vẫn chưa gọi thật (chưa có key).
  Phần cloud viết theo tài liệu công khai + kiểm thử giả lập. Nếu lỗi khi nhập key, xem `cloud.py`
  (header FPT hiện gửi cả `api-key` và `api_key`; danh sách giọng Google dự phòng trong `voices.GCP_FALLBACK`).
- Bản Windows mới chỉ chạy thử dưới Wine, chưa thử trên Windows thật (SmartScreen sẽ cảnh báo vì chưa ký số).

## Giọng offline (Piper) — v1.4.0, HD v1.5.0, **v1.6.0 bỏ bộ vivos (đọc sai dấu), chỉ còn vais1000** — phần dưới là lịch sử

- `offline.py`: tải chương trình `piper` + mô hình `vi-vivos-x-low` từ GitHub releases của rhasspy/piper (≈48 MB) vào
  `<dữ liệu>/models/piper`, giải nén an toàn (chặn zip-slip / symlink lạ), đọc thử một câu rồi mới thay bản cài,
  huỷ được giữa chừng. Windows 64-bit và Linux x86_64 (các nền tảng khác báo "chưa hỗ trợ").
- `engines.py`: engine `piper` (gọi `piper -m … -s <id> -f out.wav -q`, văn bản qua stdin, gộp xuống dòng vì Piper coi mỗi
  dòng là một câu); tốc độ / cao độ / hiệu ứng áp bằng ffmpeg như engine cloud. Tối đa 2 tiến trình Piper cùng lúc,
  ưu tiên thấp, không hiện cửa sổ đen trên Windows.
- `voices.py`: 24 giọng (12 nam, 12 nữ) khoá cho tới khi cài. Mô hình có 65 người đọc; đã đo cao độ từng người
  (nam 106–190 Hz, nữ 229–320 Hz, hai nhóm tách hẳn nhau) và chọn 12 người mỗi giới có nhiễu nền thấp nhất
  (danh sách `offline.SPEAKERS`). Nhãn "trầm / vừa / cao" theo cao độ. Chưa phân biệt được độ tuổi → đặt chung "thanh niên".
- API: `GET /api/offline`, `POST /api/offline/install` (tác vụ nền có tiến độ), `DELETE /api/offline`.
- Giao diện: thẻ "Giọng offline" trong Cài đặt; bộ lọc Nguồn → Offline; thẻ giọng bị khoá có nút "Tải giọng offline".
- Đã thử thật: tải + cài + đọc trên Linux (4 giây), `piper.exe` Windows chạy trong bản exe dưới Wine (selftest 16/16).
- **Giọng HD (v1.5.0)**: mô hình `vi_VN-vais1000-medium` (1 giọng nữ, 22,05 kHz, ≈63 MB) tải từ Hugging Face
  (`rhasspy/piper-voices`), tách riêng trong Cài đặt → Giọng offline (mỗi gói có nút Tải / Gỡ riêng). Bản Piper 2023.11.14
  không đọc được vài phoneme nhiều ký tự trong file cấu hình → `offline._patch_config` bỏ các khoá đó. Id giọng: `piper|vais1000`.
  Đã thử thật: tải, cài, đọc và giao diện trên Linux. Mô hình vivos (x_low) chất lượng thấp hơn Hoài My / Nam Minh / giọng cao cấp.
  "HD tốt hơn" mới chỉ dựa vào thông số mô hình (medium, 22 kHz), **chưa nghe so sánh bằng tai**.
- Chưa nghe thử bằng tai (chỉ kiểm tra độ dài, cao độ, độ ồn): nên nghe từng giọng và chỉnh nhãn nếu cần.

## Ý tưởng còn lại

Tự tạo phụ đề từ video (nhận dạng giọng nói, cần mô hình tải thêm), sửa & đọc lại từng câu mà không tạo lại cả bài,
nhân bản giọng của chính người dùng (cần dịch vụ cloud hỗ trợ và có đồng ý rõ ràng của chủ giọng).
Zalo AI / Viettel AI chưa thêm vì chưa đọc được tài liệu API.

## Build bản Windows

- Spec: `packaging/MinkVoice.spec` (PyInstaller, onedir). Trên Windows: `pip install -r requirements.txt pyinstaller`
  rồi `pyinstaller packaging/MinkVoice.spec`.
- Gắn thư mục `ffmpeg/` (ffmpeg.exe bản Windows + `README-ffmpeg.txt` ghi chú GPL) vào `dist/MinkVoice`.
- **Bộ cài** `MinkVoice-<phiên bản>-Setup.exe`: `packaging/build-installer.sh dist/MinkVoice <thư mục xuất>`
  (NSIS, `packaging/installer.nsi`; chạy được trên Linux: `apt install nsis`). Cài theo người dùng, không cần Admin,
  Start Menu + Desktop (tuỳ chọn), mục gỡ cài đặt trong Settings → Apps, nâng cấp cài đè, gỡ hỏi có xoá dữ liệu không.
  Đã chạy thử thật bằng Wine 32-bit (`apt install wine32:i386`): cài im lặng `Setup.exe /S /D=C:\Test\MinkVoice`, app đã cài chạy
  selftest 16/16, cài đè dọn file cũ, gỡ `/S` xoá shortcut + registry và giữ dữ liệu. Chưa thử trên Windows thật.
  `packaging/installer.iss` (Inno Setup) là bản song song dùng trong workflow GitHub Actions — nhớ cập nhật cả hai khi đổi hành vi bộ cài.
- **Bản portable**: thư mục `dist/MinkVoice` + file `portable.txt` (đánh dấu lưu dữ liệu cạnh exe), nén zip (~58 MB).
  Bộ cài **không** chứa `portable.txt`.
- Workflow `.github/workflows/windows.yml` tự build khi đẩy mã (trước đó từng bị chặn vì tài khoản GitHub chưa thanh toán).
- Tự kiểm tra: `MinkVoice.exe --selftest`. Chạy thử không cần mạng: `MINKVOICE_FAKE=1 python -m minkvoice`.
- Chạy exe bằng Wine để thử: dùng Wine 64-bit cho app; cần `wine32:i386` mới chạy được các chương trình 32-bit như bộ cài NSIS/Inno.

## Bản build mới nhất — nhánh `builds`

Bản Windows đã build **không nằm trên `main`** (quá nặng, sẽ làm mọi phiên clone chậm). Chúng nằm ở nhánh riêng **`builds`**
(chỉ có 1 commit, mỗi lần có bản mới thì **ghi đè** bằng bản mới nhất — nên nhánh này luôn nhẹ và luôn là bản gần nhất):
- `MinkVoice-<phiên bản>-Setup.exe` — bộ cài (khuyên dùng);
- `MinkVoice-<phiên bản>-windows-portable.zip` — bản giải nén là chạy;
- `HUONG-DAN.txt` — hướng dẫn cho người dùng; `LATEST.txt` — phiên bản, commit nguồn, SHA-256.

(GitHub Releases không dùng được trong phiên cloud: API trả 403 "not permitted for this session type"; đổi nhánh mặc định cũng bị chặn.)

**Lấy bản build trong một phiên mới:**
`git fetch origin builds --depth 1 && mkdir -p /tmp/builds && git archive FETCH_HEAD | tar -x -C /tmp/builds`
rồi gửi cho chủ dự án bằng công cụ gửi file; chủ dự án cần cả hai bản trong một file zip thì gộp `Setup.exe` + `portable.zip` + `HUONG-DAN.txt`
(zip kiểu STORED, ~103 MB — quá 100 MB nên **không** đưa file gộp lên git, chỉ gửi trực tiếp).

**Cập nhật nhánh `builds` sau khi build bản mới** (không cần checkout, dùng lệnh nền của git):
```
IDX=$(mktemp -u); export GIT_INDEX_FILE=$IDX
for f in MinkVoice-X-Setup.exe MinkVoice-X-windows-portable.zip HUONG-DAN.txt LATEST.txt; do
  git update-index --add --cacheinfo 100644,$(git hash-object -w "$f"),"$f"; done
TREE=$(git write-tree); unset GIT_INDEX_FILE
C=$(git commit-tree "$TREE" -m "Bản build X"); git push --force origin "$C:refs/heads/builds"
```
Mỗi file phải nhỏ hơn 100 MB (giới hạn GitHub; trên 50 MB chỉ bị cảnh báo).

**Nhánh mặc định trên GitHub:** đã đổi sang `main` (chủ dự án làm xong). Chỉ cần đẩy `main`.

## Dựng môi trường build trong hộp cát Linux (không có máy Windows)

Cách đã dùng để build + thử `MinkVoice.exe` ngay trong phiên Claude cloud (ngoài ra GitHub Actions hoặc máy Windows đều được):
1. Wine: `apt-get install -y wine64` (thêm `wine32:i386` nếu cần chạy bộ cài 32-bit: `dpkg --add-architecture i386 && apt-get update`).
2. Python Windows: tải gói NuGet `https://www.nuget.org/api/v2/package/python/3.12.8`, giải nén (zip) → `tools/python.exe`; cài `pip`
   (`python.exe -m ensurepip`), rồi `pip install -r requirements.txt pyinstaller` bằng chính Python đó chạy dưới Wine
   (`tools/winrun.sh <python.exe> -m pip …`). Gói pywebview cần `bottle`, `proxy_tools` (tải wheel `any` về thư mục `wheels/` nếu không ra mạng).
3. ffmpeg Windows: `pip download imageio-ffmpeg --platform win_amd64 --only-binary=:all: --no-deps -d ffdl`, giải nén wheel,
   lấy `ffmpeg-win-x86_64-*.exe` đặt tên `ffmpeg.exe` vào `dist/MinkVoice/ffmpeg/` cùng `README-ffmpeg.txt` (ghi chú giấy phép GPL).
4. `pyinstaller packaging/MinkVoice.spec --noconfirm --distpath dist --workpath work` (chạy bằng Python Windows dưới Wine),
   gắn `ffmpeg/`, rồi `tools/winrun.sh dist/MinkVoice/MinkVoice.exe --selftest` → phải "16/16 bước đạt".
5. Giọng offline để thử: `MINKVOICE_PIPER_DIR` trỏ tới thư mục có `piper/piper.exe` + `vi-vivos-x-low.onnx(.json)` (xem `minkvoice/offline.py`).
6. Chụp ảnh giao diện: `python tools/screenshot_server.py` + Playwright (có sẵn trong cloud: `require('playwright')`).

## Hướng dẫn nhanh cho chủ dự án (mỗi tài khoản)

Mở Claude, chọn repo **MinkVoice** → Claude tự đọc `CLAUDE.md` và `HANDOFF.md`, thấy ngay mình đang ở đâu. Chỉ cần nói "làm tiếp".
Cuối mỗi phiên Claude tự cập nhật `HANDOFF.md`, đẩy lên `main` và (nếu có bản mới) cập nhật nhánh `builds`, nên phiên sau ở tài khoản khác lấy được đủ.

## Lưu ý khi làm tiếp

- Giọng nhân vật (trẻ em, người già…) là xử lý âm thanh trên giọng gốc Edge nên kém tự nhiên hơn giọng cloud thật.
- Ảnh theme mẫu của người dùng không đưa vào repo (bản quyền); các chủ đề là bản tự vẽ lại, dùng linh vật Mink của người dùng.
- Không dùng giọng nói để mạo danh người thật.
