"""Importação em duas etapas: leitura para conferência e, só depois, registro."""

import datetime as dt
import hashlib
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from lastro.config import get_settings
from lastro.domain.ledger import LedgerError, effective
from lastro.importing import cotahist
from lastro.importing.b3 import read_workbook
from lastro.importing.common import ImportFailure, content_key, fingerprints, fold
from lastro.importing.sinacor import read_note
from lastro.importing.table import read_csv
from lastro.models import Asset, Company, ImportBatch, ImportItem, Movement, UpcomingIncome, User
from lastro.services import portfolio

DECIMALS = ("quantity", "unit_price", "amount", "factor", "costs", "tax")
DATES = ("date", "pay_date")
LABELS = {
    "csv": "CSV",
    "b3-negociacao": "B3, Negociação",
    "b3-movimentacao": "B3, Movimentação",
    "b3-proventos": "B3, Proventos recebidos",
    "b3-provisionados": "B3, Proventos provisionados",
    "nota-corretagem": "Nota de corretagem",
    "cotahist": "B3, histórico de cotações",
}


def encode(data: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in data.items():
        if isinstance(value, dt.date):
            result[key] = value.isoformat()
        elif isinstance(value, Decimal) or (key in DECIMALS and value is not None):
            result[key] = f"{Decimal(value).normalize():f}"
        else:
            result[key] = value
    return result


def decode(data: dict[str, Any]) -> dict[str, Any]:
    result = dict(data)
    for key in DECIMALS:
        if result.get(key) is not None:
            result[key] = Decimal(str(result[key]))
    for key in DATES:
        if result.get(key):
            result[key] = dt.date.fromisoformat(result[key])
    return result


def _name_resolver(s: Session):
    """Sugere o código a partir do nome na nota ('PETROBRAS PN' -> PETR4). Só sugere: exige revisão."""
    suffixes = {"ON": "3", "PN": "4", "PNA": "5", "PNB": "6", "UNT": "11", "CI": "11"}
    names: dict[str, set[str]] = {}
    query = select(Asset.ticker, Asset.name, Company.trade_name).outerjoin(
        Company, Company.cnpj == Asset.cnpj
    )
    for ticker, name, trade in s.execute(query.where(Asset.listed_until.is_not(None))):
        for label in (name, trade):
            if words := fold(label):
                names.setdefault(words, set()).add(ticker)

    def resolve(text: str) -> str | None:
        if direct := re.search(r"\b([A-Z]{4}\d{1,2})\b", text):
            return direct.group(1)
        words = text.split()
        if len(words) < 2 or words[-1].upper() not in suffixes:
            return None
        stem, suffix = fold(" ".join(words[:-1])), suffixes[words[-1].upper()]
        matches = {
            t for label, found in names.items() if label.startswith(stem) for t in found if t[4:] == suffix
        }
        return matches.pop() if len(matches) == 1 else None

    return resolve


def create_batch(s: Session, user: User, filename: str, content: bytes) -> ImportBatch:
    """Lê o arquivo e grava a prévia. Nenhuma movimentação é criada aqui."""
    if not content:
        raise ImportFailure("O arquivo está vazio.")
    name = Path(filename).name[:200]
    suffix = Path(name).suffix.lower()
    digest = hashlib.sha256(content).hexdigest()
    if suffix in {".zip", ".txt"}:
        return _price_batch(s, user, name, digest, content)
    if suffix == ".xlsx":
        parsed = read_workbook(content)
    elif suffix == ".csv":
        parsed = read_csv(content)
    elif suffix == ".pdf":
        parsed = read_note(content, _name_resolver(s))
    else:
        raise ImportFailure(
            "Formato não aceito. Use .xlsx da B3, .csv, .pdf de nota ou o COTAHIST (.zip ou .txt)."
        )
    if not parsed.rows:
        raise ImportFailure("O arquivo foi reconhecido, mas não contém linhas.")
    batch = ImportBatch(user_id=user.id, filename=name, file_hash=digest, layout=parsed.layout, summary={})
    s.add(batch)
    s.flush()
    movements = list(s.scalars(select(Movement)))
    active_ids = {e.id for e in effective(portfolio.entry_of(m) for m in movements)}
    active = [m for m in movements if m.id in active_ids]
    prints = {m.fingerprint for m in active if m.fingerprint}
    contents = Counter(
        content_key({k: getattr(m, k) for k in ("kind", "ticker", "date", *DECIMALS)}) for m in active
    )
    others = {(m.kind, m.ticker, m.date): m.source for m in active}
    label = LABELS[parsed.layout]
    for row, print_ in zip(parsed.rows, fingerprints(parsed.rows), strict=True):
        status, reason = row.status, row.reason
        if print_ and not row.data.get("upcoming"):
            key, occurrence = print_.split(":")
            near = others.get((row.data.get("kind"), row.data.get("ticker"), row.data.get("date")))  # type: ignore[arg-type]
            if print_ in prints or contents[key] > int(occurrence):
                status, reason = "duplicate", "Já está na carteira."
            elif status == "new" and near and near != label:
                status = "review"
                reason = (
                    f"Já existe movimentação deste tipo, ativo e data vinda de '{near}'. Confirme se é outra."
                )
        s.add(
            ImportItem(
                batch_id=batch.id,
                line=row.line,
                status=status,
                reason=reason,
                fingerprint=print_,
                data=encode(row.data),
                raw=row.raw,
            )
        )
    return batch


def _price_batch(s: Session, user: User, name: str, digest: str, content: bytes) -> ImportBatch:
    folder = get_settings().data_dir / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{digest}.cotahist"
    path.write_bytes(content)
    try:
        preview = cotahist.preview(path)
    except ImportFailure:
        path.unlink(missing_ok=True)
        raise
    assert preview.first and preview.last
    batch = ImportBatch(
        user_id=user.id,
        filename=name,
        file_hash=digest,
        layout="cotahist",
        summary={
            "prices": preview.prices,
            "tickers": len(preview.tickers),
            "first": preview.first.isoformat(),
            "last": preview.last.isoformat(),
        },
    )
    s.add(batch)
    s.flush()
    return batch


def _pending(s: Session, user: User, batch_id: int) -> ImportBatch:
    batch = s.scalar(
        select(ImportBatch)
        .where(ImportBatch.id == batch_id, ImportBatch.user_id == user.id)
        .with_for_update()
    )
    if batch is None:
        raise ImportFailure("Importação não encontrada.")
    if batch.status != "pending":
        raise ImportFailure("Esta importação já foi concluída.")
    return batch


def edit_item(
    s: Session, user: User, batch_id: int, item_id: int, data: dict[str, Any] | None, accept: bool
) -> None:
    """Corrige e aceita uma linha, ou a descarta."""
    _pending(s, user, batch_id)
    item = s.get(ImportItem, item_id)
    if item is None or item.batch_id != batch_id:
        raise ImportFailure("Linha não encontrada.")
    if not accept:
        item.status, item.reason = "discarded", "Descartada por você."
        return
    merged = decode(item.data) | (data or {})
    if not merged.get("upcoming"):
        if not merged.get("ticker") or not merged.get("date") or not merged.get("kind"):
            raise ImportFailure("Informe tipo, ativo e data.")
        portfolio.validate(merged["kind"], merged)
    item.data = encode(merged)
    item.status, item.reason = "new", "Conferida por você." if data else item.reason


def commit_batch(s: Session, user: User, batch_id: int, *, ignore_review: bool) -> dict[str, int]:
    batch = _pending(s, user, batch_id)
    items = list(
        s.scalars(select(ImportItem).where(ImportItem.batch_id == batch_id).order_by(ImportItem.line))
    )
    waiting = [i for i in items if i.status == "review"]
    if waiting and not ignore_review:
        raise ImportFailure(
            f"Há {len(waiting)} linha(s) para revisar. Corrija, descarte ou confirme sem elas."
        )
    accepted = [i for i in items if i.status == "new"]
    label = LABELS[batch.layout]
    used = set(s.scalars(select(Movement.fingerprint).where(Movement.fingerprint.is_not(None))))
    rows, upcoming = [], []
    for item in accepted:
        data = decode(item.data)
        if data.pop("upcoming", False):
            upcoming.append((item, data))
            continue
        print_ = item.fingerprint or f"{content_key(data)}:linha{item.id}"
        while print_ in used:
            # Só ocorre ao reimportar algo estornado: é um fato novo, com identidade própria.
            print_ = f"{print_[:70]}+{len(used)}"
        used.add(print_)
        fields = {k: data.get(k) for k in ("kind", "ticker", "date", "quantity", "unit_price", "factor", "amount", "broker", "notes")}  # fmt: skip
        rows.append(
            fields
            | {"costs": data.get("costs") or Decimal(0), "tax": data.get("tax") or Decimal(0)}
            | {"source": label, "fingerprint": print_, "batch_id": batch.id}
        )
    try:
        if rows:
            portfolio.add_movements(s, user, rows)
    except LedgerError as error:
        raise ImportFailure(f"Nada foi registrado. {error}") from error
    if batch.layout == "b3-provisionados":
        # A planilha é um retrato do momento: o que não está nela deixou de ser previsto.
        s.execute(
            delete(UpcomingIncome).where(UpcomingIncome.user_id == user.id, UpcomingIncome.source == label)
        )
        for item, data in upcoming:
            portfolio.ensure_asset(s, data["ticker"])
            s.execute(
                insert(UpcomingIncome).values(
                    user_id=user.id, ticker=data["ticker"], kind=data["kind"], pay_date=data.get("pay_date"),
                    quantity=data.get("quantity"), net_amount=data["amount"], source=label,
                    fingerprint=item.fingerprint,
                )
            )  # fmt: skip
    for item in accepted:
        item.status = "committed"
    batch.status, batch.committed_at = "committed", dt.datetime.now(dt.UTC)
    result = {"movements": len(rows), "upcoming": len(upcoming), "skipped": len(items) - len(accepted)}
    batch.summary = dict(result)
    return result


def load_price_batch(s: Session, batch_id: int) -> None:
    """Executado pelo worker: carrega o COTAHIST já conferido pelo usuário."""
    batch = s.get(ImportBatch, batch_id)
    if batch is None or batch.status != "processing":
        return
    path = get_settings().data_dir / "uploads" / f"{batch.file_hash}.cotahist"
    if not path.exists():
        raise ImportFailure("O arquivo enviado não está mais disponível. Envie-o de novo.")
    cotahist.load(s, path)
    batch.status, batch.committed_at = "committed", dt.datetime.now(dt.UTC)
    path.unlink(missing_ok=True)


def counts(s: Session, batch_id: int) -> dict[str, int]:
    query = (
        select(ImportItem.status, func.count())
        .where(ImportItem.batch_id == batch_id)
        .group_by(ImportItem.status)
    )
    return dict(s.execute(query).all())
