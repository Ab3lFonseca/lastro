import datetime as dt

import pytest
from sqlalchemy import text

from lastro import cli, worker
from lastro.db import transaction
from lastro.models import SourceRun
from lastro.services import collect


@pytest.fixture
def jobs(clean):
    cli.migrate()
    with transaction() as s:
        s.execute(text("TRUNCATE procrastinate_jobs CASCADE"))
    with worker.queue.open():
        yield


def status():
    with transaction() as s:
        return [
            tuple(r)
            for r in s.execute(text("SELECT status::text, attempts FROM procrastinate_jobs ORDER BY id"))
        ]


def mark_running(attempts=0):
    with transaction() as s:
        s.execute(text("UPDATE procrastinate_jobs SET status = 'doing', attempts = :a"), {"a": attempts})


def test_same_task_is_not_queued_twice(jobs):
    assert worker.enqueue(worker.macro) is True
    assert worker.enqueue(worker.macro) is False


def test_interrupted_task_goes_back_to_the_queue(jobs):
    worker.enqueue(worker.synchronize, full=True)
    mark_running()
    assert worker.recover_interrupted() == 1
    assert status() == [("todo", 1)]


def test_interrupted_task_already_queued_again_does_not_run_twice(jobs):
    worker.enqueue(worker.synchronize, full=True)
    mark_running()
    worker.enqueue(worker.synchronize, full=True)
    assert worker.recover_interrupted() == 0
    assert status() == [("failed", 0), ("todo", 0)]


def test_task_that_always_kills_the_worker_is_abandoned(jobs):
    worker.enqueue(worker.synchronize, full=True)
    mark_running(attempts=5)
    assert worker.recover_interrupted() == 0
    assert status() == [("failed", 5)]


def test_only_one_worker_per_database(jobs):
    with worker.only_worker(), pytest.raises(SystemExit, match="Já existe"), worker.only_worker():
        pass
    with worker.only_worker():
        pass


def test_history_is_incomplete_until_every_year_was_loaded(clean):
    assert worker.history_incomplete()
    year = collect.today().year
    now = dt.datetime.now(dt.UTC)
    with transaction() as s:
        for source in ("CVM DFP", "CVM ITR", "CVM FII"):
            for y in range(2016, year - 1):
                failed = (source, y) == ("CVM FII", 2017)
                s.add(
                    SourceRun(source=source, scope=str(y), status="error" if failed else "ok", started_at=now)
                )
    assert worker.history_incomplete()
    with transaction() as s:
        s.add(SourceRun(source="CVM FII", scope="2017", status="ok", started_at=now))
    assert not worker.history_incomplete()
