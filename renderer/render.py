"""
render.py — Script chính render dashboard Kindle PPW3
Độ phân giải: 1072 x 1448 px (Paperwhite 3)
Màu: Grayscale (8-bit render, convert 4-bit trước khi xuất)
Ngôn ngữ: Tiếng Việt
"""
import os
import datetime
import pytz
from PIL import Image, ImageDraw, ImageFont

from calendar_fetcher import get_today_events, get_tasks
from quota_fetcher import get_agy_quota
from weather_fetcher import get_weather

# ── Cấu hình màn hình ───────────────────────────────────────────────────────
WIDTH = 1072
HEIGHT = 1448
TIMEZONE = pytz.timezone('Asia/Ho_Chi_Minh')

# ── Màu (grayscale) ─────────────────────────────────────────────────────────
BG = 255        # Trắng
FG = 0          # Đen
GRAY_DARK = 60
GRAY_MID = 130
GRAY_LIGHT = 200
DIVIDER = 180

# ── Font paths ───────────────────────────────────────────────────────────────
FONT_DIR = os.path.join(os.path.dirname(__file__), '..', 'assets', 'fonts')
FONT_REGULAR = os.path.join(FONT_DIR, 'NotoSans-Regular.ttf')
FONT_BOLD = os.path.join(FONT_DIR, 'NotoSans-Bold.ttf')

# ── Font sizes ───────────────────────────────────────────────────────────────
def load_fonts():
    try:
        return {
            'date':        ImageFont.truetype(FONT_BOLD, 60),
            'weekday':     ImageFont.truetype(FONT_BOLD, 48),
            'time':        ImageFont.truetype(FONT_REGULAR, 36),
            'section':     ImageFont.truetype(FONT_BOLD, 32),
            'event':       ImageFont.truetype(FONT_REGULAR, 30),
            'event_time':  ImageFont.truetype(FONT_BOLD, 28),
            'task':        ImageFont.truetype(FONT_REGULAR, 30),
            'quota_label': ImageFont.truetype(FONT_BOLD, 28),
            'quota_val':   ImageFont.truetype(FONT_REGULAR, 26),
            'weather':     ImageFont.truetype(FONT_REGULAR, 32),
            'footer':      ImageFont.truetype(FONT_REGULAR, 22),
        }
    except Exception as e:
        print(f"[font] Lỗi tải font: {e} — dùng font mặc định")
        default = ImageFont.load_default()
        return {k: default for k in ['date','weekday','time','section','event',
                                      'event_time','task','quota_label','quota_val',
                                      'weather','footer']}

DAYS_VI = ['Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ Nhật']
MONTHS_VI = ['', 'tháng 1', 'tháng 2', 'tháng 3', 'tháng 4', 'tháng 5', 'tháng 6',
             'tháng 7', 'tháng 8', 'tháng 9', 'tháng 10', 'tháng 11', 'tháng 12']

def draw_divider(draw, y, x1=40, x2=WIDTH-40, color=DIVIDER, width=2):
    draw.line([(x1, y), (x2, y)], fill=color, width=width)

def draw_section_header(draw, fonts, text, y, icon=''):
    draw.rectangle([(30, y-4), (WIDTH-30, y+38)], fill=GRAY_LIGHT)
    draw.rectangle([(30, y-4), (40, y+38)], fill=FG)
    draw.text((54, y-2), text, font=fonts['section'], fill=FG)
    return y + 48

def draw_quota_bar(draw, x, y, width, percent, bar_height=14):
    """Vẽ thanh tiến trình quota."""
    # Nền
    draw.rectangle([(x, y), (x + width, y + bar_height)], fill=GRAY_LIGHT, outline=GRAY_MID)
    # Fill
    fill_w = int(width * percent / 100)
    fill_color = GRAY_DARK if percent > 20 else 100
    if fill_w > 2:
        draw.rectangle([(x, y), (x + fill_w, y + bar_height)], fill=fill_color)

def truncate_text(text, font, max_width, draw):
    """Cắt ngắn text nếu quá dài."""
    if draw.textlength(text, font=font) <= max_width:
        return text
    while len(text) > 1 and draw.textlength(text + '…', font=font) > max_width:
        text = text[:-1]
    return text + '…'


