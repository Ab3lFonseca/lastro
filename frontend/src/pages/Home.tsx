import { useQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { useCallback, useMemo } from "react"
import { bar, Chart, line, type Colors } from "@/components/Chart"
import { WaterlineChart } from "@/components/Waterline"
import { Shares } from "@/components/Shares"
import { buttonClass, Delta, Empty, Explain, Facts, Load, Message, PageHeader, Section, Skeleton, Table } from "@/components/ui"
import { compactMoney, date, money, monthYear, number, percent, signedMoney, signedPercent } from "@/lib/format"
import { authOptions, useApi } from "@/lib/queries"
import { KIND_LABEL, MOVE_LABEL, SECTOR_LABEL, type History, type Income, type Notifications, type Portfolio, type Sources } from "@/lib/types"

export function Home() {
  const auth = useQuery(authOptions).data
  const portfolio = useApi<Portfolio>("/portfolio")
  const history = useApi<History>("/portfolio/history")
  const income = useApi<Income>("/portfolio/income")
  const goal = auth?.settings?.income_goal
  return (
    <>
      <PageHeader title="Painel" />
      <Load query={portfolio} skeleton={<div className="space-y-4"><Skeleton className="h-16" /><Skeleton className="h-72" /></div>}>
        {(p) => p.positions.length === 0 && p.closed.length === 0 ? <FirstSteps /> : (
          <>
            <Warnings p={p} />
            <Section title="Patrimônio" bare>
              <div className="rounded-quadro bg-face p-4 sm:p-5">
                <div className="mb-5 flex flex-wrap items-baseline gap-x-4 gap-y-1">
                  <p className="num text-4xl font-semibold">{money(p.totals.market_value)}</p>
                  {p.totals.unrealized !== null && <p><Delta value={p.totals.unrealized}>{signedMoney(p.totals.unrealized)} ({signedPercent(p.totals.unrealized_pct)})</Delta> sobre o capital aplicado</p>}
                </div>
                <Load query={history} skeleton={<Skeleton className="h-72" />}>{(h) => <WaterlineChart history={h} />}</Load>
                <div className="mt-5 border-t pt-4">
                  <Facts items={[
                    { label: "Capital aplicado", value: money(p.totals.cost) },
                    { label: "Resultado de vendas", value: <Delta value={p.totals.realized}>{signedMoney(p.totals.realized)}</Delta> },
                    { label: "Proventos em 12 meses", value: money(p.totals.income_12m), note: `${money(p.totals.income)} desde o início` },
                    { label: <>Retorno sobre o custo <Explain label="retorno sobre o custo">Proventos líquidos recebidos em 12 meses, divididos pelo custo dos ativos que você ainda tem.</Explain></>, value: percent(p.totals.yield_on_cost) },
                    { label: <>TIR anual <Explain label="TIR">Taxa interna de retorno: considera a data de cada aporte, venda e provento. Só aparece com um ano de carteira e cotação de todos os ativos, para não extrapolar um período curto.</Explain></>, value: p.totals.irr === null ? <span className="text-base font-normal text-tinta-2">{p.totals.unpriced.length ? "falta cotação" : "após 1 ano"}</span> : percent(p.totals.irr) },
                  ]} />
                </div>
              </div>
            </Section>
            <Section title="Rentabilidade comparada"><Load query={history} skeleton={<Skeleton className="h-64" />}>{(h) => <ReturnChart h={h} />}</Load></Section>
            <div className="grid gap-x-8 lg:grid-cols-[3fr_2fr]">
              <Section title="Proventos recebidos por mês"><Load query={income}>{(i) => <IncomeChart income={i} goal={goal ? Number(goal) : null} />}</Load></Section>
              <Section title="Proventos previstos" aside={<Explain label="proventos previstos">Vêm da planilha de proventos provisionados da B3. São previsão: não entram em nenhum total de rentabilidade.</Explain>}>
                <Load query={income}>{(i) => <Upcoming items={i.upcoming} />}</Load>
              </Section>
              <Section title="Distribuição por setor"><Shares items={p.allocation.sector} label={(k) => SECTOR_LABEL[k] ?? k} /></Section>
              <Section title="Distribuição por tipo">
                <Shares items={p.allocation.kind} label={(k) => KIND_LABEL[k] ?? k} />
                {p.concentration && <p className="mt-4 border-t pt-3 text-tinta-2">O maior ativo pesa {percent(p.concentration.largest, 0)}. Em concentração, sua carteira equivale a {number(p.concentration.effective_assets, 1)} ativos de mesmo peso.</p>}
              </Section>
            </div>
            <RecentNotices />
          </>
        )}
      </Load>
    </>
  )
}

function FirstSteps() {
  const sources = useApi<Sources>("/sources").data
  return (
    <div className="rounded-quadro bg-face p-5">
      <Empty title="Sua carteira ainda está vazia." action={<>
        <Link to="/importar" className={buttonClass("primary")}>Importar arquivos</Link>
        <Link to="/movimentacoes" search={{ nova: true }} className={buttonClass()}>Digitar operações</Link>
      </>}>Registre suas operações para ver patrimônio, rentabilidade e proventos.{sources && sources.coverage.analyses > 0 && <> Enquanto isso, já há <Link to="/ativos" className="elo">{number(sources.coverage.analyses)} ativos analisados</Link> para explorar.</>}</Empty>
    </div>
  )
}
function Warnings({ p }: { p: Portfolio }) {
  const { unpriced, stale, oldest_price } = p.totals
  if (!unpriced.length && !stale.length) return null
  return (
    <div className="mb-6 space-y-3">
      {unpriced.length > 0 && <Message tone="warn" title={`Sem cotação: ${unpriced.join(", ")}`}>Ficam fora do valor de mercado; no gráfico, contam pelo custo. <Link to="/fontes" className="elo">Ver como obter cotações</Link></Message>}
      {stale.length > 0 && <Message tone="warn" title={`Cotação antiga: ${stale.join(", ")}`}>O valor de mercado usa preços de até {date(oldest_price)}. <Link to="/fontes" className="elo">Atualizar</Link></Message>}
    </div>
  )
}
function ReturnChart({ h }: { h: History }) {
  const has = (k: keyof History["benchmarks"]) => h.benchmarks[k].some((v) => v !== null)
  const option = useCallback((c: Colors) => {
    const pct = (a: (string | null)[]) => a.map((v) => (v === null ? null : Number(v)))
    const shown = (["CDI", "IPCA", "BOVA11"] as const).filter(has)
    const color = { CDI: c.s2, IPCA: c.s3, BOVA11: c.s4 }
    return {
      legend: {}, xAxis: { type: "category", data: h.dates.map(date), boundaryGap: false },
      yAxis: { type: "value", axisLabel: { color: c.tinta2, formatter: (v: number) => percent(v, 0) } },
      tooltip: { valueFormatter: (v: unknown) => (v === null || v === undefined ? "sem dado" : signedPercent(v as number)) },
      series: [line("Carteira", pct(h.twr), c.s1), ...shown.map((n) => line(n, pct(h.benchmarks[n]), color[n]))],
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [h])
  const missing = (["CDI", "IPCA", "BOVA11"] as const).filter((k) => !has(k))
  if (h.dates.length < 2) return <p className="text-tinta-2">A comparação aparece a partir do segundo dia de carteira.</p>
  return <Chart label="Rentabilidade acumulada da carteira e referências" option={option} height={260}
    table={{ head: ["Data", "Carteira", "CDI", "IPCA", "BOVA11"], rows: h.dates.map((d, i) => [date(d), signedPercent(h.twr[i]), signedPercent(h.benchmarks.CDI[i]), signedPercent(h.benchmarks.IPCA[i]), signedPercent(h.benchmarks.BOVA11[i])]).reverse() }}
    note={<>Desconta o efeito dos aportes e inclui proventos. O BOVA11 reinveste os proventos dentro do fundo.{missing.length > 0 && ` Sem dado neste período: ${missing.join(", ")}.`}</>} />
}
function IncomeChart({ income, goal }: { income: Income; goal: number | null }) {
  const months = useMemo(() => {
    if (!income.months.length) return []
    const found = new Map(income.months.map((m) => [m.month, Number(m.amount)]))
    const now = new Date()
    // Meses sem provento entram como zero de verdade: nada foi recebido.
    return Array.from({ length: 24 }, (_, i) => {
      const d = new Date(now.getFullYear(), now.getMonth() - 23 + i, 1)
      const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`
      return { month: key, amount: found.get(key) ?? 0 }
    }).filter((m) => m.month >= income.months[0]!.month)
  }, [income])
  const option = useCallback((c: Colors) => ({
    xAxis: { type: "category", data: months.map((m) => monthYear(m.month)) },
    yAxis: { type: "value", axisLabel: { color: c.tinta2, formatter: (v: number) => compactMoney(v) } },
    tooltip: { valueFormatter: (v: unknown) => money(v as number) },
    series: [bar("Proventos líquidos", months.map((m) => m.amount), c.s1)],
  }), [months])
  if (!months.length) return <p className="text-tinta-2">Nenhum provento registrado ainda. Eles entram pela planilha de Movimentação da B3 ou pelo registro manual.</p>
  const average = months.slice(-12).reduce((sum, m) => sum + m.amount, 0) / 12
  return <Chart label="Proventos líquidos recebidos por mês" option={option} height={240} table={{ head: ["Mês", "Recebido"], rows: months.map((m) => [monthYear(m.month), money(m.amount)]).reverse() }} note={<>Valores líquidos de imposto retido. Média mensal em 12 meses: {money(average)}{goal ? `, ${percent(average / goal)} da sua meta de ${money(goal, 0)}` : ""}.</>} />
}
function Upcoming({ items }: { items: Income["upcoming"] }) {
  if (!items.length) return <p className="text-tinta-2">Nada anunciado na sua base. <Link to="/importar" className="elo">Importe a planilha de proventos provisionados</Link> para ver o que está a caminho.</p>
  return <Table label="Proventos previstos" head={[{ label: "Pagamento" }, { label: "Ativo" }, { label: "Líquido", right: true }]}>
    {items.slice(0, 8).map((u) => <tr key={u.id}><td className="whitespace-nowrap">{u.pay_date ? date(u.pay_date) : "a definir"}</td><td>{u.ticker}<span className="block text-sm text-tinta-2">{MOVE_LABEL[u.kind] ?? u.kind}</span></td><td className="text-right">{money(u.net_amount)}</td></tr>)}
  </Table>
}
function RecentNotices() {
  const { data } = useApi<Notifications>("/notifications?unread=true")
  if (!data?.items.length) return null
  return (
    <Section title="Avisos não lidos" aside={<Link to="/avisos" className="elo">Ver todos</Link>}>
      <ul className="divide-y divide-grade">{data.items.slice(0, 5).map((n) => <li key={n.id} className="py-2.5 first:pt-0 last:pb-0"><p className="font-medium">{n.title}</p><p className="text-tinta-2">{n.body} Referência: {date(n.reference_date)}.</p></li>)}</ul>
    </Section>
  )
}
