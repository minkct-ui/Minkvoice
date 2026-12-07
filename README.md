# MinkVoice — Văn bản thành giọng nói tiếng Việt cho video

Ứng dụng chạy trên máy tính của bạn (giao diện web tiếng Việt):
dán kịch bản → chọn giọng → nhận **file giọng đọc + phụ đề** → **ghép thẳng vào video** hoặc **tạo video từ ảnh** cho TikTok / YouTube / Reels.

## Tính năng

| | |
|---|---|
| 🎙️ **Giọng neural tiếng Việt miễn phí** | Hoài My (nữ), Nam Minh (nam) của Microsoft Edge, cùng 4 giọng đa ngôn ngữ (thử nghiệm). Google làm dự phòng, eSpeak chạy offline nếu máy có cài. |
| 🎚️ **Chỉnh giọng** | Tốc độ, cao độ, âm lượng; nút “Nghe thử giọng”. |
| 🔢 **Chuẩn hoá tiếng Việt** | Tự đọc đúng số, ngày tháng, giờ, tiền (`2.490.000đ`, `50k`, `$20`), %, đơn vị (`km/h`, `m2`, `°C`), số điện thoại, viết tắt (`TP.HCM`, `UBND`, `v.v.`), số La Mã. Có nút *Xem văn bản sẽ đọc* để kiểm tra trước. |
| 📖 **Từ điển phát âm** | Tự dạy cách đọc tên riêng, thương hiệu, từ tiếng Anh (`YouTube → diu túp`). Có thể xuất ra file / nhập lại. |
| 🎭 **Hội thoại nhiều giọng** | Viết `Nam: …`, `Nữ: …`, `Người dẫn: …`, mỗi nhân vật một giọng và một tốc độ riêng. |
| ⏸️ **Ngắt nghỉ** | `[ngắt 0.5s]`, `[ngắt 1s]`, `[ngắt 500ms]`; dòng trống giữa hai đoạn tạo một nhịp nghỉ. |
| 💬 **Phụ đề tự động** | SRT và VTT căn thời gian theo từng từ. Phụ đề hiện chữ gốc (`15/8`, không phải “mười lăm tháng tám”); có thể chọn độ dài câu cho video dọc. |
| 🎬 **Ghép vào video** | Thêm giọng đọc vào video có sẵn: chỉnh âm lượng tiếng gốc, thêm nhạc nền, **tự giảm nhạc khi có giọng (ducking)**, đặt độ trễ, in phụ đề lên hình hoặc dùng phụ đề rời. |
| 🖼️ **Video từ ảnh** | Từ 1 ảnh (hoặc màu nền), giọng đọc và phụ đề, tạo video 9:16 / 16:9 / 1:1 / 4:5, có hiệu ứng zoom chậm và nhạc nền. |
| 📦 **Xuất file cho dựng phim** | MP3 / WAV / M4A, cân bằng âm lượng chuẩn -16 LUFS, tách **từng đoạn thành file riêng** để đặt theo từng cảnh, tải trọn bộ ZIP. |
| 🕘 **Lịch sử** | Nghe lại, tải lại, mở lại văn bản cũ. Đoạn đã đọc được lưu cache nên sửa vài câu rồi tạo lại sẽ rất nhanh. |
| 📄 **Mẫu kịch bản** | Quảng cáo, tin tức, review phim, hội thoại, kể chuyện, video hướng dẫn. |

## Cài đặt & chạy

Cần có:
1. **Python 3.10+**: <https://www.python.org/downloads/> (trên Windows nhớ tick *Add Python to PATH*)
2. **ffmpeg**:
   - Windows: mở PowerShell và chạy `winget install ffmpeg`
   - macOS: `brew install ffmpeg`
   - Ubuntu: `sudo apt install ffmpeg`
3. Kết nối Internet (giọng Edge/Google đọc trên máy chủ).

Chạy:
- **Windows**: bấm đúp `run.bat`
- **macOS / Linux**: `./run.sh`

