import json
from datetime import datetime, timezone
from football_engine.config import DATA_DIR

def read(name, default):
    path = DATA_DIR / name
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return default

def write(name, value):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / name
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)

def now():
    return datetime.now(timezone.utc).isoformat()

def append_snapshot(name, item, max_items=5000):
    """Append an immutable snapshot, retaining a bounded history."""
    rows = read(name, [])
    if not isinstance(rows, list):
        rows = []
    rows.append(item)
    write(name, rows[-max_items:])
