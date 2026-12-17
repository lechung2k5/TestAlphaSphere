# Kế Hoạch Triển Khai Dự Án OptiBot Mini-Clone (5 Tiếng)

> **Mục tiêu:** Hoàn thiện hệ thống scrape tài liệu hỗ trợ từ `support.optisigns.com` sang Markdown, nạp vào Vector Store qua Python API, cấu hình Assistant và đóng gói Docker chạy daily delta-sync job trong **5 giờ tập trung**.

---

## 1. Trọng số chấm điểm (Ngưỡng đạt: 70/75 điểm)

| Hạng mục | Điểm | Ghi chú ưu tiên |
| :--- | :---: | :--- |
| Scrape & chuẩn hóa Markdown ($\ge 30$ bài) | **25** | Dùng Zendesk API để lấy HTML sạch, tránh mất thời gian xử lý nav/ads |
| Upload Vector Store qua Python API & Assistant | **20** | **Bắt buộc** dùng API, tuyệt đối không kéo-thả thủ công trên UI |
| Daily job (delta detection, Docker, deploy, logs) | **15** | Chạy 1 lần/ngày, log rõ `added / updated / skipped` và exit `0` |
| Code clarity + `README.md` ($\le 1$ trang) | **10** | Có hướng dẫn setup, chunking, link logs, ảnh screenshot |
| *(Bonus)* Unit tests (`pytest`) | **+5** | Test hàm HTML $\to$ Markdown và hàm phát hiện delta |

---

## 2. Quyết định kỹ thuật để rút gọn từ 8h xuống 5h

1. **Zendesk Help Center API thay cho cào HTML thuần:** Gọi API công khai của `support.optisigns.com` để nhận JSON chứa `title`, `body` (HTML nội dung chính), `html_url`, `updated_at`, `id`. Giảm ~1.5 giờ xử lý DOM rác.
2. **OpenAI Assistants + Vector Store (hoặc Google Gemini File Search):** Tận dụng SDK có sẵn để tự động chunking (`500` tokens / `100` overlap) và trả về trích dẫn `Article URL:`.
3. **Nền tảng chạy Cron Job nhanh:** Đóng gói `Dockerfile` chạy `main.py` 1 lần rồi thoát (`exit 0`), deploy lên **Render Cron Job**, **Railway**, hoặc **Fly.io** để có lịch chạy hằng ngày và link logs.

---

## 3. Lộ trình chi tiết theo mốc thời gian

### Block 1 (0:00 – 0:30 | 30 phút): Warm-up & Khởi tạo
- [ ] Tạo tài khoản trial trên `optisigns.com`, chat thử với OptiBot để nắm phong cách trả lời.
- [ ] Lấy API key từ **OpenAI** (`platform.openai.com`) hoặc **Google AI Studio** (`aistudio.google.com`).
- [ ] Hoàn thiện cấu trúc repo (tên repo **không** chứa chữ `optisigns`):
  - `main.py`, `scraper.py`, `uploader.py`
  - `requirements.txt`, `.env.sample`, `.gitignore`
  - `Dockerfile`, `README.md`

### Block 2 (0:30 – 1:45 | 1 giờ 15 phút): Scrape & Chuẩn hóa Markdown (`25đ`)
- [ ] Viết `scraper.py` gọi Zendesk API lấy tối thiểu **30 bài viết** (đảm bảo có bài về *"How do I add a YouTube video?"*).
- [ ] Chuyển đổi `body` HTML sang Markdown sạch (`markdownify` / `html2text`):
  - Giữ nguyên headings, code blocks, danh sách và links (chuyển relative links thành absolute links nếu cần).
  - Loại bỏ thẻ thừa/ads/navigation nếu còn sót.
- [ ] Chèn metadata ở đầu mỗi file `<slug>.md` trong thư mục `articles/`:
  ```markdown
  # <Tiêu đề bài viết>
  Article URL: <html_url>
  Updated At: <updated_at>
  ```
