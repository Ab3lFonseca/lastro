"""Cotações da brapi (opcional). Um ativo por chamada e no máximo 1.000 chamadas/mês no plano grátis."""

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from zoneinfo import ZoneInfo

from lastro.sources.http import HttpClient, SourceError

URL = "https://brapi.dev/api/quote/{ticker}"
# Ativos liberados sem cadastro pela própria brapi.
OPEN_TICKERS = frozenset({"PETR4", "VALE3", "MGLU3", "ITUB4"})


@dataclass(slots=True)
class DayBar:
    date: dt.date
    open: Decimal | None
    high: Decimal | None
    low: Decimal | None
    close: Decimal
    turnover: Decimal | None


@dataclass(slots=True)
class BrapiQuote:
    ticker: str
    price: Decimal
    previous_close: Decimal | None
    quoted_at: dt.datetime
    bars: list[DayBar]


class NotCovered(SourceError):
    """A brapi não conhece o ativo ou exige token para ele."""


def _dec(value: object) -> Decimal | None:
    return Decimal(str(value)) if isinstance(value, int | float) and value > 0 else None


def fetch_quote(client: HttpClient, ticker: str, token: str | None, span: str = "5d") -> BrapiQuote:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    response = client.get(
        URL.format(ticker=ticker), params={"range": span, "interval": "1d"}, headers=headers
    )
    if response.status_code in {401, 403}:
        raise NotCovered(f"A brapi exige token válido para {ticker}.")
    if response.status_code in {400, 404}:
        raise NotCovered(f"A brapi não encontrou {ticker} no plano atual.")
    if response.status_code != 200:
        raise SourceError(f"brapi respondeu HTTP {response.status_code} para {ticker}.")
    try:
        body = response.json()["results"][0]
        price = _dec(body["regularMarketPrice"])
        quoted_at = dt.datetime.fromisoformat(body["regularMarketTime"].replace("Z", "+00:00"))
        if price is None or quoted_at.tzinfo is None or body["symbol"].upper() != ticker:
            raise ValueError
        bars = []
        for bar in body.get("historicalDataPrice") or []:
            close = _dec(bar.get("close"))
            if close is None:
                continue
            day = dt.datetime.fromtimestamp(bar["date"], ZoneInfo("America/Sao_Paulo")).date()
            volume = _dec(bar.get("volume"))
            bars.append(
                DayBar(day, _dec(bar.get("open")), _dec(bar.get("high")), _dec(bar.get("low")), close,
                       volume * close if volume else None)
            )  # fmt: skip
        return BrapiQuote(ticker, price, _dec(body.get("regularMarketPreviousClose")), quoted_at, bars)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
        raise SourceError(f"Resposta inesperada da brapi para {ticker}.") from error
