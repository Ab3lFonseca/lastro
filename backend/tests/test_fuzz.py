"""Entradas geradas a partir do esquema da API: nenhuma pode causar erro interno nem vazar detalhe técnico."""

import schemathesis
from hypothesis import HealthCheck, settings
from test_api import anonymous, api  # noqa: F401

from lastro.api.app import create_app

schema = schemathesis.openapi.from_dict(create_app().openapi())
# Sair e trocar a senha encerrariam a sessão no meio dos testes; têm testes próprios.
chosen = schema.exclude(path_regex=r"/auth/|/imports$")


@chosen.parametrize()
@settings(max_examples=25, deadline=None, suppress_health_check=list(HealthCheck))
def test_no_input_breaks_the_api(case, api):  # noqa: F811
    kwargs = case.as_transport_kwargs(base_url="http://localhost")
    for key in ("cookies",):
        kwargs.pop(key, None)
    kwargs["headers"] = {
        k: v for k, v in dict(kwargs.get("headers") or {}).items() if k.lower() == "content-type"
    }
    response = api.request(**kwargs)
    assert response.status_code < 500, f"{case.method} {case.formatted_path}: {response.text[:300]}"
    assert "Traceback" not in response.text and "psycopg" not in response.text
