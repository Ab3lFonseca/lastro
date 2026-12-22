"""Cliente HTTP comum: identificação honesta, limites, retentativas e gravação atômica."""

import datetime as dt
import os
import random
import tempfile
import threading
import time
from collections.abc import Callable
from email.utils import parsedate_to_datetime
from pathlib import Path

import httpx

from lastro.logs import log

USER_AGENT = "Lastro/0.1 (uso pessoal; coleta local de dados abertos)"
MAX_BYTES = 500 * 1024 * 1024
RETRYABLE = {429, 500, 502, 503, 504}
# Robôs são vedados na B3: a barreira fica no cliente para valer em qualquer coletor futuro.
FORBIDDEN_SUFFIXES = ("b3.com.br", "bmfbovespa.com.br")


class SourceError(RuntimeError):
    """Falha de fonte externa com mensagem adequada ao usuário."""


class RateLimited(SourceError):
    pass


def ensure_allowed(url: str) -> None:
    host = httpx.URL(url).host
    if any(host == s or host.endswith("." + s) for s in FORBIDDEN_SUFFIXES):
        raise SourceError("A B3 veda coleta automatizada. Baixe o arquivo manualmente e importe-o.")


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after")
    if not value:
        return None
    if value.isdigit():
        return float(value)
    try:
        return max(0.0, (parsedate_to_datetime(value) - dt.datetime.now(dt.UTC)).total_seconds())
    except (TypeError, ValueError):
        return None


class HttpClient:
    def __init__(
        self,
        *,
        min_interval: float = 0.0,
        attempts: int = 4,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self._client = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=httpx.Timeout(60, connect=15),
            follow_redirects=True,
            transport=transport,
            event_hooks={"request": [lambda request: ensure_allowed(str(request.url))]},
        )
        self._interval = min_interval
        self._attempts = attempts
        self._sleep = sleep
        self._last = 0.0
        self._lock = threading.Lock()

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "HttpClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _wait_turn(self) -> None:
        with self._lock:
            pause = self._last + self._interval - time.monotonic()
            if self._last and pause > 0:
                self._sleep(pause)
            self._last = time.monotonic()

    def _run[T](self, url: str, action: Callable[[], T | httpx.Response]) -> T | httpx.Response:
        host = httpx.URL(url).host
        reason = ""
        for attempt in range(1, self._attempts + 1):
            self._wait_turn()
            delay = min(60.0, 2.0**attempt) + random.random()  # noqa: S311
            try:
                result = action()
            except httpx.TransportError as error:
                reason = f"falha de conexão ({type(error).__name__})"
            else:
                if not isinstance(result, httpx.Response) or result.status_code not in RETRYABLE:
                    return result
                reason = f"HTTP {result.status_code}"
                requested = _retry_after(result)
                if requested is not None and requested > 120:
                    raise RateLimited(f"{host} pediu para aguardar {requested:.0f} s.")
                delay = requested if requested is not None else delay
            log.warning("fonte_retentativa", host=host, tentativa=attempt, motivo=reason)
            if attempt < self._attempts:
                self._sleep(delay)
        raise SourceError(f"{host} indisponível após {self._attempts} tentativas: {reason}.")

    def get(self, url: str, **kwargs) -> httpx.Response:
        response = self._run(url, lambda: self._client.get(url, **kwargs))
        assert isinstance(response, httpx.Response)
        return response

    def download(self, url: str, target: Path, etag: str | None = None) -> str | None:
        """Baixa para `target` de forma atômica. Devolve o novo ETag, ou None se nada mudou."""
        target.parent.mkdir(parents=True, exist_ok=True)
        headers = {"If-None-Match": etag} if etag else {}

        def action() -> str | httpx.Response | None:
            with self._client.stream("GET", url, headers=headers) as response:
                if response.status_code == 304:
                    return None
                if response.status_code != 200:
                    response.read()
                    if response.status_code in RETRYABLE:
                        return response
                    raise SourceError(f"{response.url.host} respondeu HTTP {response.status_code}.")
                handle, name = tempfile.mkstemp(dir=target.parent, suffix=".parcial")
                size = 0
                try:
                    with os.fdopen(handle, "wb") as output:
                        for chunk in response.iter_bytes():
                            size += len(chunk)
                            if size > MAX_BYTES:
                                raise SourceError(f"Arquivo de {response.url.host} excede o limite.")
                            output.write(chunk)
                    os.replace(name, target)
                except BaseException:
                    Path(name).unlink(missing_ok=True)
                    raise
                return response.headers.get("etag") or ""

        result = self._run(url, action)
        assert not isinstance(result, httpx.Response)
        return result
