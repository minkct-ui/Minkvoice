# MinkVoice — Văn bản thành giọng nói tiếng Việt cho video

Phần mềm Windows (chạy được cả macOS/Linux) có giao diện tiếng Việt và linh vật **Mink**:
dán kịch bản → chọn giọng → nhận **giọng đọc + phụ đề** → **ghép thẳng vào video**, **tạo video từ ảnh**,
hoặc **lồng tiếng theo file phụ đề SRT**.

## Tính năng

| | |
|---|---|
| 🎧 **Thư viện ~100 giọng** | Lọc theo **nam / nữ**, **trẻ em / thanh niên / trung niên / cao tuổi**, **Bắc / Trung / Nam**, miễn phí hay cao cấp; tìm kiếm, ★ yêu thích, nghe thử ngay trên thẻ giọng. |
| 🆓 **50 giọng miễn phí** | **Miền Nam**: Hoài My, Nam Minh (Microsoft Edge neural, tự nhiên nhất trong nhóm miễn phí) và **29 giọng nhân vật** dựng từ hai giọng này: em bé, bé gái, bé trai, cậu bé, nữ sinh, thiếu nữ, MC nam/nữ, cô giáo, người mẹ, chú trung niên, người kể chuyện, ông cụ, cụ ông, bà cụ, bà ngoại, chị bán hàng livestream, chuyên gia, loa phường, radio, điện thoại, robot, sóc chuột, quái vật, kể chuyện ma, thì thầm…. **Miền Bắc**: 7 giọng dựng từ giọng nữ Google chuẩn Hà Nội (thường, đọc chậm, phát thanh viên, cô giáo, bé gái, bà cụ, loa phường Hà Nội). Cùng 12 giọng đa ngôn ngữ (vai người nước ngoài). Giọng **nam miền Bắc** hiện chỉ có ở nhóm cao cấp (FPT.AI Lê Minh, Google Cloud). |
| 📴 **Giọng offline (Piper)** | Bấm *Tải về* trong Cài đặt → Giọng offline (≈85 MB, một lần) → **giọng nữ miền Bắc** đọc **không cần Internet**, đủ dấu, âm thanh 22 kHz, ghép được hiệu ứng giọng. Chất lượng vừa phải, hợp khi mất mạng. (Bộ 24 giọng offline của bản 1.4–1.5 đã bỏ vì đọc sai dấu thanh.) |
| 💎 **Giọng cao cấp (tuỳ chọn, cần API key của bạn)** | **FPT.AI**: 9 giọng bản xứ 3 miền (Ban Mai, Lê Minh, Mỹ An, Gia Huy, Lan Nhi, Minh Quang…). **Google Cloud**: ~40 giọng vi-VN (Chirp 3 HD, Neural2, WaveNet). **ElevenLabs**: kho giọng lớn và giọng nhân bản của riêng bạn. Danh sách giọng tự tải khi nhập key. |
| 🪄 **Hiệu ứng giọng** | 16 hiệu ứng (trẻ em, người già, trầm ấm, phát thanh viên, radio, điện thoại, loa phường, hội trường, hang động, robot, thì thầm…) áp được cho **mọi** giọng, kể cả giọng cao cấp. Không làm lệch phụ đề. |
| 🎚️ **Chỉnh giọng** | Tốc độ, cao độ, âm lượng; nghe thử. |
| 🔢 **Chuẩn hoá tiếng Việt** | Đọc đúng số, ngày tháng, giờ, tiền (`2.490.000đ`, `50k`, `$20`), %, đơn vị (`km/h`, `m2`, `°C`), khoảng (`18-24°C`), viết tắt (`TP.HCM`, `UBND`), số La Mã. Nút *Xem văn bản sẽ đọc* để kiểm tra trước. |
| 📖 **Từ điển phát âm** | Dạy cách đọc tên riêng, thương hiệu, từ tiếng Anh. Xuất / nhập file. |
| 🎭 **Hội thoại nhiều giọng** | `Nam: …`, `Nữ: …`, `Bé: …`, `Ông: …` — mỗi nhân vật chọn giọng từ thư viện. |
| 🎬 **Lồng tiếng theo phụ đề** | Nhập / kéo thả file **.srt / .vtt**: mỗi câu đọc **đúng mốc thời gian**, câu dài hơn khoảng trống tự đọc nhanh hơn (tối đa 1,2–1,75×). Hỗ trợ `Tên: lời` để mỗi nhân vật một giọng. |
| 📥 **Nhập file** | .txt (UTF-8, UTF-16, bảng mã Windows cũ), .docx (Word), .srt, .vtt, .md — bấm *Nhập file* hoặc kéo thả vào ô văn bản. |
| 🗂️ **Tạo hàng loạt** | Thêm nhiều file (.txt/.docx/.srt/.vtt) hoặc tách ô soạn thảo theo dòng `---` → mỗi phần thành 1 file giọng + phụ đề, tải tất cả trong **1 file ZIP** (đặt tên `01-…`, `02-…` sẵn thứ tự). Mục lỗi không làm hỏng cả lượt. |
| 💬 **Phụ đề tự động** | SRT / VTT căn theo từng từ, giữ chữ gốc (`15/8`); chọn độ dài câu cho video dọc. |
| 🎞️ **Ghép vào video** | Âm lượng tiếng gốc, nhạc nền, **ducking**, độ trễ, phụ đề in lên hình (phông Việt kèm sẵn) hoặc rời; giới hạn 1080p/720p cho máy yếu; tự dùng card đồ hoạ NVIDIA/Intel/AMD nếu có. |
| 🖼️ **Video từ ảnh** | 9:16 / 16:9 / 1:1 / 4:5, nền mờ, zoom chậm, nhạc nền. |
| 📦 **Xuất cho dựng phim** | MP3 / WAV / M4A, -16 LUFS, tách từng đoạn, ZIP trọn bộ. |
| 🎨 **11 chủ đề + bộ icon riêng** | Đêm, Việt Nam, Sen & Lúa, Kawaii, Đêm sao, Hoàng hôn Anime, Neon Cyber, Neumorphism, Hoàng hôn núi, Kính trong, Pastel — mỗi chủ đề có màu, phông và **bộ icon SVG phong cách riêng** (sao vàng, lấp lánh, phát sáng neon, huy hiệu nổi, kính mờ…). Ảnh nền riêng, bo góc, cỡ chữ, chế độ nhẹ. |
| ⌨️ **Phím tắt** | `Ctrl+Enter` tạo giọng · `Alt+N` nghe thử · `Ctrl+L` thư viện giọng · `Ctrl+O` nhập file · `Ctrl+Shift+P` xem văn bản sẽ đọc · `Alt+1…7` chuyển tab. |
| 🕘 **Lịch sử & cache** | Nghe/tải/mở lại; câu đã đọc được lưu cache (tự dọn khi quá 400 MB). |

