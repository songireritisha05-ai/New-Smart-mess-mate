from datetime import datetime, timezone, timedelta

# Asia/Kolkata is UTC+5:30
IST_OFFSET = timedelta(hours=5, minutes=30)
IST_TZ = timezone(IST_OFFSET, name="IST")

def now_ist():
    return datetime.now(IST_TZ)

def now_ist_str():
    return now_ist().strftime('%Y-%m-%d %H:%M:%S')

def today_ist_str():
    return now_ist().strftime('%Y-%m-%d')

def parse_datetime(dt_val):
    if not dt_val:
        return None
    if isinstance(dt_val, datetime):
        if dt_val.tzinfo is None:
            return dt_val.replace(tzinfo=IST_TZ)
        return dt_val.astimezone(IST_TZ)
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M:%S.%f', '%Y-%m-%d', '%Y-%m-%dT%H:%M:%S'):
        try:
            parsed = datetime.strptime(str(dt_val).strip(), fmt)
            return parsed.replace(tzinfo=IST_TZ)
        except ValueError:
            pass
    return None

def format_ist_datetime(dt_val, fallback="Awaiting verification"):
    dt = parse_datetime(dt_val)
    if not dt:
        return fallback
    # Format e.g. "10 Oct 2026, 02:30 PM"
    return dt.strftime('%d %b %Y, %I:%M %p')

def format_ist_date(dt_val, fallback="-"):
    dt = parse_datetime(dt_val)
    if not dt:
        return fallback
    return dt.strftime('%d %b %Y')

def format_ist_time(dt_val, fallback="-"):
    dt = parse_datetime(dt_val)
    if not dt:
        return fallback
    return dt.strftime('%I:%M %p')

def format_duration(start_val, end_val):
    st = parse_datetime(start_val)
    en = parse_datetime(end_val)
    if not st or not en:
        return "Inside (Not checked out)"
    diff = int((en - st).total_seconds())
    if diff < 0:
        diff = 0
    mins = diff // 60
    if mins < 1:
        return "< 1 min"
    if mins < 60:
        return f"{mins} mins"
    hours = mins // 60
    rem_mins = mins % 60
    return f"{hours} hr {rem_mins} mins" if rem_mins else f"{hours} hrs"