Lần chạy đầu tiên script tự cài thư viện, sau đó trình duyệt tự mở <http://127.0.0.1:8000>.

Cách chạy thủ công:

```bash
pip install -r requirements.txt
python -m minkvoice.server            # --port 8000 --host 0.0.0.0 --no-browser
```

> Muốn dùng trên điện thoại trong cùng mạng WiFi: chạy với `--host 0.0.0.0` rồi mở `http://<IP-máy-tính>:8000`.

Dữ liệu (âm thanh, video, cache) nằm trong thư mục `data/`. Có thể đổi chỗ lưu bằng biến môi trường `MINKVOICE_DATA`.
Nếu mạng phải đi qua proxy, đặt biến `MINKVOICE_PROXY=http://...`.

## Cách viết kịch bản

```text
Chào mừng các bạn quay lại kênh! Hôm nay ngày 15/8, giá chỉ 99.000đ.
[ngắt 1s]
Nữ: Anh ơi, cuối tuần này mình đi đâu chơi nhỉ?
Nam: Đi Đà Lạt đi em, bay khoảng 1 tiếng thôi.

Người dẫn: Và thế là chuyến đi bắt đầu...
```

- Bật **Hội thoại nhiều giọng** để dùng `Tên: lời thoại`. Tên nhân vật đặt trong bảng bên phải.
- Dòng trống tạo một nhịp nghỉ (chỉnh độ dài ở mục *Nghỉ giữa các đoạn*).

## Quy trình ghép video gợi ý

1. Viết kịch bản, chọn giọng, bấm **Tạo giọng nói**, nghe lại và bấm vào từng câu phụ đề để kiểm tra.
2. Có câu đọc sai thì thêm từ vào **Từ điển phát âm** rồi tạo lại (các câu không đổi được lấy từ cache nên rất nhanh).
3. Bấm **Ghép vào video →**, tải video lên, thêm nhạc nền nếu cần, bấm **Ghép video**.
4. Nếu dùng CapCut / Premiere: tải **WAV** và **SRT** (hoặc ZIP từng đoạn) rồi kéo vào timeline.

## Cấu trúc mã nguồn

```
minkvoice/
  normalize.py   Chuẩn hoá tiếng Việt (số → chữ, ngày, tiền, viết tắt…)
  script.py      Phân tích kịch bản: đoạn, [ngắt], hội thoại nhiều giọng
  engines.py     Bộ máy đọc: Edge, Google, eSpeak, Demo
  subtitles.py   Chia câu phụ đề, căn thời gian theo từ, xuất SRT/VTT
  audio.py       ffmpeg: giải mã, ghép, chuẩn hoá âm lượng, xuất file
  pipeline.py    Quy trình văn bản → giọng nói + phụ đề, cache, lịch sử
  video.py       Ghép video, ducking, phụ đề ASS, video từ ảnh
  server.py      API FastAPI + phục vụ giao diện
  static/        Giao diện web (HTML/CSS/JS thuần)
tests/           Kiểm thử (pytest)
```

Chạy kiểm thử: `pip install pytest && python -m pytest -q`.
Chạy thử không cần Internet (giọng đọc được thay bằng tiếng bíp): `MINKVOICE_FAKE=1 python -m minkvoice.server`.

## Lưu ý

- Giọng **Edge** dùng dịch vụ đọc miễn phí của trình duyệt Microsoft Edge, không phải API chính thức nên có thể bị giới hạn hoặc thay đổi bất cứ lúc nào. Nếu làm thương mại số lượng lớn, nên chuyển sang **Azure Speech** (cùng giọng, có hợp đồng, có thêm phong cách cảm xúc) hoặc nhà cung cấp Việt Nam như **FPT.AI, Viettel AI, Zalo AI** (nhiều giọng vùng miền hơn). Nhờ `engines.py` tách riêng, chỉ cần thêm một hàm engine mới.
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
