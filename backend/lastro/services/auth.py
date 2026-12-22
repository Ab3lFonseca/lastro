"""Usuário único, senha com Argon2id e sessão opaca guardada só como hash."""

import datetime as dt
import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from lastro.config import get_settings
from lastro.models import AuditLog, LoginFailure, LoginSession, User
from lastro.services.alerts import create_defaults

_hasher = PasswordHasher()
MAX_FAILURES = 5
WINDOW = dt.timedelta(minutes=15)
MIN_PASSWORD = 12


class AuthError(Exception):
    def __init__(self, message: str, status: int = 401):
        super().__init__(message)
        self.status = status


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def check_password_rules(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise AuthError(f"A senha precisa de pelo menos {MIN_PASSWORD} caracteres.", 422)
    if len(set(password)) < 5:
        raise AuthError("Use uma senha menos repetitiva.", 422)


def setup(s: Session, name: str, password: str) -> User:
    if s.scalar(select(func.count(User.id))):
        raise AuthError("O acesso já foi configurado.", 409)
    check_password_rules(password)
    user = User(name=name, password_hash=_hasher.hash(password), settings={})
    s.add(user)
    try:
        s.flush()
    except IntegrityError as error:
        raise AuthError("O acesso já foi configurado.", 409) from error
    create_defaults(s, user)
    s.add(AuditLog(user_id=user.id, action="auth.setup", detail={}))
    return user


def open_session(s: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    now = dt.datetime.now(dt.UTC)
    s.execute(delete(LoginSession).where(LoginSession.expires_at < now))
    s.add(
        LoginSession(
            token_hash=_digest(token),
            user_id=user.id,
            expires_at=now + dt.timedelta(hours=get_settings().session_hours),
        )
    )
    return token


def blocked(s: Session) -> bool:
    since = dt.datetime.now(dt.UTC) - WINDOW
    return (s.scalar(select(func.count(LoginFailure.id)).where(LoginFailure.at > since)) or 0) >= MAX_FAILURES


def verify(s: Session, password: str) -> User | None:
    user = s.scalar(select(User).limit(1))
    if user is None:
        return None
    try:
        _hasher.verify(user.password_hash, password)
    except (VerificationError, InvalidHashError):
        return None
    if _hasher.check_needs_rehash(user.password_hash):
        user.password_hash = _hasher.hash(password)
    return user


def register_failure(s: Session) -> None:
    s.add(LoginFailure())
    s.add(AuditLog(user_id=None, action="auth.failure", detail={}))


def clear_failures(s: Session) -> None:
    s.execute(delete(LoginFailure))


def user_of(s: Session, token: str | None) -> User | None:
    if not token:
        return None
    return s.scalar(
        select(User)
        .join(LoginSession, LoginSession.user_id == User.id)
        .where(LoginSession.token_hash == _digest(token), LoginSession.expires_at > dt.datetime.now(dt.UTC))
    )


def close_session(s: Session, token: str | None) -> None:
    if token:
        s.execute(delete(LoginSession).where(LoginSession.token_hash == _digest(token)))


def change_password(s: Session, user: User, new: str) -> None:
    """Troca a senha e encerra todas as sessões, inclusive a atual."""
    check_password_rules(new)
    user.password_hash = _hasher.hash(new)
    s.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    s.add(AuditLog(user_id=user.id, action="auth.password", detail={}))