## Cài đặt trên Windows

**Cách 1 — bộ cài `MinkVoice-<phiên bản>-Setup.exe` (khuyên dùng):** bấm đúp, chọn thư mục (mặc định
`%LOCALAPPDATA%\Programs\MinkVoice`, **không cần quyền Admin**), tuỳ chọn biểu tượng ngoài Desktop. Có lối tắt trong Start Menu và mục
gỡ cài đặt trong *Settings → Apps*; nâng cấp chỉ cần chạy bộ cài mới (dữ liệu, lịch sử, API key giữ nguyên). Khi gỡ, bộ gỡ hỏi có xoá luôn
dữ liệu (`%LOCALAPPDATA%\MinkVoice`) hay không, mặc định giữ lại.

**Cách 2 — bản portable `MinkVoice-<phiên bản>-windows-portable.zip`:** giải nén, bấm đúp `MinkVoice.exe`, không cài gì vào máy
(hợp để mang theo USB). Dữ liệu lưu ngay trong thư mục `data/` cạnh exe; xoá file `portable.txt` để lưu vào `%LOCALAPPDATA%\MinkVoice`.

Cả hai bản đều kèm sẵn ffmpeg, không cần cài Python. Lần đầu Windows SmartScreen có thể cảnh báo vì phần mềm chưa ký số:
bấm *More info → Run anyway*. Trong tab *Cài đặt* có nút tạo lối tắt ngoài Desktop.

**Tự đóng gói:** trên máy Windows `pip install -r requirements.txt pyinstaller` rồi `pyinstaller packaging/MinkVoice.spec`
(gắn thư mục `ffmpeg/` vào `dist/MinkVoice`). Bộ cài: `packaging/build-installer.sh dist/MinkVoice dist` (cần NSIS, chạy được cả trên
Linux: `sudo apt install nsis`) hoặc `packaging/installer.iss` (Inno Setup, dùng trong workflow GitHub Actions `.github/workflows/windows.yml`).

**Chạy từ mã nguồn:** cài Python 3.10+ và ffmpeg (`winget install ffmpeg`), bấm đúp `run.bat`.

Cần Internet cho giọng Edge/Google/cao cấp. Không có mạng vẫn dùng được ghép video, video từ ảnh, lịch sử.

### Giọng cao cấp (không bắt buộc)

