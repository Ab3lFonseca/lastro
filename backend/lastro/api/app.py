from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from lastro.api.routes import open_routes, routes
from lastro.api.security import Guard
from lastro.config import get_settings
from lastro.domain.ledger import LedgerError
from lastro.importing.common import ImportFailure
from lastro.logs import configure_logging, log
from lastro.services.auth import AuthError


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    from lastro.worker import queue

    with queue.open():
        yield


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(title="Lastro", version="0.1.0", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url="/api/openapi.json")  # fmt: skip
    app.include_router(open_routes)
    app.include_router(routes)
    app.add_middleware(Guard)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

    @app.exception_handler(AuthError)
    async def on_auth(_: Request, error: AuthError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, error.status)

    @app.exception_handler(LedgerError)
    @app.exception_handler(ImportFailure)
    async def on_rule(_: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, 422)

    @app.exception_handler(RequestValidationError)
    async def on_validation(_: Request, error: RequestValidationError) -> JSONResponse:
        # Sem devolver o valor recebido, que pode conter senha.
        fields = [
            {"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in error.errors()
        ]
        return JSONResponse({"detail": "Confira os campos informados.", "fields": fields}, 422)

    @app.exception_handler(Exception)
    async def on_unexpected(request: Request, error: Exception) -> JSONResponse:
        log.error("erro_nao_tratado", rota=request.url.path, exc_info=error)
        return JSONResponse({"detail": "Erro interno. Os detalhes estão nos registros do servidor."}, 500)

    @app.api_route(
        "/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False
    )
    async def unknown_api(path: str) -> JSONResponse:
        return JSONResponse({"detail": "Rota não encontrada."}, 404)

    if settings.frontend_dir:
        _serve_frontend(app, settings.frontend_dir.resolve())
    return app


def _serve_frontend(app: FastAPI, root: Path) -> None:
    index = root / "index.html"

    @app.get("/{path:path}", include_in_schema=False)
    async def frontend(path: str) -> FileResponse:
        file = (root / path).resolve()
        if path and file.is_file() and file.is_relative_to(root):
            # Os arquivos em assets/ têm hash no nome e nunca mudam de conteúdo.
            cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
            return FileResponse(file, headers={"cache-control": cache})
        return FileResponse(index, headers={"cache-control": "no-cache"})
