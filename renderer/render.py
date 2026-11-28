"""
render.py — Dashboard E-ink 1072x1448 cho Kindle PPW3
Kết hợp:
  - Header địa điểm (+ chừa góc trên phải cho Kindle in Pin & Wi-Fi trực tiếp)
  - Giờ / Thứ Ngày Dương / Âm Lịch + Thời tiết & AQI (Open-Meteo TP.HCM)
  - AI Quota (Antigravity) phong cách số % lớn + thanh tiến trình pill (giống Ảnh 1)
  - Việc cần làm (checkbox bo tròn + badge Quá hạn)
  - Lịch hôm nay
  - Câu tục ngữ / danh ngôn Việt Nam ở cuối trang
"""
import os
import datetime
import pytz
from PIL import Image, ImageDraw, ImageFont

from calendar_fetcher import get_today_events, get_tasks
from quota_fetcher import get_agy_quota
from weather_fetcher import get_weather
from lunar_vi import get_lunar_today

WIDTH = 1072
HEIGHT = 1448
TIMEZONE = pytz.timezone('Asia/Ho_Chi_Minh')

# Grayscale E-ink
BG = 255
FG = 0
GRAY_DARK = 45
GRAY_MID = 115
GRAY_LIGHT = 220
BORDER = 150

FONT_DIR = os.path.join(os.path.dirname(__file__), '..', 'assets', 'fonts')
FONT_REGULAR = os.path.join(FONT_DIR, 'NotoSans-Regular.ttf')
FONT_BOLD = os.path.join(FONT_DIR, 'NotoSans-Bold.ttf')

DAYS_VI = ['THỨ HAI', 'THỨ BA', 'THỨ TƯ', 'THỨ NĂM', 'THỨ SÁU', 'THỨ BẢY', 'CHỦ NHẬT']

PROVERBS_VI = [
    '“Học thầy không tày học bạn.” — Tục ngữ Việt Nam',
    '“Đi một ngày đàng, học một sàng khôn.” — Tục ngữ Việt Nam',
    '“Có công mài sắt, có ngày nên kim.” — Tục ngữ Việt Nam',
    '“Một cây làm chẳng nên non, ba cây chụm lại nên hòn núi cao.” — Ca dao',
    '“Chớ thấy sóng cả mà ngã tay chèo.” — Tục ngữ Việt Nam',
    '“Biết người biết ta, trăm trận trăm thắng.” — Tục ngữ',
    '“Việc hôm nay chớ để ngày mai.” — Danh ngôn',
]


def load_fonts():
    try:
        return {
            'top':        ImageFont.truetype(FONT_BOLD, 28),
            'clock':      ImageFont.truetype(FONT_BOLD, 88),
            'date_sub':   ImageFont.truetype(FONT_BOLD, 30),
            'lunar':      ImageFont.truetype(FONT_REGULAR, 27),
            'temp':       ImageFont.truetype(FONT_BOLD, 74),
            'weather':    ImageFont.truetype(FONT_REGULAR, 27),
            'aqi':        ImageFont.truetype(FONT_BOLD, 26),
            'quota_hdr':  ImageFont.truetype(FONT_BOLD, 30),
            'quota_big':  ImageFont.truetype(FONT_BOLD, 126),
            'quota_lbl':  ImageFont.truetype(FONT_BOLD, 32),
            'quota_sub':  ImageFont.truetype(FONT_REGULAR, 26),
            'quota_sm_n': ImageFont.truetype(FONT_BOLD, 29),
            'quota_sm_p': ImageFont.truetype(FONT_BOLD, 34),
            'section':    ImageFont.truetype(FONT_BOLD, 30),
            'section_r':  ImageFont.truetype(FONT_REGULAR, 26),
            'item':       ImageFont.truetype(FONT_REGULAR, 33),
            'item_time':  ImageFont.truetype(FONT_BOLD, 32),
            'badge':      ImageFont.truetype(FONT_BOLD, 22),
            'quote':      ImageFont.truetype(FONT_REGULAR, 27),
            'footer':     ImageFont.truetype(FONT_REGULAR, 23),
        }
    except Exception as e:
        print(f"[font] Lỗi tải font: {e}")
        d = ImageFont.load_default()
        return {k: d for k in [
            'top', 'clock', 'date_sub', 'lunar', 'temp', 'weather', 'aqi',
            'quota_hdr', 'quota_big', 'quota_lbl', 'quota_sub', 'quota_sm_n',
            'quota_sm_p', 'section', 'section_r', 'item', 'item_time', 'badge',
            'quote', 'footer'
        ]}


