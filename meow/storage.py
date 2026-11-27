import csv
import threading
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).resolve().parent
USERS_FILE = BASE_DIR / "users.csv"
DATA_FILE = BASE_DIR / "data.csv"
_lock = threading.Lock()


def _ensure_files():
    if not USERS_FILE.exists():
        with open(USERS_FILE, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(["username", "password_hash", "avatar_path", "role", "email", "bio"])
    if not DATA_FILE.exists():
        with open(DATA_FILE, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(["type", "id", "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8"])


def read_users() -> list[dict]:
    _ensure_files()
    with _lock:
        with open(USERS_FILE, "r", encoding="utf-8") as f:
            rows = csv.DictReader(f)
            out = []
            for r in rows:
                d = {k: (v or "") for k, v in r.items() if k}
                d.setdefault("email", "")
                d.setdefault("bio", "")
                out.append(d)
            return out


def write_users(users: list[dict]):
    with _lock:
        with open(USERS_FILE, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["username", "password_hash", "avatar_path", "role", "email", "bio"], restval="")
            w.writeheader()
            for u in users:
                u.setdefault("email", "")
                u.setdefault("bio", "")
                w.writerow(u)


def find_user(username: str) -> dict | None:
    """Поиск строго по username."""
    for u in read_users():
        if u["username"] == username:
            return u
    return None


def find_user_by_login(login: str) -> dict | None:
    """Поиск по username ИЛИ email — для входа по почте или логину."""
    for u in read_users():
        if u["username"] == login or u.get("email", "") == login:
            return u
    return None


def add_user(username: str, password_hash: str, role: str = "reader", email: str = "", bio: str = ""):
    users = read_users()
    users.append({
        "username": username, "password_hash": password_hash,
        "avatar_path": "/static/icons/default-avatar.png",
        "role": role, "email": email, "bio": bio
    })
    write_users(users)


def update_user(username: str, **fields):
    users = read_users()
    for u in users:
        if u["username"] == username:
            for k, v in fields.items():
                if v is not None:
                    u[k] = v
            break
    write_users(users)


def read_data() -> list[dict]:
    _ensure_files()
    with _lock:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            rows = csv.DictReader(f)
            out = []
            for r in rows:
                d = {k: (v or "") for k, v in r.items() if k}
                for field in ("type", "id", "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8"):
                    d.setdefault(field, "")
                out.append(d)
            return out


def write_data(rows: list[dict]):
    with _lock:
        with open(DATA_FILE, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["type", "id", "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8"], restval="")
            w.writeheader()
            w.writerows(rows)


def next_id(type_name: str) -> str:
    rows = read_data()
    ids = [int(r["id"]) for r in rows if r["type"] == type_name and r["id"].isdigit()]
    return str((max(ids) if ids else 0) + 1)


def add_book(author, title, year, words, summary, cover, created_by) -> str:
    book_id = next_id("book")
    rows = read_data()
    rows.append({"type": "book", "id": book_id, "f1": author, "f2": title, "f3": year,
                 "f4": words, "f5": summary, "f6": cover, "f7": created_by, "f8": ""})
    write_data(rows)
    return book_id


def get_books() -> list[dict]:
    """Возвращает ВСЕ книги — без ограничений."""
    return [{"id": r["id"], "author": r["f1"], "title": r["f2"], "year": r["f3"],
             "words": r["f4"], "summary": r["f5"],
             "cover": r["f6"] or "/static/icons/default-cover.png",
             "created_by": r["f7"]}
            for r in read_data() if r["type"] == "book"]


def get_book(book_id: str) -> dict | None:
    for b in get_books():
        if b["id"] == book_id:
            return b
    return None


def delete_book(book_id: str):
    rows = read_data()
    rows = [r for r in rows if not (r["id"] == book_id and r["type"] == "book")]
    rows = [r for r in rows if not (r["type"] in ("rating", "comment") and r["f1"] == book_id)]
    write_data(rows)


def update_book(book_id: str, **fields):
    rows = read_data()
    mapping = {"author": "f1", "title": "f2", "year": "f3", "words": "f4", "summary": "f5", "cover": "f6"}
    for r in rows:
        if r["type"] == "book" and r["id"] == book_id:
            for k, v in fields.items():
                if k in mapping and v is not None:
                    r[mapping[k]] = v
            break
    write_data(rows)


def set_rating(book_id: str, username: str, score: int):
    rows = read_data()
    for r in rows:
        if r["type"] == "rating" and r["f1"] == book_id and r["f2"] == username:
            r["f3"] = str(score)
            write_data(rows)
            return
    rows.append({"type": "rating", "id": next_id("rating"), "f1": book_id, "f2": username,
                 "f3": str(score), "f4": "", "f5": "", "f6": "", "f7": "", "f8": ""})
    write_data(rows)


def get_rating(book_id: str, username: str) -> int | None:
    for r in read_data():
        if r["type"] == "rating" and r["f1"] == book_id and r["f2"] == username:
            try:
                return int(r["f3"])
            except (TypeError, ValueError):
                return None
    return None


def get_avg_rating(book_id: str) -> tuple[float, int]:
    total, count = 0, 0
    for r in read_data():
        if r["type"] == "rating" and r["f1"] == book_id:
            try:
                total += int(r["f3"])
                count += 1
            except (TypeError, ValueError):
                continue
    return (total / count if count else 0.0, count)


def add_comment(book_id: str, username: str, text: str):
    rows = read_data()
    rows.append({"type": "comment", "id": next_id("comment"), "f1": book_id, "f2": username,
                 "f3": text, "f4": datetime.now().isoformat(timespec="seconds"),
                 "f5": "", "f6": "", "f7": "", "f8": ""})
    write_data(rows)


def get_comments(book_id: str) -> list[dict]:
    """Возвращает комментарии с ролью автора (для бейджа админа)."""
    result = []
    for r in read_data():
        if r["type"] == "comment" and r["f1"] == book_id:
            user = find_user(r["f2"])
            result.append({
                "username": r["f2"],
                "text": r["f3"],
                "timestamp": r["f4"],
                "role": user["role"] if user else "reader"
            })
    return result