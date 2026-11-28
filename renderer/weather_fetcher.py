"""
weather_fetcher.py
Lấy thời tiết + chất lượng không khí (AQI) miễn phí từ Open-Meteo (không cần API key).
Mặc định: TP. Hồ Chí Minh (10.8231, 106.6297).
"""
import os
import requests

LAT = os.environ.get('DASH_LAT', '10.8231')
LON = os.environ.get('DASH_LON', '106.6297')
CITY = os.environ.get('CITY', 'TP. Hồ Chí Minh')

# Bảng mã thời tiết WMO -> Tiếng Việt
WMO_VI = {
    0: 'Trời quang',
    1: 'Ít mây',
    2: 'Mây rải rác',
    3: 'Nhiều mây',
    45: 'Sương mù',
    48: 'Sương muối',
    51: 'Mưa phùn nhẹ',
    53: 'Mưa phùn',
    55: 'Mưa phùn dày',
    61: 'Mưa nhẹ',
    63: 'Mưa vừa',
    65: 'Mưa to',
    80: 'Mưa rào nhẹ',
    81: 'Mưa rào',
    82: 'Mưa rào lớn',
    95: 'Có dông',
    96: 'Dông mưa đá',
    99: 'Dông mạnh',
}


def _aqi_label(aqi):
    if aqi <= 50:
        return 'Tốt'
    if aqi <= 100:
        return 'Trung bình'
    if aqi <= 150:
        return 'Kém'
    if aqi <= 200:
        return 'Xấu'
    return 'Rất xấu'


def get_weather():
    """Trả về dict thời tiết + AQI hiện tại từ Open-Meteo."""
    result = {
        'city': CITY,
        'temp': '--',
        'feels_like': '--',
        'humidity': '--',
        'condition': 'Không rõ',
        'temp_min': '--',
        'temp_max': '--',
        'aqi': None,
        'aqi_label': '',
    }

    try:
        w_url = (
            f"https://api.open-meteo.com/v1/forecast"
            f"?latitude={LAT}&longitude={LON}"
            f"&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code"
            f"&daily=temperature_2m_max,temperature_2m_min"
            f"&timezone=Asia%2FHo_Chi_Minh&forecast_days=1"
        )
        r = requests.get(w_url, timeout=8)
        r.raise_for_status()
        data = r.json()
        cur = data.get('current', {})
        daily = data.get('daily', {})
        code = cur.get('weather_code', 0)

        result['temp'] = round(cur['temperature_2m'], 1) if 'temperature_2m' in cur else '--'
        result['feels_like'] = round(cur['apparent_temperature']) if 'apparent_temperature' in cur else '--'
        result['humidity'] = round(cur['relative_humidity_2m']) if 'relative_humidity_2m' in cur else '--'
        result['condition'] = WMO_VI.get(code, f'Mã {code}')
        if daily.get('temperature_2m_max'):
            result['temp_max'] = round(daily['temperature_2m_max'][0])
        if daily.get('temperature_2m_min'):
            result['temp_min'] = round(daily['temperature_2m_min'][0])
    except Exception as e:
        print(f"[weather] Lỗi Open-Meteo: {e}")

    try:
        a_url = (
            f"https://air-quality-api.open-meteo.com/v1/air-quality"
            f"?latitude={LAT}&longitude={LON}"
            f"&current=us_aqi&timezone=Asia%2FHo_Chi_Minh"
        )
        r = requests.get(a_url, timeout=8)
        r.raise_for_status()
        aqi = r.json().get('current', {}).get('us_aqi')
        if aqi is not None:
            aqi_int = round(aqi)
            result['aqi'] = aqi_int
            result['aqi_label'] = _aqi_label(aqi_int)
    except Exception as e:
        print(f"[weather] Lỗi Open-Meteo AQI: {e}")

    return result