def render_dashboard():
    now = datetime.datetime.now(TIMEZONE)

    # Lấy dữ liệu
    print("[render] Đang lấy dữ liệu...")
    events = get_today_events()
    tasks = get_tasks()
    quota = get_agy_quota()
    weather = get_weather()
    print(f"[render] Events: {len(events)}, Tasks: {len(tasks)}, Quota pools: {len(quota)}")

    # Tạo canvas
    img = Image.new('L', (WIDTH, HEIGHT), color=BG)
    draw = ImageDraw.Draw(img)
    fonts = load_fonts()

    y = 30  # Con trỏ dọc

    # ── HEADER: Ngày tháng ──────────────────────────────────────────────────
    weekday_name = DAYS_VI[now.weekday()]
    date_str = f"{now.day} {MONTHS_VI[now.month]} {now.year}"

    draw.text((50, y), weekday_name, font=fonts['weekday'], fill=FG)
    y += 56
    draw.text((50, y), date_str, font=fonts['date'], fill=FG)
    y += 72

    # Giờ hiện tại nhỏ hơn, bên phải
    time_str = now.strftime('%H:%M')
    time_w = draw.textlength(time_str, font=fonts['time'])
    draw.text((WIDTH - 50 - time_w, 42), time_str, font=fonts['time'], fill=GRAY_DARK)

    draw_divider(draw, y, width=3)
    y += 18

    # ── THỜI TIẾT ───────────────────────────────────────────────────────────
    w_text = f"{weather['condition']}  ·  {weather['temp']}°C  ·  Độ ẩm {weather['humidity']}%  ·  {weather['city']}"
    draw.text((50, y), w_text, font=fonts['weather'], fill=GRAY_DARK)
    y += 50

    draw_divider(draw, y)
    y += 16

    # ── LỊCH HÔM NAY ────────────────────────────────────────────────────────
    y = draw_section_header(draw, fonts, 'LỊCH HÔM NAY', y)

    if not events:
        draw.text((60, y), 'Không có sự kiện nào hôm nay.', font=fonts['event'], fill=GRAY_MID)
        y += 40
    else:
        for ev in events[:6]:  # Tối đa 6 sự kiện
            is_past = ev.get('is_past', False)
            color = GRAY_MID if is_past else FG

            # Vẽ chấm tròn chỉ thị
            dot_color = GRAY_LIGHT if is_past else GRAY_DARK
            draw.ellipse([(50, y+10), (62, y+22)], fill=dot_color)

            # Giờ
            draw.text((72, y), ev['time'], font=fonts['event_time'], fill=color)
            # Tiêu đề (cắt ngắn nếu cần)
            title = truncate_text(ev['title'], fonts['event'], WIDTH - 230, draw)
            draw.text((155, y), title, font=fonts['event'], fill=color)
            y += 42

    y += 8
    draw_divider(draw, y)
    y += 16

    # ── VIỆC CẦN LÀM ─────────────────────────────────────────────────────────
    y = draw_section_header(draw, fonts, 'VIỆC CẦN LÀM', y)

    if not tasks:
        draw.text((60, y), 'Tất cả việc đã hoàn thành!', font=fonts['task'], fill=GRAY_MID)
        y += 40
    else:
        for task in tasks[:7]:  # Tối đa 7 task
            # Ô checkbox
            draw.rectangle([(50, y+4), (68, y+22)], outline=FG, width=2)

            title = truncate_text(task['title'], fonts['task'], WIDTH - 160, draw)
            draw.text((82, y), title, font=fonts['task'], fill=FG)
            y += 42

    y += 8
    draw_divider(draw, y)
    y += 16

    # ── AI QUOTA ─────────────────────────────────────────────────────────────
    if quota:
        y = draw_section_header(draw, fonts, 'AI QUOTA', y)
        bar_w = WIDTH - 320
        for name, info in list(quota.items())[:4]:  # Tối đa 4 models
            pct = info.get('percent_remaining', 0)
            reset = info.get('reset_time', '')

            draw.text((50, y), name, font=fonts['quota_label'], fill=FG)

            pct_text = f"{pct}%"
            pct_w = draw.textlength(pct_text, font=fonts['quota_val'])
            draw.text((WIDTH - 50 - pct_w, y+2), pct_text, font=fonts['quota_val'], fill=GRAY_DARK)

            y += 36
            draw_quota_bar(draw, 50, y, bar_w, pct)

            if reset:
                draw.text((50 + bar_w + 20, y - 2), f"reset {reset}", font=fonts['footer'], fill=GRAY_MID)

            y += 26

        y += 8
        draw_divider(draw, y)
        y += 16

    # ── FOOTER ───────────────────────────────────────────────────────────────
    footer_text = f"Cập nhật lúc {now.strftime('%H:%M')} · {now.strftime('%d/%m/%Y')}"
    footer_w = draw.textlength(footer_text, font=fonts['footer'])
    draw.text(((WIDTH - footer_w) / 2, HEIGHT - 40), footer_text,
              font=fonts['footer'], fill=GRAY_MID)

    # ── XUẤT FILE ────────────────────────────────────────────────────────────
    # Convert sang grayscale 4-bit (16 mức xám) cho E-ink Kindle
    img_4bit = img.quantize(colors=16)
    img_final = img_4bit.convert('L')

    out_path = os.path.join(os.path.dirname(__file__), '..', 'output', 'dashboard.png')
    img_final.save(out_path, 'PNG', optimize=True)
    print(f"[render] ✅ Đã lưu: {out_path}")

    # Lưu timestamp
    ts_path = os.path.join(os.path.dirname(__file__), '..', 'output', 'last_updated.txt')
    with open(ts_path, 'w') as f:
        f.write(now.isoformat())
    print(f"[render] ✅ Timestamp: {now.isoformat()}")


if __name__ == '__main__':
    render_dashboard()
