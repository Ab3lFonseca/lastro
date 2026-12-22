import { useMutation } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { useCallback, useState } from "react"
import { Chart, line, type Colors } from "@/components/Chart"
import { Button, ErrorMessage, Field, Input, Load, Message, NumberInput, PageHeader, Section, Select, Table, Tag } from "@/components/ui"
import { api } from "@/lib/api"
import { date, dateTime, number, parsePercent, percent, signedPercent, todayISO } from "@/lib/format"
import { useApi, useRefresh } from "@/lib/queries"
import type { BacktestResult, SavedSimulation } from "@/lib/types"

const STATUS: Record<string, string> = { queued: "Calculando", done: "Pronto", failed: "Não concluído" }
export function Backtest() {
  const refresh = useRefresh()
  const [v, setV] = useState({ start: "2020-05-04", end: todayISO(), top: "10", months: "12", cost: "0,1" })
  const [open, setOpen] = useState<number | null>(null)
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value })
  const list = useApi<SavedSimulation[]>("/simulations?kind=backtest", { refetchInterval: (d) => (d?.some((x) => x.status === "queued") ? 3000 : false) })
  const run = useMutation({ mutationFn: () => api<{ id: number }>("/backtests", { body: { start: v.start, end: v.end, top: Number(v.top), months: Number(v.months), cost: parsePercent(v.cost) } }), onSuccess: async (r) => { setOpen(r.id); await refresh() } })
  return (
    <>
      <PageHeader title="Teste histórico" lead="Simula ter comprado as ações de maior nota no passado, usando em cada data só os balanços que já haviam sido entregues à CVM." />
      <Section title="Configuração">
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); run.mutate() }}>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <Field label="Início"><Input type="date" required min="2018-01-01" value={v.start} onChange={set("start")} /></Field>
            <Field label="Fim"><Input type="date" required max={todayISO()} value={v.end} onChange={set("end")} /></Field>
            <Field label="Quantidade de ações"><NumberInput type="number" min={1} max={30} value={v.top} onChange={set("top")} /></Field>
            <Field label="Trocar a carteira a cada"><Select value={v.months} onChange={set("months")}><option value="3">3 meses</option><option value="6">6 meses</option><option value="12">12 meses</option></Select></Field>
            <Field label="Custo por troca"><NumberInput unit="%" value={v.cost} onChange={set("cost")} /></Field>
          </div>
          <p className="text-sm text-tinta-2">Precisa dos arquivos anuais COTAHIST da B3, desde o ano anterior ao início. <Link to="/importar" className="elo">Importar arquivos</Link></p>
          <ErrorMessage error={run.error} />
          <Button type="submit" variant="primary" busy={run.isPending}>Executar teste</Button>
        </form>
      </Section>
      {open !== null && <Outcome id={open} />}
      <Section title="Testes executados">
        <Load query={list}>{(rows) => rows.length === 0 ? <p className="text-tinta-2">Nenhum ainda.</p> : <ul className="divide-y divide-grade">{rows.map((r) => <li key={r.id} className="flex flex-wrap items-baseline justify-between gap-3 py-2.5"><span><button type="button" className="elo text-left" onClick={() => setOpen(r.id)}>{r.name}</button> <span className="text-sm text-tinta-2">{dateTime(r.created_at)}</span></span><Tag tone={r.status === "done" ? "good" : r.status === "failed" ? "bad" : "info"}>{STATUS[r.status]}</Tag></li>)}</ul>}</Load>
      </Section>
    </>
  )
}
function Outcome({ id }: { id: number }) {
  const query = useApi<{ name: string; status: string; result: BacktestResult }>(`/simulations/${id}`, { refetchInterval: (d) => (!d || d.status === "queued" ? 2500 : false) })
  const r = query.data?.status === "done" ? query.data.result : null
  const option = useCallback((c: Colors) => ({
    legend: {}, xAxis: { type: "category", data: r?.dates.map(date), boundaryGap: false }, yAxis: { type: "value", scale: true, axisLabel: { color: c.tinta2, formatter: (v: number) => number(v * 100, 0) } },
    tooltip: { valueFormatter: (v: unknown) => (v == null ? "sem dado" : number((v as number) * 100, 1)) }, series: [line("Estratégia", r?.strategy ?? [], c.s1), line("BOVA11", r?.benchmark ?? [], c.s4)],
  }), [r])
  return (
    <Section title={query.data?.name ?? "Resultado"}>
      <Load query={query}>{(d) => {
        if (d.status === "queued") return <p role="status" className="text-tinta-2">Calculando. Leva de segundos a alguns minutos, conforme o período.</p>
        if (d.status === "failed") return <Message tone="warn" title="O teste não foi concluído.">{d.result.error}</Message>
        const m = d.result.metrics
        const rows: [string, keyof typeof m.strategy][] = [["Retorno total", "total"], ["Retorno anual", "annual"], ["Volatilidade anual", "volatility"], ["Maior queda", "drawdown"]]
        return (
          <div className="space-y-6">
            <Message tone="warn" title="Leia antes de tirar conclusões"><ul className="list-disc pl-5">{d.result.limitations.map((l) => <li key={l}>{l}</li>)}</ul></Message>
            <Chart label="Evolução de 100 aplicados" option={option} table={{ head: ["Data", "Estratégia", "BOVA11"], rows: d.result.dates.map((x, i) => [date(x), number((d.result.strategy[i] ?? 0) * 100, 1), d.result.benchmark[i] == null ? "sem dado" : number(d.result.benchmark[i]! * 100, 1)]).reverse() }} note="Evolução de 100 aplicados no início, já com o custo das trocas." />
            <Table label="Medidas" head={[{ label: "" }, { label: "Estratégia", right: true }, { label: "BOVA11", right: true }]}>{rows.map(([l, k]) => <tr key={k}><th scope="row" className="font-normal">{l}</th><td className="text-right">{signedPercent(m.strategy[k])}</td><td className="text-right">{signedPercent(m.benchmark[k])}</td></tr>)}</Table>
            {d.result.warnings.length > 0 && <Message tone="warn" title="Preços suspeitos"><ul className="list-disc pl-5">{d.result.warnings.map((w) => <li key={w}>{w}</li>)}</ul></Message>}
            {d.result.lost_quotes.length > 0 && <Message title="Ações que deixaram de ter cotação"><p>Saíram pelo último preço conhecido: {d.result.lost_quotes.map((l) => `${l.ticker} (${date(l.last_price)})`).join(", ")}.</p></Message>}
            <Table label="Trocas da carteira" head={[{ label: "Decisão" }, { label: "Execução" }, { label: "Ativos escolhidos" }, { label: "Avaliados", right: true }, { label: "Giro", right: true }]}>{d.result.rebalances.map((x) => <tr key={x.decided_on}><td className="whitespace-nowrap">{date(x.decided_on)}</td><td className="whitespace-nowrap">{date(x.executed_on)}</td><td>{x.selected.join(", ")}</td><td className="text-right">{x.universe}</td><td className="text-right">{percent(x.turnover, 0)}</td></tr>)}</Table>
          </div>
        )
      }}</Load>
    </Section>
  )
}
