"""
weather_fetcher.py
Lấy thời tiết từ OpenWeatherMap API (free tier).
"""
import os
import requests


WEATHER_API_KEY = os.environ.get('WEATHER_API_KEY', '')
CITY = os.environ.get('CITY', 'Ho Chi Minh City,VN')

WEATHER_VI = {
    'Clear': 'Trời nắng',
    'Clouds': 'Nhiều mây',
    'Rain': 'Có mưa',
    'Drizzle': 'Mưa phùn',
    'Thunderstorm': 'Giông bão',
    'Snow': 'Có tuyết',
    'Mist': 'Sương mù',
    'Fog': 'Sương mù',
    'Haze': 'Sương khói',
}


def get_weather():
    """Trả về dict thời tiết hiện tại."""
    if not WEATHER_API_KEY:
        return _mock_weather()

    try:
        url = f"https://api.openweathermap.org/data/2.5/weather?q={CITY}&appid={WEATHER_API_KEY}&units=metric&lang=vi"
        resp = requests.get(url, timeout=5)
        data = resp.json()

        condition_en = data['weather'][0]['main']
        condition_vi = WEATHER_VI.get(condition_en, condition_en)
        temp = round(data['main']['temp'])
        feels_like = round(data['main']['feels_like'])
        humidity = data['main']['humidity']
        city_name = data['name']

        return {
            'condition': condition_vi,
            'temp': temp,
            'feels_like': feels_like,
            'humidity': humidity,
            'city': city_name,
        }
    except Exception as e:
        print(f"[weather] Lỗi: {e}")
        return _mock_weather()


def _mock_weather():
    return {
        'condition': 'Trời nắng',
        'temp': 32,
        'feels_like': 36,
        'humidity': 70,
        'city': 'TP. Hồ Chí Minh',
    }
