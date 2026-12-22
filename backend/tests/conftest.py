import os
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

# Os testes usam um banco descartável próprio; nunca o banco do usuário.
BASE = os.environ.get("LASTRO_TEST_DATABASE_URL", "postgresql+psycopg://lastro@127.0.0.1:55432/lastro_test")
WORKER = os.environ.get("PYTEST_XDIST_WORKER", "gw0")
URL = f"{BASE}_{WORKER}"
if "test" not in URL.rsplit("/", 1)[1]:
    raise RuntimeError("LASTRO_TEST_DATABASE_URL precisa apontar para um banco com 'test' no nome.")
os.environ["LASTRO_DATABASE_URL"] = URL
os.environ.pop("LASTRO_BRAPI_TOKEN", None)

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import text  # noqa: E402

from lastro import db  # noqa: E402
from lastro.config import get_settings  # noqa: E402
from lastro.models import Base, User  # noqa: E402

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="session")
def database() -> Iterator[None]:
    dsn = BASE.replace("+psycopg", "")
    server, name = dsn.rsplit("/", 1)
    name = f"{name}_{WORKER}"
    with psycopg.connect(f"{server}/postgres", autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        c.execute(f'CREATE DATABASE "{name}"')
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    yield
    db.engine().dispose()
    with psycopg.connect(f"{server}/postgres", autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture
def clean(database, tmp_path) -> Iterator[None]:
    get_settings().data_dir = tmp_path / "data"
    names = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with db.engine().begin() as c:
        # Só o papel de teste desliga os gatilhos de imutabilidade, para limpar entre casos.
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
def user(clean) -> User:
    with db.transaction() as s:
        u = User(name="Teste", password_hash="x")
        s.add(u)
        s.flush()
        s.expunge(u)
    return u
