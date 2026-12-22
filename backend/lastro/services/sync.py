"""Ordem de atualização das fontes públicas."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from lastro.config import get_settings
from lastro.logs import log
from lastro.services import collect
from lastro.sources.cvm import FIRST_LISTING_YEAR
from lastro.sources.http import HttpClient, SourceError


@dataclass(frozen=True, slots=True)
class Step:
    name: str
    run: Callable[[], None]


def _steps(cvm: HttpClient, api: HttpClient, full: bool, force: bool) -> list[Step]:
    year = collect.today().year
    first = get_settings().first_statement_year
    years = list(range(year, first - 1, -1))
    # Na rotina diária só mudam os arquivos recentes; companhias reapresentam o ano anterior.
    recent = years if full else years[:2]
    steps = [Step("Cadastro de companhias", partial(collect.collect_companies, cvm, force))]
    # As listas de ativos vêm antes: definem quais companhias, inclusive as que saíram da bolsa, entram.
    steps += [
        Step(f"Ativos listados {y}", partial(collect.collect_securities, cvm, y, force))
        for y in recent
        if y >= FIRST_LISTING_YEAR
    ]
    for y in recent:
        steps.append(
            Step(f"Demonstrações trimestrais {y}", partial(collect.collect_statements, cvm, "ITR", y, force))
        )
        if y < year:
            steps.append(
                Step(f"Demonstrações anuais {y}", partial(collect.collect_statements, cvm, "DFP", y, force))
            )
        steps.append(Step(f"Fundos imobiliários {y}", partial(collect.collect_funds, cvm, y, force)))
        if y >= year - 1:
            steps.append(Step(f"Comunicados {y}", partial(collect.collect_notices, cvm, y, force)))
    # Por último: o Banco Central costuma oscilar, e a espera não deve atrasar os balanços.
    steps += [Step(f"Indicador {s}", partial(collect.collect_macro, api, s)) for s in ("CDI", "IPCA", "USD")]
    return steps


def synchronize(*, full: bool = False, force: bool = False) -> dict[str, str]:
    """Executa todas as etapas; a falha de uma não interrompe as demais."""
    failures: dict[str, str] = {}
    with HttpClient(min_interval=get_settings().cvm_delay_seconds) as cvm, HttpClient(min_interval=1) as api:
        steps = _steps(cvm, api, full, force)
        for position, step in enumerate(steps, 1):
            log.info("sincronizacao", etapa=step.name, posicao=position, total=len(steps))
            try:
                step.run()
            except SourceError as error:
                failures[step.name] = str(error)
            except Exception as error:
                log.exception("sincronizacao_erro", etapa=step.name)
                failures[step.name] = f"Erro interno: {type(error).__name__}"
    return failures
