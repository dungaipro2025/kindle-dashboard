"""
calendar_fetcher.py
Lấy sự kiện Google Calendar trong ngày hôm nay và ngày mai.
"""
import os
import json
import datetime
import pytz
from google.oauth2 import service_account
from googleapiclient.discovery import build

SCOPES = [
    'https://www.googleapis.com/auth/calendar.readonly',
    'https://www.googleapis.com/auth/tasks.readonly',
]

TIMEZONE = pytz.timezone('Asia/Ho_Chi_Minh')


def get_credentials():
    creds_json = os.environ.get('GOOGLE_CREDENTIALS_JSON', '')
    if not creds_json:
        return None
    creds_data = json.loads(creds_json)
    return service_account.Credentials.from_service_account_info(
        creds_data, scopes=SCOPES
    )


def get_today_events(calendar_id='primary'):
    """Trả về list các sự kiện hôm nay, sắp xếp theo giờ."""
    creds = get_credentials()
    if not creds:
        return _mock_events()

    service = build('calendar', 'v3', credentials=creds)
    now = datetime.datetime.now(TIMEZONE)
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end_of_day = now.replace(hour=23, minute=59, second=59, microsecond=0)

    events_result = service.events().list(
        calendarId=calendar_id,
        timeMin=start_of_day.isoformat(),
        timeMax=end_of_day.isoformat(),
        maxResults=8,
        singleEvents=True,
        orderBy='startTime',
    ).execute()

    events = []
    for item in events_result.get('items', []):
        start = item['start'].get('dateTime', item['start'].get('date', ''))
        # Parse giờ
        try:
            dt = datetime.datetime.fromisoformat(start.replace('Z', '+00:00'))
            dt = dt.astimezone(TIMEZONE)
            time_str = dt.strftime('%H:%M')
        except Exception:
            time_str = 'Cả ngày'

        events.append({
            'time': time_str,
            'title': item.get('summary', '(Không có tiêu đề)'),
            'is_past': dt < now if time_str != 'Cả ngày' else False,
        })

    return events


def get_tasks():
    """Trả về danh sách việc cần làm chưa xong từ Google Tasks."""
    creds = get_credentials()
    if not creds:
        return _mock_tasks()

    service = build('tasks', 'v1', credentials=creds)
    tasklists = service.tasklists().list(maxResults=1).execute()
    if not tasklists.get('items'):
        return []

    tasklist_id = tasklists['items'][0]['id']
    tasks_result = service.tasks().list(
        tasklist=tasklist_id,
        showCompleted=False,
        maxResults=8,
    ).execute()

    tasks = []
    for item in tasks_result.get('items', []):
        tasks.append({
            'title': item.get('title', ''),
            'due': item.get('due', ''),
            'notes': item.get('notes', ''),
        })
    return tasks


def _mock_events():
    """Dữ liệu mẫu khi chưa cấu hình Google API."""
    return [
        {'time': '09:00', 'title': 'Họp team sáng', 'is_past': True},
        {'time': '14:00', 'title': 'Review code', 'is_past': False},
        {'time': '17:00', 'title': 'Gym', 'is_past': False},
    ]


def _mock_tasks():
    """Dữ liệu mẫu khi chưa cấu hình Google API."""
    return [
        {'title': 'Viết báo cáo tuần', 'due': '', 'notes': ''},
        {'title': 'Setup Kindle Dashboard', 'due': '', 'notes': ''},
        {'title': 'Mua sắm cuối tuần', 'due': '', 'notes': ''},
    ]
