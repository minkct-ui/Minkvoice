# MinkVoice — hướng dẫn cho mọi phiên làm việc

Chủ dự án dùng **nhiều tài khoản Claude luân phiên và xoá phiên sau mỗi lần làm**. Vì vậy **repo này là nơi lưu duy nhất**:
mọi thứ cần để làm tiếp phải nằm trong repo (mã nguồn, ghi chú, bản build). Không giả định phiên trước còn tồn tại.

## Khi bắt đầu phiên mới
1. Đọc `HANDOFF.md` (hiện trạng, việc dang dở, cách build) và `README.md` (tính năng).
2. Nhánh chính là **`main`** — luôn là bản mới nhất. Nếu phiên đang đứng trên nhánh khác, chạy `git fetch origin main && git merge origin/main`
   trước khi làm.
3. Chạy `python -m pytest -q` để chắc nền đang xanh (hiện 43 bài).
4. Bản Windows đã build sẵn nằm ở **nhánh `builds`** của repo (xem mục "Bản build mới nhất" trong `HANDOFF.md`) — không cần build lại nếu chỉ cần thử hoặc gửi cho chủ dự án.

## Khi kết thúc phiên (làm đủ, vì phiên sẽ bị xoá)
Chủ dự án **đã cho phép sẵn** việc gộp vào `main` và đẩy `main`; không cần hỏi lại:
1. Chạy kiểm thử; nếu đổi mã ảnh hưởng bản Windows thì build lại và chạy `--selftest` (cách làm trong `HANDOFF.md`).
2. Cập nhật `HANDOFF.md`: việc đã xong, việc dang dở, điều chưa kiểm chứng. Tăng `minkvoice/__init__.py` `__version__` nếu có tính năng mới.
3. `git commit`, `git push origin <nhánh của phiên>`, rồi gộp vào `main` (nhánh `main` chỉ tiến lên, không ghi đè lịch sử) và `git push origin main`.
   Nhánh mặc định trên GitHub hiện là `ccr-142925c4-ml43nq` (chưa đổi được sang `main`): **đẩy cùng commit đó lên cả hai nhánh** (`git push origin main ccr-142925c4-ml43nq` sau khi cả hai đã trỏ về commit mới nhất).
4. Nếu có bản build mới: cập nhật nhánh `builds` (`Setup.exe` + `portable.zip` + `HUONG-DAN.txt` + `LATEST.txt`; lệnh trong `HANDOFF.md`) và gửi file cho chủ dự án.
5. Không tạo Pull Request trừ khi chủ dự án yêu cầu. Không để việc quan trọng chỉ nằm trong cuộc trò chuyện hay thư mục tạm.

## Quy ước
- Giao tiếp và giao diện **bằng tiếng Việt**, giải thích đơn giản, không dùng thuật ngữ khi không cần (chủ dự án không chuyên kỹ thuật).
- Báo cáo **trung thực**: nói rõ cái gì đã chạy thử thật, cái gì chỉ viết theo tài liệu, cái gì chưa kiểm chứng (ví dụ chưa thử trên Windows thật, giọng cloud chưa gọi thật).
- Ưu tiên **nhẹ máy, mượt, ổn định** (yêu cầu quan trọng nhất của chủ dự án). Đọc tiếng Việt phải tốt.
- Làm xong rồi mới báo cáo, kèm hình minh hoạ giao diện (chụp bằng Playwright, xem cách trong `HANDOFF.md`) và gửi file bản Windows.
- Không đưa ảnh/tài sản có bản quyền của bên thứ ba vào repo. Không dùng giọng nói để mạo danh người thật.
- Không commit khoá API, `data/`, file build lớn (`dist/`, `*.zip`, `*.exe`) vào `main` — bản build chỉ để ở nhánh `builds`.
