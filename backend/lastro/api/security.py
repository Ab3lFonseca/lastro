"""Barreiras HTTP: origem, tamanho, cabeçalhos e sessão obrigatória."""

from contextlib import suppress
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Cookie, Depends, HTTPException
from sqlalchemy.orm import Session
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from lastro.config import get_settings
from lastro.db import get_session
from lastro.models import User
from lastro.services import auth

COOKIE = "lastro_session"
HEADERS = {
    "content-security-policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
    "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "cross-origin-opener-policy": "same-origin",
    "cross-origin-resource-policy": "same-origin",
    "permissions-policy": "camera=(), microphone=(), geolocation=()",
}


class _TooLarge(Exception):
    pass


class Guard:
    """Recusa escrita vinda de outra origem e corpos grandes demais, antes de chegar às rotas."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        path: str = scope["path"]

        async def secured(message: Message) -> None:
            if message["type"] == "http.response.start":
                out = MutableHeaders(scope=message)
                for key, value in HEADERS.items():
                    out[key] = value
                if path.startswith("/api"):
                    out["cache-control"] = "no-store"
            await send(message)

        if scope["method"] not in {"GET", "HEAD", "OPTIONS"}:
            origin = headers.get("origin")
            same = origin is None or urlsplit(origin).netloc == headers.get("host")
            # O cabeçalho próprio força verificação CORS em qualquer página de terceiros.
            if not same or headers.get("x-lastro") != "1":
                await JSONResponse({"detail": "Origem da requisição não permitida."}, 403)(
                    scope, receive, secured
                )
                return
        upload = path == "/api/imports"
        limit = get_settings().max_upload_mb * 1024 * 1024 if upload else 1024 * 1024
        message = f"O envio excede {limit // 1024 // 1024} MB."
        declared = headers.get("content-length", "0")
        if declared.isdigit() and int(declared) > limit:
            await JSONResponse({"detail": message}, 413)(scope, receive, secured)
            return
        size = 0

        async def limited() -> Message:
            nonlocal size
            incoming = await receive()
            size += len(incoming.get("body", b""))
            if size > limit:
                raise _TooLarge
            return incoming

        async def replaced(outgoing: Message) -> None:
            # O framework converte a interrupção da leitura em 400; o motivo real é o tamanho.
            if size <= limit:
                await secured(outgoing)

        with suppress(_TooLarge):
            await self.app(scope, limited, replaced)
        if size > limit:
            await JSONResponse({"detail": message}, 413)(scope, receive, secured)


# "function": o commit acontece antes de a resposta sair. No padrão do FastAPI seria depois, e uma falha
# ao gravar chegaria à tela como sucesso.
Db = Annotated[Session, Depends(get_session, scope="function")]


def current_user(s: Db, lastro_session: Annotated[str | None, Cookie()] = None) -> User:
    user = auth.user_of(s, lastro_session)
    if user is None:
        raise HTTPException(401, "Entre para continuar.")
    return user


Me = Annotated[User, Depends(current_user)]