def truncate_text(text, font, max_width, draw):
    if draw.textlength(text, font=font) <= max_width:
        return text
    while len(text) > 1 and draw.textlength(text + '…', font=font) > max_width:
        text = text[:-1]
    return text + '…'


def draw_pill_bar(draw, x, y, w, h, percent, show_ticks=False):
    """Vẽ thanh tiến trình bo tròn kiểu Ảnh 1."""
    r = h // 2
    draw.rounded_rectangle([(x, y), (x + w, y + h)], radius=r, fill=BG, outline=FG, width=3)
    pct = max(0, min(100, percent))
    fill_w = int(w * pct / 100)
    if fill_w > h:
        draw.rounded_rectangle([(x + 2, y + 2), (x + fill_w - 2, y + h - 2)], radius=max(2, r - 2), fill=GRAY_DARK)
    elif fill_w > 6:
        draw.rounded_rectangle([(x + 2, y + 2), (x + fill_w, y + h - 2)], radius=4, fill=GRAY_DARK)

    if show_ticks:
        for frac in (0.25, 0.50, 0.75):
            tx = int(x + w * frac)
            draw.line([(tx, y + 4), (tx, y + h - 4)], fill=GRAY_MID, width=2)


def draw_badge(draw, x, y, text, font, fill=GRAY_DARK, text_fill=BG, pad_x=14, pad_y=6):
    tw = draw.textlength(text, font=font)
    bbox = font.getbbox(text)
    th = bbox[3] - bbox[1]
    bw = int(tw + pad_x * 2)
    bh = int(th + pad_y * 2)
    draw.rounded_rectangle([(x, y), (x + bw, y + bh)], radius=bh // 2, fill=fill)
    draw.text((x + pad_x, y + pad_y - bbox[1]), text, font=font, fill=text_fill)
    return bw, bh


def render_dashboard():
    now = datetime.datetime.now(TIMEZONE)
    lunar = get_lunar_today(now)
    weather = get_weather()
    quota = get_agy_quota()
    tasks = get_tasks()
    events = get_today_events()

    img = Image.new('L', (WIDTH, HEIGHT), color=BG)
    draw = ImageDraw.Draw(img)
    fonts = load_fonts()

    M = 46  # Lề trái/phải rộng thoáng

    # ── 1. TOP BAR (góc phải để trống cho Kindle FBInk in WiFi & Pin) ────────
    city_label = weather['city'].upper()
    draw.text((M, 24), city_label, font=fonts['top'], fill=GRAY_DARK)
    draw.line([(M, 66), (WIDTH - M, 66)], fill=BORDER, width=2)

    # ── 2. KHỐI NGÀY GIỜ + ÂM LỊCH (TRÁI) & THỜI TIẾT + AQI (PHẢI) ─────────
    y_top = 82
    col_mid = 540

    # Trái: Giờ + Thứ Ngày + Âm lịch
    draw.text((M, y_top - 8), now.strftime('%H:%M'), font=fonts['clock'], fill=FG)
    date_line = f"{DAYS_VI[now.weekday()]}, {now.strftime('%d/%m/%Y')}"
    draw.text((M, y_top + 92), date_line, font=fonts['date_sub'], fill=FG)
    leap_txt = " (Nhuận)" if lunar['leap'] else ""
    lunar_line = f"Âm lịch: {lunar['day']:02d}/{lunar['month']:02d}{leap_txt} · {lunar['can_chi_year']}"
    draw.text((M, y_top + 132), lunar_line, font=fonts['lunar'], fill=GRAY_DARK)

    # Vạch dọc ngăn cách
    draw.line([(col_mid - 20, y_top + 6), (col_mid - 20, y_top + 170)], fill=BORDER, width=2)

    # Phải: Nhiệt độ lớn + Tình trạng + Độ ẩm + AQI
    temp_str = f"{weather['temp']}°C"
    draw.text((col_mid, y_top - 4), temp_str, font=fonts['temp'], fill=FG)
    w_desc = f"{weather['condition']} · Ẩm {weather['humidity']}%"
    draw.text((col_mid, y_top + 84), w_desc, font=fonts['weather'], fill=FG)
    range_str = f"Thấp {weather['temp_min']}° · Cao {weather['temp_max']}°"
    draw.text((col_mid, y_top + 120), range_str, font=fonts['weather'], fill=GRAY_DARK)

    if weather['aqi'] is not None:
        aqi_txt = f"AQI {weather['aqi']} · {weather['aqi_label']}"
        draw_badge(draw, col_mid, y_top + 156, aqi_txt, fonts['aqi'], fill=GRAY_LIGHT, text_fill=FG, pad_x=14, pad_y=5)

    y = y_top + 206
    draw.line([(M, y), (WIDTH - M, y)], fill=FG, width=3)
    y += 20

    # ── 3. KHỐI AI QUOTA (ANTIGRAVITY — PHONG CÁCH ẢNH 1) ───────────────────
    q_title = quota.get('title', 'Antigravity Quota').upper()
    draw.text((M, y), q_title, font=fonts['quota_hdr'], fill=FG)
    q_time = quota.get('updated_at') or now.strftime('%H:%M')
    qt_str = f"số liệu lúc {q_time}"
    qt_w = draw.textlength(qt_str, font=fonts['section_r'])
    draw.text((WIDTH - M - qt_w, y + 4), qt_str, font=fonts['section_r'], fill=GRAY_MID)
    y += 42

    main_q = quota['main']
    pct_str = f"{main_q['percent']}%"
    draw.text((M, y - 10), pct_str, font=fonts['quota_big'], fill=FG)

    # Thông tin bên phải số % lớn
    info_x = M + 350
    draw.text((info_x, y + 8), main_q.get('label', 'TUẦN NÀY'), font=fonts['quota_lbl'], fill=FG)
    draw.text((info_x, y + 46), main_q.get('status', ''), font=fonts['quota_lbl'], fill=GRAY_DARK)
    if main_q.get('reset_str'):
        draw.text((info_x, y + 86), main_q['reset_str'], font=fonts['quota_sub'], fill=GRAY_MID)
    if main_q.get('remain_str'):
        draw.text((info_x, y + 118), main_q['remain_str'], font=fonts['quota_sub'], fill=GRAY_MID)

    y += 156
    draw_pill_bar(draw, M, y, WIDTH - 2 * M, 34, main_q['percent'], show_ticks=True)
    y += 42

    # Thanh phụ (2 cột)
    sub_pools = quota.get('sub_pools', [])[:2]
    if sub_pools:
        col_w = (WIDTH - 2 * M - 40) // 2
        for idx, sp in enumerate(sub_pools):
            sx = M + idx * (col_w + 40)
            draw.text((sx, y), sp['name'], font=fonts['quota_sm_n'], fill=FG)
            sp_pct = f"{sp['percent']}%"
            sp_w = draw.textlength(sp_pct, font=fonts['quota_sm_p'])
            draw.text((sx + col_w - sp_w, y - 4), sp_pct, font=fonts['quota_sm_p'], fill=FG)
            draw_pill_bar(draw, sx, y + 40, col_w, 20, sp['percent'], show_ticks=False)
            if sp.get('sub_info'):
                sub_txt = truncate_text(sp['sub_info'], fonts['footer'], col_w, draw)
                draw.text((sx, y + 66), sub_txt, font=fonts['footer'], fill=GRAY_MID)
        y += 104

    draw.line([(M, y), (WIDTH - M, y)], fill=FG, width=3)
    y += 20

    # ── 4. KHỐI VIỆC CẦN LÀM ────────────────────────────────────────────────
    overdue_cnt = sum(1 for t in tasks if t.get('overdue'))
    summary = f"{len(tasks)} việc" + (f" · {overdue_cnt} quá hạn" if overdue_cnt else "")
    draw.text((M, y), 'VIỆC CẦN LÀM', font=fonts['section'], fill=FG)
    sw = draw.textlength(summary, font=fonts['section_r'])
    draw.text((WIDTH - M - sw, y + 4), summary, font=fonts['section_r'], fill=GRAY_MID)
    y += 42
    draw.line([(M, y), (WIDTH - M, y)], fill=FG, width=2)
    y += 16

    max_tasks = 4
    if not tasks:
        draw.text((M, y), 'Tất cả việc đã hoàn thành!', font=fonts['item'], fill=GRAY_MID)
        y += 50
    else:
        for t in tasks[:max_tasks]:
            # Checkbox bo tròn
            draw.rounded_rectangle([(M, y + 6), (M + 28, y + 34)], radius=6, outline=FG, width=3)
            max_tw = WIDTH - 2 * M - 50 - (135 if t.get('overdue') else 0)
            title = truncate_text(t['title'], fonts['item'], max_tw, draw)
            draw.text((M + 44, y), title, font=fonts['item'], fill=FG)
            if t.get('overdue'):
                bw, _ = draw_badge(draw, WIDTH - M - 120, y + 4, 'Quá hạn', fonts['badge'], fill=GRAY_DARK, text_fill=BG, pad_x=14, pad_y=6)
            y += 52
            draw.line([(M, y - 6), (WIDTH - M, y - 6)], fill=GRAY_LIGHT, width=2)
        if len(tasks) > max_tasks:
            draw.text((M, y), f"+ {len(tasks) - max_tasks} việc nữa", font=fonts['section_r'], fill=GRAY_MID)
            y += 34

    y += 10
    draw.line([(M, y), (WIDTH - M, y)], fill=FG, width=3)
    y += 20

    # ── 5. KHỐI LỊCH HÔM NAY ────────────────────────────────────────────────
    draw.text((M, y), 'LỊCH HÔM NAY', font=fonts['section'], fill=FG)
    y += 42
    draw.line([(M, y), (WIDTH - M, y)], fill=FG, width=2)
    y += 16

    if not events:
        draw.text((M, y), 'Không có sự kiện nào hôm nay.', font=fonts['item'], fill=GRAY_MID)
        y += 48
    else:
        for ev in events[:4]:
            color = GRAY_MID if ev.get('is_past') else FG
            draw.ellipse([(M, y + 14), (M + 12, y + 26)], fill=color)
            draw.text((M + 26, y), ev['time'], font=fonts['item_time'], fill=color)
            title = truncate_text(ev['title'], fonts['item'], WIDTH - 2 * M - 140, draw)
            draw.text((M + 130, y), title, font=fonts['item'], fill=color)
            y += 48

    # ── 6. FOOTER: TỤC NGỮ VIỆT NAM + TIMESTAMP ─────────────────────────────
    quote = PROVERBS_VI[now.timetuple().tm_yday % len(PROVERBS_VI)]
    draw.line([(M, HEIGHT - 108), (WIDTH - M, HEIGHT - 108)], fill=BORDER, width=2)
    qw = draw.textlength(quote, font=fonts['quote'])
    draw.text(((WIDTH - qw) / 2, HEIGHT - 92), quote, font=fonts['quote'], fill=GRAY_DARK)

    footer = f"Cập nhật {now.strftime('%H:%M · %d/%m/%Y')}"
    fw = draw.textlength(footer, font=fonts['footer'])
    draw.text(((WIDTH - fw) / 2, HEIGHT - 44), footer, font=fonts['footer'], fill=GRAY_MID)

    # ── XUẤT ẢNH GRAYSCALE 4-BIT ────────────────────────────────────────────
    img_4bit = img.quantize(colors=16)
    img_final = img_4bit.convert('L')

    out_path = os.path.join(os.path.dirname(__file__), '..', 'output', 'dashboard.png')
    img_final.save(out_path, 'PNG', optimize=True)
    print(f"[render] ✅ Đã lưu: {out_path}")

    ts_path = os.path.join(os.path.dirname(__file__), '..', 'output', 'last_updated.txt')
    with open(ts_path, 'w') as f:
        f.write(now.isoformat())


if __name__ == '__main__':
    render_dashboard()
