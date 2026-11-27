#  python -m uvicorn main:app --reload
import csv
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Form, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

import storage
from auth import (hash_password, verify_password, create_session, get_session,
                  destroy_session, require_role, SESSION_TIMEOUT)
from logger import log_action

BASE_DIR = Path(__file__).parent

DEFAULT_USERS = [
    ("Арбузер", "Arbuzik-2026", "admin", "arbuzer@cats.ru"),
    ("admin", "admin", "admin", "admin@cats.ru"),
    ("reader", "reader", "reader", "reader@cats.ru"),
]


def seed():
    storage._ensure_files()
    for username, password, role, email in DEFAULT_USERS:
        if not storage.find_user(username):
            storage.add_user(username, hash_password(password), role=role, email=email)
    if not storage.get_books():
        seed_file = BASE_DIR / "seed_books.csv"
        if seed_file.exists():
            count = 0
            with open(seed_file, encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    storage.add_book(row["author"], row["title"], row["year"], row["words"],
                                     row["summary"], row.get("cover", ""), "admin")
                    count += 1
            log_action("system", "SEED_BOOKS", f"loaded {count} books from seed_books.csv")


@asynccontextmanager
async def lifespan(app: FastAPI):
    seed()
    yield


app = FastAPI(title="Книжные Котики", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")

UPLOAD_DIR = BASE_DIR / "static" / "upload"
ICONS_DIR = BASE_DIR / "static" / "icons"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
ICONS_DIR.mkdir(parents=True, exist_ok=True)

SAFE_NAME = re.compile(r"[^A-Za-z0-9_.-]")
ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}


def _cat_icon_url(name: str) -> str | None:
    """Ищет картинку в static/icons с любым расширением (.gif — первым)."""
    for ext in (".gif", ".png", ".jpg", ".jpeg", ".webp", ".svg"):
        if (ICONS_DIR / f"{name}{ext}").exists():
            return f"/static/icons/{name}{ext}"
    return None


def _static_icon(name: str, fallback_exts=(".png", ".jpg", ".jpeg")) -> str:
    stem = Path(name).stem
    for ext in [Path(name).suffix] + list(fallback_exts):
        if ext and (ICONS_DIR / f"{stem}{ext}").exists():
            return f"/static/icons/{stem}{ext}"
    return ""


def save_upload(file: UploadFile, prefix: str) -> str:
    if not file or not file.filename:
        return ""
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        ext = ".png"
    safe_prefix = SAFE_NAME.sub("_", prefix)[:40]
    name = f"{safe_prefix}_{uuid.uuid4().hex[:8]}{ext}"
    path = UPLOAD_DIR / name
    with open(path, "wb") as f:
        f.write(file.file.read())
    return f"/static/upload/{name}"


def ctx(request: Request) -> dict:
    """Контекст шаблона: user, role, user_avatar, пути к котикам."""
    user_avatar = "/static/icons/default-avatar.png"
    username = getattr(request.state, "user", None)
    if username:
        user_data = storage.find_user(username)
        if user_data and user_data.get("avatar_path"):
            user_avatar = user_data["avatar_path"]
    return {
        "request": request,
        "user": username,
        "role": getattr(request.state, "role", "anonymous"),
        "user_avatar": user_avatar,
        "default_cover": _static_icon("default-cover.png") or "/static/icons/default-cover.png",
        "default_avatar": _static_icon("default-avatar.png") or "/static/icons/default-avatar.png",
        "cat_404": _cat_icon_url("404"),
        "cat_403": _cat_icon_url("403"),
    }


@app.middleware("http")
async def session_and_log(request: Request, call_next):
    if request.url.path.startswith("/static"):
        return await call_next(request)

    session_id = request.cookies.get("session_id")
    sess = get_session(session_id)
    request.state.user = sess["user"] if sess else None
    request.state.role = sess["role"] if sess else "anonymous"

    response = await call_next(request)

    if sess:
        response.set_cookie("session_id", session_id, httponly=True, samesite="lax",
                            max_age=int(SESSION_TIMEOUT.total_seconds()))

    # Запрет кэширования — чтобы кнопка «назад» не пускала без сессии
    if not request.url.path.startswith("/static"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"

    log_action(request.state.user, f"{request.method} {request.url.path}",
               f"status={response.status_code}")
    return response


def session_cookie(resp: RedirectResponse, session_id: str):
    resp.set_cookie("session_id", session_id, httponly=True, samesite="lax",
                    max_age=int(SESSION_TIMEOUT.total_seconds()))
    return resp


# ═══════════════════════════════════════════
#  МАРШРУТЫ
# ═══════════════════════════════════════════

@app.get("/", response_class=HTMLResponse)
@require_role("reader")
async def index(request: Request):
    books = storage.get_books()
    for b in books:
        avg, cnt = storage.get_avg_rating(b["id"])
        b["avg_rating"] = round(avg, 1)
        b["rating_count"] = cnt
    log_action(request.state.user, "VIEW_MAIN", f"books={len(books)}")
    return templates.TemplateResponse("main.html", {**ctx(request), "books": books})


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    if request.state.user:
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse("login.html", {**ctx(request), "error": None})


@app.post("/login")
async def login(request: Request, username: str = Form(...), password: str = Form(...)):
    # username может содержать email — ищем по логину или почте
    user = storage.find_user_by_login(username)
    if not user or not verify_password(password, user["password_hash"]):
        log_action(username, "LOGIN_FAIL", "bad credentials")
        return templates.TemplateResponse("login.html",
            {**ctx(request), "error": "Неверный логин/почта или пароль"}, status_code=401)
    session_id = create_session(user["username"], user["role"],
                                user.get("avatar_path", "/static/icons/default-avatar.png"))
    log_action(user["username"], "LOGIN_OK", f"role={user['role']}")
    return session_cookie(RedirectResponse("/", status_code=303), session_id)


@app.post("/register")
async def register(request: Request, username: str = Form(...), email: str = Form(...),
                   password: str = Form(...), password2: str = Form(...)):
    # Валидация
    if len(username) < 3:
        return templates.TemplateResponse("login.html",
            {**ctx(request), "error": "Логин минимум 3 символа"}, status_code=400)
    if len(password) < 4:
        return templates.TemplateResponse("login.html",
            {**ctx(request), "error": "Пароль минимум 4 символа"}, status_code=400)
    if password != password2:
        return templates.TemplateResponse("login.html",
            {**ctx(request), "error": "Пароли не совпадают! Котик недоволен."}, status_code=400)
    if "@" not in email or "." not in email.split("@")[-1]:
        return templates.TemplateResponse("login.html",
            {**ctx(request), "error": "Некорректная почта"}, status_code=400)
    if storage.find_user(username):
        return templates.TemplateResponse("login.html",
            {**ctx(request), "error": "Такой логин уже занят"}, status_code=400)
    existing_email = storage.find_user_by_login(email)
    if existing_email:
        return templates.TemplateResponse("login.html",
            {**ctx(request), "error": "Эта почта уже зарегистрирована"}, status_code=400)

    storage.add_user(username, hash_password(password), role="reader", email=email)
    log_action(username, "REGISTER_OK", f"email={email}")
    session_id = create_session(username, "reader")
    return session_cookie(RedirectResponse("/", status_code=303), session_id)


@app.get("/logout")
async def logout(request: Request):
    sid = request.cookies.get("session_id")
    log_action(request.state.user, "LOGOUT")
    destroy_session(sid)
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie("session_id")
    return resp


@app.get("/forbidden", response_class=HTMLResponse)
async def forbidden_page(request: Request):
    """Страница 403 — кот-гифка, ссылка на логин.
    Если сессия истекла — удаляем cookie, чтобы 'назад' не пускало."""
    sess = get_session(request.cookies.get("session_id"))
    log_action(request.state.user, "FORBIDDEN_ACCESS", request.url.path)
    resp = templates.TemplateResponse("403.html", ctx(request), status_code=403)
    if not sess:
        resp.delete_cookie("session_id")
    return resp

@app.get("/403", response_class=HTMLResponse)
async def direct_403(request: Request):
    """Чтобы при ручном вводе /403 в URL не было 404."""
    sess = get_session(request.cookies.get("session_id"))
    resp = templates.TemplateResponse("403.html", ctx(request), status_code=403)
    if not sess:
        resp.delete_cookie("session_id")
    return resp

@app.get("/book/{book_id}", response_class=HTMLResponse)
@require_role("reader")
async def book_page(request: Request, book_id: str):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Книга не найдена")
    avg, cnt = storage.get_avg_rating(book_id)
    comments = storage.get_comments(book_id)
    my_rating = storage.get_rating(book_id, request.state.user) if request.state.user else None
    log_action(request.state.user, "VIEW_BOOK", f"id={book_id}")
    return templates.TemplateResponse("book.html",
        {**ctx(request), "book": book, "avg_rating": round(avg, 1),
         "rating_count": cnt, "my_rating": my_rating, "comments": comments})


@app.post("/book/{book_id}/rate")
@require_role("reader")
async def rate_book(request: Request, book_id: str, score: int = Form(...)):
    if not 1 <= score <= 10:
        return JSONResponse({"error": "score must be 1..10"}, status_code=400)
    storage.set_rating(book_id, request.state.user, score)
    log_action(request.state.user, "RATE", f"book={book_id} score={score}")
    return RedirectResponse(f"/book/{book_id}", status_code=303)


@app.post("/book/{book_id}/comment")
@require_role("reader")
async def comment_book(request: Request, book_id: str, text: str = Form(...)):
    if not text.strip():
        return RedirectResponse(f"/book/{book_id}", status_code=303)
    storage.add_comment(book_id, request.state.user, text.strip())
    log_action(request.state.user, "COMMENT", f"book={book_id}")
    return RedirectResponse(f"/book/{book_id}", status_code=303)


@app.get("/profile", response_class=HTMLResponse)
@require_role("reader")
async def profile_page(request: Request):
    user = storage.find_user(request.state.user)
    if not user:
        user = {"username": request.state.user, "role": request.state.role,
                "avatar_path": "/static/icons/default-avatar.png", "email": "", "bio": ""}
    if not user.get("avatar_path"):
        user["avatar_path"] = "/static/icons/default-avatar.png"
    log_action(request.state.user, "VIEW_PROFILE")
    return templates.TemplateResponse("profile.html", {**ctx(request), "profile": user})


@app.post("/profile")
@require_role("reader")
async def profile_update(request: Request, new_password: str = Form(""),
                         avatar: UploadFile = File(None), bio: str = Form(None)):
    updates = {}
    if new_password and len(new_password) >= 4:
        updates["password_hash"] = hash_password(new_password)
    if avatar and avatar.filename:
        updates["avatar_path"] = save_upload(avatar, f"ava_{request.state.user}")
    if bio is not None:
        updates["bio"] = bio.strip()[:500]
    if updates:
        storage.update_user(request.state.user, **updates)
        log_action(request.state.user, "PROFILE_UPDATE", f"keys={list(updates.keys())}")
    return RedirectResponse("/profile", status_code=303)


@app.get("/edit", response_class=HTMLResponse)
@require_role("admin")
async def edit_page(request: Request):
    books = storage.get_books()
    log_action(request.state.user, "VIEW_EDIT", f"books={len(books)}")
    return templates.TemplateResponse("edit.html", {**ctx(request), "books": books})


@app.post("/edit")
@require_role("admin")
async def edit_save(request: Request, book_id: str = Form(None), author: str = Form(...),
                    title: str = Form(...), year: str = Form(...), words: str = Form(...),
                    summary: str = Form(...), cover: UploadFile = File(None)):
    cover_path = save_upload(cover, "cover") if cover and cover.filename else None
    if book_id:
        upd = {"author": author, "title": title, "year": year, "words": words, "summary": summary}
        if cover_path:
            upd["cover"] = cover_path
        storage.update_book(book_id, **upd)
        log_action(request.state.user, "BOOK_UPDATE", f"id={book_id}")
    else:
        new_id = storage.add_book(author, title, year, words, summary, cover_path or "", request.state.user)
        log_action(request.state.user, "BOOK_CREATE", f"id={new_id}")
    return RedirectResponse("/edit", status_code=303)


@app.post("/edit/delete/{book_id}")
@require_role("admin")
async def edit_delete(request: Request, book_id: str):
    storage.delete_book(book_id)
    log_action(request.state.user, "BOOK_DELETE", f"id={book_id}")
    return RedirectResponse("/edit", status_code=303)


@app.exception_handler(StarletteHTTPException)
async def http_exception(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404:
        log_action(getattr(request.state, "user", None), "404", request.url.path)
        return templates.TemplateResponse("404.html", ctx(request), status_code=404)
    if exc.status_code == 403:
        return templates.TemplateResponse("403.html", ctx(request), status_code=403)
    return HTMLResponse(f"<h1>{exc.status_code}</h1><p>{exc.detail}</p>", status_code=exc.status_code)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)