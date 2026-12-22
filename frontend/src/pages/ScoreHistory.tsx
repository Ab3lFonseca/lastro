import { Link } from "@tanstack/react-router"
import { useState } from "react"
import { Score } from "@/components/Score"
import { Delta, Empty, Field, LevelTag, Load, PageHeader, Select, Table } from "@/components/ui"
import { date, number } from "@/lib/format"
import { useApi } from "@/lib/queries"
import type { AnalysisRow } from "@/lib/types"

export function ScoreHistory() {
  const query = useApi<AnalysisRow[]>("/analyses")
  const [only, setOnly] = useState("")
  return (
    <>
      <PageHeader title="Histórico de notas" lead="Uma análise por semana de cada ativo da carteira ou acompanhado, nos últimos 12 meses." />
      <div className="rounded-quadro bg-face p-4 sm:p-5">
        <Load query={query}>{(rows) => {
          if (!rows.length) return <Empty title="Ainda não há histórico.">Ele começa quando você tem ativos em carteira ou marca <Link to="/ativos" className="elo">um ativo</Link> para acompanhar.</Empty>
          const tickers = [...new Set(rows.map((r) => r.ticker))].sort()
          const shown = rows.filter((r) => !only || r.ticker === only).sort((a, b) => (a.as_of < b.as_of ? 1 : a.as_of > b.as_of ? -1 : a.ticker.localeCompare(b.ticker)))
          return (
            <>
              <Field label="Ativo" className="mb-3 max-w-48"><Select value={only} onChange={(e) => setOnly(e.target.value)}><option value="">Todos</option>{tickers.map((t) => <option key={t}>{t}</option>)}</Select></Field>
              <Table label="Histórico de notas" head={[{ label: "Data" }, { label: "Ativo" }, { label: "Nota" }, { label: "Mudança", right: true }, { label: "Risco" }, { label: "Dados" }, { label: "Metodologia" }]}>
                {shown.map((r) => <tr key={r.ticker + r.as_of}><td className="whitespace-nowrap">{date(r.as_of)}</td><td><Link to="/ativos/$ticker" params={{ ticker: r.ticker }} className="elo font-semibold">{r.ticker}</Link></td><td><Score value={r.score} /></td><td className="text-right">{r.delta === null ? <span className="text-tinta-2">primeira</span> : <Delta value={r.delta}>{Number(r.delta) > 0 ? "+" : ""}{number(r.delta, 1, 1)}</Delta>}</td><td><LevelTag about="risco" level={r.risk} /></td><td><LevelTag about="qualidade" level={r.quality} /></td><td className="text-tinta-2">{r.methodology}</td></tr>)}
              </Table>
              <p className="mt-3 text-sm text-tinta-2">A mudança só compara notas da mesma versão da metodologia.</p>
            </>
          )
        }}</Load>
      </div>
    </>
  )
}
