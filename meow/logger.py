import os
import csv
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).parent
LOG_DIR = BASE_DIR / "logs"
LOG_FILE = LOG_DIR / "actions.csv"
def log_action(user: str | None, action: str, details: str = ""):
    """Пишет лог в один CSV-файл — logs/actions.csv"""
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        write_header = not LOG_FILE.exists()
        with open(LOG_FILE, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if write_header:
                w.writerow(["timestamp", "user", "action", "details"])
            w.writerow([
                datetime.now().isoformat(timespec="seconds"),
                user or "anonymous",
                action,
                details
            ])
    except OSError as e:
        print(f"[LOG ERROR] {e}")