Vào tab **Cài đặt → Giọng đọc cao cấp (API key)**, dán key rồi bấm *Lưu & kiểm tra*. Key chỉ lưu trong máy
(`config.json` ở thư mục dữ liệu) và chỉ gửi tới chính dịch vụ đó.

| Dịch vụ | Lấy key | Gói miễn phí (tham khảo) |
|---|---|---|
| FPT.AI | console.fpt.ai | ~100.000 ký tự/tháng |
| Google Cloud TTS | console.cloud.google.com → bật *Text-to-Speech API* → tạo API key | 1 triệu ký tự/tháng WaveNet/Neural2 |
| ElevenLabs | elevenlabs.io → Settings → API keys | 10.000 ký tự/tháng |

## Tối ưu & hiệu năng

- Cửa sổ dùng **WebView2 có sẵn trong Windows** (không nhúng Chromium riêng): phần xử lý khởi động ~1,5 giây và chỉ dùng **~50 MB RAM khi nghỉ** (chưa tính WebView2 do Windows quản lý; số đo trên máy thử).
- Đọc song song 4 khúc (2 khúc với FPT/ElevenLabs), ghép âm thanh **ghi thẳng ra đĩa** — văn bản 33.000 ký tự (1 giờ âm thanh) dùng tối đa ~90 MB RAM.
- Cân bằng âm lượng bằng đo EBU R128 một lượt + chỉnh tuyến tính và chặn đỉnh: 1 giờ âm thanh xử lý trong **~40 giây** thay vì 200 giây (số đo trên máy thử, không tính thời gian tải giọng từ mạng).
- ffmpeg chạy ở **mức ưu tiên thấp** nên máy vẫn mượt khi đang xuất video; video tự dùng NVENC / Quick Sync / AMF nếu có.
- Mọi tác vụ dài đều có **thanh tiến độ % và nút Huỷ**; app tự tắt khi đóng cửa sổ, không chạy ngầm.
- Chủ đề, icon, linh vật đều là CSS/SVG/WebP nhỏ; *Chế độ nhẹ* tắt hiệu ứng kính mờ và chuyển động cho máy yếu.

## Cách viết kịch bản

```text
Chào mừng các bạn quay lại kênh! Hôm nay ngày 15/8, giá chỉ 99.000đ.
[ngắt 1s]
Nữ: Anh ơi, cuối tuần này mình đi đâu chơi nhỉ?
Nam: Đi Đà Lạt đi em, bay khoảng 1 tiếng thôi.
Bé: Con cũng muốn đi!

Người dẫn: Và thế là chuyến đi bắt đầu...
```

Lồng tiếng phim / video có sẵn phụ đề: chỉ cần nhập file `.srt` — app tự nhận ra và chuyển sang chế độ lồng tiếng.

## Cấu trúc mã nguồn

```
minkvoice/
  normalize.py   Chuẩn hoá tiếng Việt (số → chữ, ngày, tiền, viết tắt…)
  script.py      Phân tích kịch bản: đoạn, [ngắt], hội thoại nhiều giọng
  engines.py     Bộ máy đọc: Edge, Google, eSpeak, Piper offline, dịch vụ cloud, Demo
  offline.py     Tải / cài / chạy giọng offline Piper
  cloud.py       Google Cloud TTS, FPT.AI, ElevenLabs (chỉ dùng thư viện chuẩn)
  voices.py      Thư viện giọng + giọng nhân vật (giới tính, tuổi, vùng miền)
  config.py      Lưu API key trên máy
  importer.py    Nhập .txt/.docx/.srt/.vtt
  subtitles.py   Phụ đề: chia câu, căn thời gian, đọc/ghi SRT/VTT
  audio.py       ffmpeg: giải mã, hiệu ứng giọng, cân bằng âm lượng, xuất file
  pipeline.py    Văn bản/phụ đề → giọng nói, cache, lịch sử
  video.py       Ghép video, ducking, phụ đề ASS, video từ ảnh
  server.py      API FastAPI + cửa sổ ứng dụng
  selftest.py    Tự kiểm tra (MinkVoice.exe --selftest)
  static/        Giao diện (HTML/CSS/JS thuần, icons.js, linh vật Mink)
packaging/       PyInstaller spec, Inno Setup
tests/           Kiểm thử (pytest)
```

Ghi chú bàn giao / việc còn dang dở: xem [HANDOFF.md](HANDOFF.md).

Kiểm thử: `python -m pytest -q`. Chạy thử không cần Internet: `MINKVOICE_FAKE=1 python -m minkvoice`.

## Lưu ý

