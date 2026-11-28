# Kindle Dashboard

Biến Kindle Paperwhite 3 (PPW3) thành màn hình Lịch + Việc cần làm + AI Quota tự động cập nhật.

## 🗺️ Kiến trúc

```
GitHub Actions (cron mỗi 1h)
  └─ Python render.py
       ├─ Google Calendar API → sự kiện hôm nay
       ├─ Google Tasks API    → danh sách việc cần làm
       ├─ AGY Quota endpoint  → AI quota còn lại
       └─ OpenWeatherMap      → thời tiết
  └─ Output: output/dashboard.png (1072×1448, grayscale)
  └─ Push lên GitHub Pages → URL cố định

Kindle PPW3 (cron mỗi 1h)
  └─ update.sh
       ├─ Bật WiFi
       ├─ wget dashboard.png từ GitHub Pages
       ├─ FBInk hiển thị lên E-ink
       └─ Tắt WiFi
```

---

## ⚡ Hướng Dẫn Cài Đặt Nhanh

### Bước 1 — Jailbreak Kindle PPW3

> Xem hướng dẫn tại: https://kindlemodding.org

1. Vào **Settings → Device Options → Device Info** → ghi lại **Firmware Version**
2. Làm theo hướng dẫn **WinterBreak** hoặc **LanguageBreak** trên `kindlemodding.org`
3. Cài tiếp: `MRPI` → `KUAL` → `FBInk` → `SSH` (tùy chọn)

### Bước 2 — Fork / Clone repo này

```bash
git clone https://github.com/dungaipro2025/kindle-dashboard.git
cd kindle-dashboard
```

### Bước 3 — Cấu hình GitHub Pages

1. Vào **Settings → Pages** → Source: `Deploy from a branch` → Branch: `main` → Folder: `/ (root)`
2. URL ảnh sẽ là: `https://dungaipro2025.github.io/kindle-dashboard/output/dashboard.png`

### Bước 4 — Cấu hình GitHub Secrets

Vào **Settings → Secrets and variables → Actions → New repository secret**:

| Secret name | Giá trị |
|---|---|
| `GOOGLE_CREDENTIALS_JSON` | JSON Service Account Google (xem hướng dẫn bên dưới) |
| `AGY_QUOTA_ENDPOINT` | URL endpoint quota AGY (mặc định: `http://localhost:49152/quota`) |
| `WEATHER_API_KEY` | API key từ [openweathermap.org](https://openweathermap.org) (free) |
| `CITY` | Tên thành phố, ví dụ: `Ho Chi Minh City,VN` |

### Bước 5 — Cấu hình Google API

1. Vào [Google Cloud Console](https://console.cloud.google.com)
2. Tạo project mới → Enable **Google Calendar API** + **Google Tasks API**
3. Tạo **Service Account** → tải file JSON credentials
4. Chia sẻ Google Calendar của bạn với email Service Account (view only)
5. Paste nội dung file JSON vào secret `GOOGLE_CREDENTIALS_JSON`

### Bước 6 — Test render

```bash
# Chạy thử local (Windows)
cd renderer
pip install -r requirements.txt
python render.py
# → Kiểm tra file output/dashboard.png
```

### Bước 7 — Cài script lên Kindle

Kết nối Kindle qua USB, copy qua SSH hoặc mass storage:

```bash
# Tạo thư mục extension
mkdir -p /mnt/us/extensions/dashboard

# Copy scripts
cp kindle-scripts/update.sh /mnt/us/extensions/dashboard/
cp kindle-scripts/setup_cron.sh /mnt/us/extensions/dashboard/

# Chạy setup crontab
sh /mnt/us/extensions/dashboard/setup_cron.sh

# Test ngay
sh /mnt/us/extensions/dashboard/update.sh
```

---

## 📁 Cấu Trúc Thư Mục

```
kindle-dashboard/
├── .github/
│   └── workflows/
│       └── render.yml          # GitHub Actions workflow (cron 1h)
├── renderer/
│   ├── render.py               # Script render ảnh chính
│   ├── calendar_fetcher.py     # Lấy dữ liệu Google Calendar + Tasks
│   ├── quota_fetcher.py        # Lấy AI quota (Antigravity)
│   ├── weather_fetcher.py      # Lấy thời tiết
│   └── requirements.txt
├── kindle-scripts/
│   ├── update.sh               # Script cập nhật trên Kindle
│   └── setup_cron.sh           # Script cài crontab
├── assets/
│   └── fonts/                  # Noto Sans (tải tự động)
├── output/
│   ├── dashboard.png           # Ảnh dashboard (1072×1448)
│   └── last_updated.txt        # Timestamp cập nhật gần nhất
└── README.md
```

---

## ⚙️ Tùy Chỉnh

### Thay đổi tần suất cập nhật

Sửa file `.github/workflows/render.yml`:
```yaml
# Mỗi 30 phút
- cron: '*/30 6-22 * * *'

# Mỗi 2 tiếng
- cron: '0 */2 * * *'
```

Và `kindle-scripts/update.sh` → thay đổi crontab tương ứng.

### Thêm nguồn Todo khác

Sửa `renderer/calendar_fetcher.py` → hàm `get_tasks()` → thêm logic gọi API Todoist/Notion v.v.

### Thay đổi layout / font size

Sửa `renderer/render.py` → phần `load_fonts()` và các hàm `draw_*`.

---

## 🔧 Troubleshooting

| Vấn đề | Giải pháp |
|---|---|
| Ảnh không tải được | Kiểm tra WiFi Kindle, kiểm tra URL GitHub Pages có public không |
| Màn hình bị ghost | Giảm giá trị `FULL_REFRESH_EVERY` trong `update.sh` |
| Font hiển thị sai | Kiểm tra font Noto Sans đã tải về `assets/fonts/` chưa |
| GitHub Actions thất bại | Kiểm tra Secrets đã đúng chưa, xem log trong tab Actions |
| FBInk không tìm thấy | Thử path `/mnt/us/fbink` hoặc cài lại FBInk qua MRPI |

---

## 📄 License

MIT — Tự do sử dụng, chỉnh sửa và chia sẻ.
