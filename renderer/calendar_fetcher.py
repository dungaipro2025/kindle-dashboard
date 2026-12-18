"""
calendar_fetcher.py
Lấy sự kiện Lịch & Việc cần làm từ:
  1. Google Calendar + Google Tasks API (nếu có GOOGLE_CREDENTIALS_JSON)
  2. File data/todo.json & data/events.json (nếu có)
  3. Dữ liệu mẫu nếu chưa cấu hình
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
DATA_DIR = os.path.join(os.path.dirname(__file__), '..', 'data')


def get_credentials():
    creds_json = os.environ.get('GOOGLE_CREDENTIALS_JSON', '').strip()
    if not creds_json:
        return None
    creds_data = json.loads(creds_json)
    return service_account.Credentials.from_service_account_info(creds_data, scopes=SCOPES)


def has_real_calendar_data():
    """Trả về True khi đã cấu hình Google Credentials hoặc file data/events.json."""
    return bool(os.environ.get('GOOGLE_CREDENTIALS_JSON', '').strip()) or os.path.exists(
        os.path.join(DATA_DIR, 'events.json')
    )


def has_real_tasks_data():
    """Trả về True khi đã cấu hình Google Credentials hoặc file data/todo.json."""
    return bool(os.environ.get('GOOGLE_CREDENTIALS_JSON', '').strip()) or os.path.exists(
        os.path.join(DATA_DIR, 'todo.json')
    )


def get_today_events(calendar_id='primary'):
    creds = get_credentials()
    if not creds:
        ev_file = os.path.join(DATA_DIR, 'events.json')
        if os.path.exists(ev_file):
            with open(ev_file, 'r', encoding='utf-8') as f:
                return json.load(f)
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
        is_past = False
        try:
            dt = datetime.datetime.fromisoformat(start.replace('Z', '+00:00'))
            dt = dt.astimezone(TIMEZONE)
            time_str = dt.strftime('%H:%M')
            is_past = dt < now
        except Exception:
            time_str = 'Cả ngày'

        events.append({
            'time': time_str,
            'title': item.get('summary', '(Không có tiêu đề)'),
            'is_past': is_past,
        })
    return events


def get_tasks():
    creds = get_credentials()
    if not creds:
        todo_file = os.path.join(DATA_DIR, 'todo.json')
        if os.path.exists(todo_file):
            with open(todo_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        return _mock_tasks()

    service = build('tasks', 'v1', credentials=creds)
    tasklists = service.tasklists().list(maxResults=1).execute()
    if not tasklists.get('items'):
        return []

    now = datetime.datetime.now(TIMEZONE).date()
    tasklist_id = tasklists['items'][0]['id']
    tasks_result = service.tasks().list(
        tasklist=tasklist_id,
        showCompleted=False,
        maxResults=10,
    ).execute()

    tasks = []
    for item in tasks_result.get('items', []):
        due = item.get('due', '')
        overdue = False
        if due:
            try:
                due_date = datetime.date.fromisoformat(due[:10])
                overdue = due_date < now
            except Exception:
                pass
        tasks.append({
            'title': item.get('title', ''),
            'overdue': overdue,
        })
    return tasks


def _mock_events():
    return [
        {'time': '09:00', 'title': 'Họp team sáng', 'is_past': True},
        {'time': '14:30', 'title': 'Review code dự án', 'is_past': False},
    ]


def _mock_tasks():
    return [
        {'title': 'Hoàn thành báo cáo tuần', 'overdue': True},
        {'title': 'Cấu hình nối dữ liệu Antigravity', 'overdue': False},
        {'title': 'Đọc 20 trang sách buổi tối', 'overdue': False},
    ]
