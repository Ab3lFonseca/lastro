"""A metodologia publicada precisa ser a que o código aplica. Para regravar: python tests/test_docs.py"""

from pathlib import Path

import pytest

from lastro.domain.methodology import CATALOG, DIMENSIONS, NOT_APPLICABLE, SECTOR_LABELS, VERSION, curves

DOC = Path(__file__).parents[2] / "docs" / "metodologia.md"
MARK = "<!-- gerado a partir de lastro/domain/methodology.py -->"


def number(code: str, x: float) -> str:
    unit = CATALOG[code].unit
    if unit.startswith("%"):
        return f"{x * 100:g}%".replace(".", ",")
    if x >= 1e9:
        return f"{x / 1e9:g} bi".replace(".", ",")
    if x >= 1e6:
        return f"{x / 1e6:g} mi".replace(".", ",")
    return f"{x:g}".replace(".", ",") + ("x" if unit == "x" else "")


def tables() -> str:
    out = [
        f"Versão {VERSION}.",
        "",
        "## Indicadores",
        "",
        "| Indicador | Cálculo | Leitura |",
        "|---|---|---|",
    ]
    out += [f"| {m.label} | {m.formula} | {m.explanation} |" for m in CATALOG.values()]
    out += ["", "## Curvas por setor", "", "Cada par é valor → pontos; entre dois pares, interpolação linear.",
            "O peso vale dentro da dimensão."]  # fmt: skip
    for sector, label in SECTOR_LABELS.items():
        out += ["", f"### {label}", "", "| Dimensão | Indicador | Peso | Curva |", "|---|---|---|---|"]
        rules = sorted(curves(sector).items(), key=lambda i: list(DIMENSIONS).index(i[1][0]))
        for code, (dimension, weight, curve) in rules:
            points = "; ".join(f"{number(code, x)} → {y:g}" for x, y in curve)
            out.append(f"| {DIMENSIONS[dimension][0]} | {CATALOG[code].label} | {weight:g} | {points} |")
        blocked = NOT_APPLICABLE.get(sector, {})
        if blocked:
            out += ["", "Não se aplicam:", ""]
            out += [f"- **{CATALOG[c].label}:** {why}" for c, why in blocked.items()]
    return "\n".join(out) + "\n"


@pytest.mark.skipif(not DOC.exists(), reason="documentação fora desta cópia")
def test_published_methodology_matches_the_code():
    assert DOC.read_text(encoding="utf-8").split(MARK)[1].strip() == tables().strip()


if __name__ == "__main__":
    head = DOC.read_text(encoding="utf-8").split(MARK)[0]
    DOC.write_text(head + MARK + "\n\n" + tables(), encoding="utf-8")
