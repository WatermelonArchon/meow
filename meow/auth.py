import hashlib
import secrets
from datetime import datetime, timedelta
from functools import wraps

try:
    from passlib.context import CryptContext
    _pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
except Exception:
    _pwd_context = None

SESSION_TIMEOUT = timedelta(minutes=5)
_sessions = {}


def hash_password(password: str) -> str:
    if _pwd_context:
        return _pwd_context.hash(password)
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
    return f"pbkdf2${salt}${digest}"


def verify_password(password: str, hashed: str) -> bool:
    if not hashed:
        return False
    if hashed.startswith("pbkdf2$"):
        try:
            _, salt, digest = hashed.split("$", 2)
        except ValueError:
            return False
        check = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
        return secrets.compare_digest(check, digest)
    if _pwd_context:
        try:
            return _pwd_context.verify(password, hashed)
        except Exception:
            return False
    return False


def _cleanup_expired():
    now = datetime.now()
    expired = [s for s, v in _sessions.items() if now - v["last_activity"] > SESSION_TIMEOUT]
    for sid in expired:
        _sessions.pop(sid, None)


def create_session(username: str, role: str, avatar: str = "") -> str:
    _cleanup_expired()
    session_id = secrets.token_urlsafe(32)
    _sessions[session_id] = {
        "user": username,
        "role": role,
        "avatar": avatar or "/static/icons/default-avatar.png",
        "last_activity": datetime.now(),
    }
    return session_id


def get_session(session_id: str | None) -> dict | None:
    if not session_id or session_id not in _sessions:
        return None
    sess = _sessions[session_id]
    if datetime.now() - sess["last_activity"] > SESSION_TIMEOUT:
        del _sessions[session_id]
        return None
    sess["last_activity"] = datetime.now()
    return sess


def destroy_session(session_id: str | None):
    if session_id and session_id in _sessions:
        del _sessions[session_id]


def require_role(min_role: str):
    """Нет сессии → /login. Сессия есть но роль мала → /forbidden."""
    hierarchy = {"anonymous": 0, "reader": 1, "admin": 2}
    def decorator(func):
        from functools import wraps
        @wraps(func)
        async def wrapper(request, *args, **kwargs):
            from fastapi.responses import RedirectResponse, JSONResponse
            session_id = request.cookies.get("session_id")
            sess = get_session(session_id)
            user_role = sess["role"] if sess else "anonymous"

            if hierarchy.get(user_role, 0) < hierarchy.get(min_role, 0):
                if request.headers.get("accept", "").startswith("application/json"):
                    return JSONResponse({"error": "forbidden"}, status_code=403)
                # Нет валидной сессии → всегда /login (даже если cookie осталась от прошлого)
                if not sess:
                    return RedirectResponse("/login", status_code=303)
                # Сессия валидна, но роль недостаточна → /forbidden
                return RedirectResponse("/forbidden", status_code=303)

            request.state.user = sess["user"] if sess else None
            request.state.role = user_role
            return await func(request, *args, **kwargs)

        return wrapper

    return decorator