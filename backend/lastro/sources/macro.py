"""Banco Central (SGS) e IBGE."""

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal

from lastro.sources.http import HttpClient, SourceError

SGS = {"CDI": 12, "USD": 1, "IPCA": 433}
_SGS_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados"
_IBGE_URL = "https://servicodados.ibge.gov.br/api/v3/agregados/1737/periodos/-1/variaveis/63"


def fetch_sgs(
    client: HttpClient, series: str, start: dt.date, end: dt.date
) -> Iterator[list[tuple[dt.date, Decimal]]]:
    """Entrega a série do SGS um ano por vez.

    O serviço aceita até 10 anos, mas estoura o tempo em janelas longas. Entregar por partes
    permite gravar o que já chegou e retomar dali na próxima tentativa.
    """
    while start <= end:
        stop = min(end, start + dt.timedelta(days=365))
        response = client.get(
            _SGS_URL.format(code=SGS[series]),
            params={"formato": "json", "dataInicial": f"{start:%d/%m/%Y}", "dataFinal": f"{stop:%d/%m/%Y}"},
        )
        # O SGS responde 404 quando não há observação na janela.
        if response.status_code != 404:
            if response.status_code != 200:
                raise SourceError(f"Banco Central respondeu HTTP {response.status_code} para {series}.")
            if "json" not in response.headers.get("content-type", ""):
                raise SourceError("O Banco Central devolveu uma página de erro no lugar dos dados.")
            try:
                yield [
                    (dt.datetime.strptime(i["data"], "%d/%m/%Y").date(), Decimal(i["valor"]))
                    for i in response.json()
                ]
            except (ValueError, KeyError, TypeError, ArithmeticError) as error:
                raise SourceError(f"Resposta inesperada do Banco Central para {series}.") from error
        start = stop + dt.timedelta(days=1)


def fetch_ibge_ipca(client: HttpClient) -> tuple[dt.date, Decimal]:
    """Última variação mensal do IPCA direto do IBGE, para conferir o valor do Banco Central."""
    response = client.get(_IBGE_URL, params={"localidades": "N1[all]"})
    if response.status_code != 200:
        raise SourceError(f"IBGE respondeu HTTP {response.status_code}.")
    try:
        series = response.json()[0]["resultados"][0]["series"][0]["serie"]
        period, value = max(series.items())
        return dt.date(int(period[:4]), int(period[4:]), 1), Decimal(value)
    except (ValueError, KeyError, IndexError, TypeError, ArithmeticError) as error:
        raise SourceError("Resposta inesperada do IBGE.") from error
