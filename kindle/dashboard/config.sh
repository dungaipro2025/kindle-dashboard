# Cấu hình dashboard trên Kindle

# Link ảnh do GitHub Pages tạo ra:
IMAGE_URL="https://dungaipro2025.github.io/kindle-dashboard/output/dashboard.png"

# Bao nhiêu phút làm mới một lần ban ngày (tối thiểu 5)
INTERVAL_MIN=30

# Ban đêm làm mới thưa hơn để tiết kiệm pin (giờ theo đồng hồ Kindle, 0–23).
# Đặt NIGHT_START=NIGHT_END để tắt chế độ này.
NIGHT_START=23
NIGHT_END=6
# Ban đêm bao nhiêu phút làm mới một lần (0 = ngủ thẳng tới NIGHT_END)
NIGHT_INTERVAL_MIN=0

# Tắt Wi-Fi khi ngủ (1 = có, tiết kiệm pin; 0 = luôn bật)
WIFI_OFF_WHILE_SLEEP=1

# Xóa sạch bóng mờ (full flash) mỗi lần cập nhật (1 = có, 0 = vẽ thường)
FULL_REFRESH=1

# Cảnh báo pin yếu ở góc trên màn hình khi pin dưới mức này (%)
LOW_BATTERY=15
