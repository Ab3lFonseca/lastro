import { Link } from "@tanstack/react-router"
import { useState } from "react"
import { buttonClass, Delta, Empty, Facts, Load, PageHeader, Section, Select, Table, Tag } from "@/components/ui"
import { date, money, number, percent, signedMoney, signedPercent } from "@/lib/format"
import { useApi } from "@/lib/queries"
import { KIND_LABEL, SECTOR_LABEL, type Portfolio, type Position } from "@/lib/types"

const orders: Record<string, { label: string; by: (p: Position) => number | string }> = {
  market_value: { label: "Maior valor", by: (p) => -Number(p.market_value ?? p.cost) },
  total_return_pct: { label: "Maior retorno", by: (p) => -Number(p.total_return_pct ?? -99) },
  income_12m: { label: "Mais proventos", by: (p) => -Number(p.income_12m) },
  ticker: { label: "Código", by: (p) => p.ticker },
}
export function Holdings() {
  const query = useApi<Portfolio>("/portfolio")
  const [order, setOrder] = useState("market_value")
  return (
    <>
      <PageHeader title="Posições"><Link to="/movimentacoes" search={{ nova: true }} className={buttonClass("primary")}>Registrar movimentação</Link></PageHeader>
      <Load query={query}>{(p) => {
        const by = orders[order]!.by
        const rows = [...p.positions].sort((a, b) => (by(a) < by(b) ? -1 : 1))
        return (
          <>
            {rows.length === 0 ? <div className="rounded-quadro bg-face p-5"><Empty title="Nenhum ativo em carteira." action={<Link to="/importar" className={buttonClass("primary")}>Importar arquivos</Link>} /></div> : (
              <Section title={`${rows.length} ${rows.length === 1 ? "ativo" : "ativos"}`} aside={<label className="flex items-center gap-2 text-sm text-tinta-2">Ordenar por<Select className="w-auto!" value={order} onChange={(e) => setOrder(e.target.value)}>{Object.entries(orders).map(([k, o]) => <option key={k} value={k}>{o.label}</option>)}</Select></label>}>
                <Table label="Posições" head={[{ label: "Ativo" }, { label: "Quantidade", right: true }, { label: "Preço médio", right: true }, { label: "Preço", right: true }, { label: "Valor", right: true }, { label: "Não realizado", right: true }, { label: "Proventos 12m", right: true }, { label: "Retorno total", right: true }, { label: "Peso", right: true }]}>
                  {rows.map((r) => (
                    <tr key={r.ticker}>
                      <td><Link to="/ativos/$ticker" params={{ ticker: r.ticker }} className="elo font-semibold">{r.ticker}</Link><span className="block max-w-44 truncate text-sm text-tinta-2">{r.kind === "FII" ? KIND_LABEL.FII : SECTOR_LABEL[r.sector]}</span></td>
                      <td className="text-right">{number(r.quantity, 8)}</td>
                      <td className="text-right whitespace-nowrap">{money(r.average_price)}</td>
                      <td className="text-right whitespace-nowrap">{r.price === null ? <Tag tone="warn">sem cotação</Tag> : <>{money(r.price)}<span className="block text-sm text-tinta-2">{r.price_stale && <span className="text-alerta">antiga, </span>}{date(r.price_date).slice(0, 5)}</span></>}</td>
                      <td className="text-right whitespace-nowrap font-semibold">{r.market_value === null ? "" : money(r.market_value)}</td>
                      <td className="text-right whitespace-nowrap">{r.unrealized !== null && <Delta value={r.unrealized}>{signedMoney(r.unrealized)}<span className="block text-sm">{signedPercent(r.unrealized_pct)}</span></Delta>}</td>
                      <td className="text-right whitespace-nowrap">{money(r.income_12m)}<span className="block text-sm text-tinta-2">{percent(r.yield_on_cost)} do custo</span></td>
                      <td className="text-right whitespace-nowrap">{r.total_return !== null && <Delta value={r.total_return}>{signedMoney(r.total_return)}<span className="block text-sm">{signedPercent(r.total_return_pct)}</span></Delta>}</td>
                      <td className="text-right">{r.weight === null ? "" : percent(r.weight)}</td>
                    </tr>
                  ))}
                </Table>
                <p className="mt-3 text-sm text-tinta-2">Retorno total soma valorização, vendas e proventos, sobre tudo que foi comprado do ativo. O preço médio inclui os custos da operação.</p>
              </Section>
            )}
            {p.closed.length > 0 && (
              <Section title="Posições encerradas">
                <Table label="Posições encerradas" head={[{ label: "Ativo" }, { label: "Resultado das vendas", right: true }, { label: "Proventos", right: true }]}>
                  {p.closed.map((c) => <tr key={c.ticker}><td><Link to="/movimentacoes" search={{ ativo: c.ticker }} className="elo font-semibold">{c.ticker}</Link></td><td className="text-right"><Delta value={c.realized}>{signedMoney(c.realized)}</Delta></td><td className="text-right">{money(c.income)}</td></tr>)}
                </Table>
              </Section>
            )}
            {p.concentration && <Section title="Concentração"><Facts items={[{ label: "Maior ativo", value: percent(p.concentration.largest) }, { label: "Cinco maiores", value: percent(p.concentration.top5) }, { label: "Equivale a", value: `${number(p.concentration.effective_assets, 1)} ativos`, note: "de mesmo peso" }]} /></Section>}
          </>
        )
      }}</Load>
    </>
  )
}
