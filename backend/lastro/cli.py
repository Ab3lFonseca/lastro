"""Comandos de manutenção: lastro <comando>."""

import argparse
import getpass
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import select, text

from lastro.config import get_settings
from lastro.db import transaction
from lastro.logs import configure_logging, log


def migrate() -> None:
    from lastro.worker import queue

    root = Path(__file__).resolve().parent.parent
    command.upgrade(Config(str(root / "alembic.ini")), "head")
    with transaction() as s:
        exists = s.scalar(text("SELECT to_regclass('procrastinate_jobs')"))
    if not exists:
        with queue.open():
            queue.schema_manager.apply_schema()
    log.info("banco_atualizado")


def serve(host: str, port: int) -> None:
    import uvicorn

    uvicorn.run(
        "lastro.api.app:create_app", factory=True, host=host, port=port, access_log=False, server_header=False
    )


def work(queue_only: bool) -> None:
    import asyncio

    from lastro.worker import catch_up, only_worker, queue, recover_interrupted

    async def main() -> None:
        async with queue.open_async():
            await queue.run_worker_async(concurrency=2, delete_jobs="successful")

    with only_worker():
        recover_interrupted()
        if queue_only:
            queue.periodic_registry.periodic_tasks.clear()
        else:
            with queue.open():
                catch_up()
        asyncio.run(main())


def reset_password() -> None:
    from lastro.models import User
    from lastro.services import auth

    password = getpass.getpass("Nova senha: ")
    if password != getpass.getpass("Repita a senha: "):
        sys.exit("As senhas são diferentes.")
    with transaction() as s:
        user = s.scalar(select(User).limit(1))
        if user is None:
            sys.exit("O acesso ainda não foi configurado.")
        try:
            auth.change_password(s, user, password)
        except auth.AuthError as error:
            sys.exit(str(error))
        auth.clear_failures(s)
    print("Senha alterada. As sessões abertas foram encerradas.")


def verify() -> None:
    """Confere a consistência do livro e do esquema. Usado depois de restaurar um backup."""
    from sqlalchemy import func

    from lastro.models import Analysis, Filing, Movement
    from lastro.services.portfolio import holdings

    with transaction() as s:
        positions, _ = holdings(s)
        triggers = s.scalar(
            text("SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal AND tgname LIKE 'movement_%'")
        )
        if triggers != 2:
            sys.exit("A proteção contra alteração do livro está ausente.")
        totals = {
            m.__tablename__: s.scalar(select(func.count()).select_from(m))
            for m in (Movement, Filing, Analysis)
        }
    held = sum(1 for p in positions.values() if p.quantity)
    print(f"Consistente: {totals}, {held} ativo(s) em carteira.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="lastro", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate", help="cria ou atualiza o banco")
    api = commands.add_parser("serve", help="inicia a API")
    api.add_argument("--host", default="127.0.0.1")
    api.add_argument("--port", type=int, default=8000)
    worker = commands.add_parser("worker", help="inicia as atualizações automáticas")
    worker.add_argument("--queue-only", action="store_true", help="atende só a fila, sem agenda (testes)")
    sync = commands.add_parser("sync", help="atualiza os dados públicos agora")
    sync.add_argument("--full", action="store_true", help="carrega todo o histórico")
    sync.add_argument("--force", action="store_true", help="reprocessa mesmo sem mudança na fonte")
    commands.add_parser("analyze", help="recalcula todas as análises")
    commands.add_parser("verify", help="confere a consistência do banco")
    commands.add_parser("reset-password", help="define uma nova senha")
    args = parser.parse_args()
    configure_logging(get_settings().log_level)
    if args.command == "migrate":
        migrate()
    elif args.command == "serve":
        serve(args.host, args.port)
    elif args.command == "worker":
        work(args.queue_only)
    elif args.command == "sync":
        from lastro.services.analysis import infer_price_events, refresh
        from lastro.services.sync import synchronize

        failures = synchronize(full=args.full, force=args.force)
        infer_price_events()
        refresh()
        for step, reason in failures.items():
            print(f"FALHOU {step}: {reason}")
        sys.exit(1 if failures else 0)
    elif args.command == "analyze":
        from lastro.services.analysis import infer_price_events, refresh

        infer_price_events()
        print(f"{refresh()} análises atualizadas.")
    elif args.command == "verify":
        verify()
    else:
        reset_password()