- Giọng **Edge** dùng dịch vụ đọc miễn phí của trình duyệt Microsoft Edge, không phải API chính thức nên có thể bị giới hạn hoặc thay đổi. Làm thương mại số lượng lớn nên dùng giọng cao cấp (FPT.AI, Google Cloud…) hoặc Azure Speech.
- Giọng nhân vật (trẻ em, người già…) được tạo bằng xử lý âm thanh trên giọng gốc nên chưa tự nhiên bằng giọng thật của dịch vụ cao cấp.
- Không dùng giọng nói để mạo danh người thật.

---

## 💡 Ý tưởng mở rộng (để làm thêm nhiều sản phẩm về giọng nói)

### Cho người làm video / nội dung
1. **Lồng tiếng tự động (dubbing)**: video tiếng Anh/Trung/Hàn → nhận dạng giọng nói (Whisper) → dịch sang tiếng Việt → đọc lại khớp thời gian từng câu → ghép vào video. Đây là dịch vụ có nhiều người cần.
2. **Tự tạo phụ đề cho video có sẵn** (giọng nói → văn bản bằng Whisper), sửa chính tả rồi xuất SRT.
3. **Kịch bản bằng AI → video hoàn chỉnh**: nhập chủ đề, AI viết kịch bản 60 giây, app tự đọc, tự chọn ảnh/video minh hoạ và tự dựng. Hợp cho kênh “faceless” TikTok/YouTube Shorts.
4. **Phụ đề karaoke nhảy từng chữ** kiểu TikTok: app đã có mốc thời gian từng từ, chỉ cần xuất ASS có hiệu ứng `\k`.
5. **Sản xuất hàng loạt từ Excel**: mỗi dòng (tên sản phẩm, giá, ưu đãi) thành một video quảng cáo riêng, hợp cho shop Shopee/TikTok Shop có hàng trăm sản phẩm.
6. **Video cá nhân hoá**: “Chào chị **Lan**, cảm ơn chị đã mua hàng…”, tạo hàng loạt theo danh sách khách.

### Audio
7. **Sách nói / audio truyện**: nhập file TXT/EPUB/DOCX dài, tự chia chương, mỗi nhân vật một giọng, xuất MP3 theo chương để đăng lên YouTube hoặc Spotify.
8. **Podcast 2 người từ một bài báo/tài liệu**: AI chuyển bài viết thành cuộc trò chuyện giữa 2 người dẫn, app đọc bằng 2 giọng.
9. **Bản tin tự động mỗi sáng**: lấy tin từ RSS các báo, tóm tắt, đọc thành bản tin audio/video.
10. **Nhân bản giọng của chính bạn** (voice cloning, cần GPU): dùng mô hình mở hỗ trợ tiếng Việt như viXTTS hay F5-TTS tiếng Việt. Chỉ nhân bản giọng khi chủ giọng đồng ý.
11. **Giọng vùng miền và cảm xúc**: giọng miền Nam/Trung, đọc vui, buồn, kể chuyện, quảng cáo hào hứng.

### Cho cửa hàng, doanh nghiệp
12. **Đọc bình luận / đơn hàng khi livestream**: “Cảm ơn bạn Minh đã đặt 2 sản phẩm!” đọc theo thời gian thực.
13. **Loa gọi số thứ tự** cho phòng khám, ngân hàng, quán ăn: “Mời số 25 đến quầy số 3”.
14. **Lời chào tổng đài / nhạc chờ / thông báo loa** (siêu thị, trường học, loa phường) có nhạc nền.
15. **Bot Zalo / Telegram**: gửi văn bản vào bot, nhận lại file giọng nói.

### Học tập & hỗ trợ
16. **Đọc chính tả cho học sinh**: đọc chậm từng cụm và lặp lại; flashcard từ vựng song ngữ có giọng đọc.
17. **Đọc cho người khiếm thị**: chụp ảnh → nhận chữ (OCR) → đọc to; tiện ích trình duyệt đọc trang web tiếng Việt.
18. **Luyện phát âm / MC**: người dùng đọc theo mẫu, app so sánh và chấm điểm.

### Âm thanh
19. **Làm sạch giọng thu âm**: lọc tiếng ồn, tách giọng khỏi nhạc nền (Demucs), cân bằng âm lượng chuẩn YouTube.
20. **Đổi giọng (voice changer)** cho video ẩn danh.

### Kiếm tiền từ app này
- Bán gói theo số ký tự mỗi tháng (dạng SaaS) hoặc bán bản cài máy cho shop.
- Nhận làm dịch vụ lồng tiếng / làm video review cho shop.
- Gói “video sản phẩm hàng loạt” cho người bán hàng online.
