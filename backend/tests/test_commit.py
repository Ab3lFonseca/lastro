"""A resposta só pode sair depois do commit: a tela relê os dados assim que a recebe."""

from sqlalchemy import event, text
from test_api import anonymous, api  # noqa: F401

from lastro import db


def test_response_is_sent_only_after_the_commit(api):  # noqa: F811
    order = []
    app = api.app

    async def spy(scope, receive, send):
        async def watched(message):
            if message["type"] == "http.response.start":
                order.append("resposta")
            await send(message)

        await app(scope, receive, watched)

    def committed(_):
        order.append("commit")

    event.listen(db.engine(), "commit", committed)
    transport = api._transport
    original, transport.app = transport.app, spy
    try:
        r = api.post("/api/alerts", json={"kind": "notice"})
    finally:
        transport.app = original
        event.remove(db.engine(), "commit", committed)
    assert r.status_code == 201
    assert order.index("commit") < order.index("resposta") and order[-1] == "resposta"


def test_failed_commit_is_not_reported_as_success(api):  # noqa: F811
    with db.transaction() as s:
        s.execute(text(
            "CREATE FUNCTION pg_temp_fail() RETURNS trigger LANGUAGE plpgsql AS "
            "$$ BEGIN RAISE EXCEPTION 'falha no commit'; END $$"
        ))  # fmt: skip
        s.execute(text(
            "CREATE CONSTRAINT TRIGGER fail_late AFTER INSERT ON alert_rule DEFERRABLE INITIALLY DEFERRED "
            "FOR EACH ROW EXECUTE FUNCTION pg_temp_fail()"
        ))  # fmt: skip
    api._transport.raise_server_exceptions = False
    try:
        assert api.post("/api/alerts", json={"kind": "notice"}).status_code == 500
    finally:
        with db.transaction() as s:
            s.execute(text("DROP TRIGGER fail_late ON alert_rule"))
            s.execute(text("DROP FUNCTION pg_temp_fail()"))