- [ ] Kiểm tra ngẫu nhiên 3–5 file `.md` để xác nhận định dạng sạch và đọc được.

### Block 3 (1:45 – 3:00 | 1 giờ 15 phút): Upload Vector Store qua API & Assistant (`20đ`)
- [ ] Viết `uploader.py` sử dụng Python SDK để:
  - Upload các file `.md` lên nền tảng AI và gắn vào Vector Store / Knowledge Base.
  - Ghi log tổng số file và số chunks đã embed.
- [ ] Tạo Assistant trên OpenAI Playground UI hoặc Google AI Studio, gắn với Vector Store vừa tạo và dán **nguyên văn System Prompt**:
  > You are OptiBot, the customer-support bot for OptiSigns.com.
  > - Tone: helpful, factual, concise.
  > - Only answer using the uploaded docs.
  > - Max 5 bullet points; else link to the doc.
  > - Cite up to 3 "Article URL:" lines per reply.
- [ ] **Sanity Check:** Hỏi `"How do I add a YouTube video?"` trên Playground/AI Studio, xác minh câu trả lời đúng và có trích dẫn `Article URL:`, sau đó **chụp ảnh màn hình**.

### Block 4 (3:00 – 4:15 | 1 giờ 15 phút): Delta Detection, Docker & Deploy (`15đ`)
- [ ] Viết `main.py` điều phối toàn bộ chu trình 1 lần chạy:
  1. Re-scrape danh sách bài viết từ Zendesk API.
  2. So sánh SHA-256 content hash hoặc `updated_at` với trạng thái cũ (`state.json` hoặc metadata trên Vector Store) để phân loại: `added`, `updated`, `skipped`.
  3. Chỉ upload các bài mới hoặc có thay đổi (xóa bản cũ nếu cập nhật).
  4. In log tổng kết: `added: X, updated: Y, skipped: Z` và thoát với `exit 0`.
- [ ] Viết `Dockerfile` dựa trên `python:3.11-slim` và kiểm thử local:
  ```bash
  docker build -t support-bot-sync .
  docker run --rm -e API_KEY=... support-bot-sync
  ```
- [ ] Deploy lên Render / Railway / Fly.io với lịch **1 lần/ngày**, chạy thử 1 lượt thủ công để lấy **link job logs**.

### Block 5 (4:15 – 5:00 | 45 phút): Tests, README & Kiểm tra bàn giao (`10đ` + `+5đ`)
- [ ] Viết unit tests (`tests/test_pipeline.py`) bằng `pytest`:
  - Test hàm chuyển đổi HTML $\to$ Markdown (giữ heading, code block, link).
  - Test hàm phát hiện delta (`added`, `updated`, `skipped`).
- [ ] Chạy `pytest` và đảm bảo pass 100%.
- [ ] Cập nhật `README.md` ($\le 1$ trang) với đầy đủ:
  - Setup & cách chạy local / Docker.
  - Giải thích chiến lược chunking.
  - Link tới daily job logs.
  - Ảnh screenshot câu trả lời *"How do I add a YouTube video?"*.
- [ ] Rà soát bảo mật lần cuối: không hard-code API key, có `.env.sample`, commit rõ ràng và push lên GitHub.

---

## 4. Checklist bàn giao cuối cùng
- [ ] Repo GitHub không chứa từ `optisigns` trong tên repo.
- [ ] Không hard-code secrets; có `.env.sample` và `.gitignore`.
- [ ] $\ge 30$ file `<slug>.md` sạch kèm `Article URL:`.
- [ ] Upload Vector Store 100% qua Python API.
- [ ] `docker run -e API_KEY=... <image>` chạy `main.py` 1 lần và thoát mã `0`.
- [ ] Daily job đã lên lịch, có log `added / updated / skipped` và link xem logs.
- [ ] `README.md` ($\le 1$ trang) có đủ hướng dẫn, chunking strategy, link logs và screenshot.
