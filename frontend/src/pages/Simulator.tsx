import { useMutation, useQuery } from "@tanstack/react-query"
import { useCallback, useEffect, useState } from "react"
import { Chart, line, type Colors } from "@/components/Chart"
import { Button, Checkbox, ErrorMessage, Explain, Field, Input, Load, Message, NumberInput, PageHeader, Section, Skeleton, Table } from "@/components/ui"
import { api } from "@/lib/api"
import { compactMoney, dateTime, money, parseDecimal, parsePercent, percentInput, toInput, type Num } from "@/lib/format"
import { authOptions, useApi, useRefresh } from "@/lib/queries"
import type { SavedSimulation, Scenario, ScenarioName, SimulationParams, SimulationResult } from "@/lib/types"

const NAMES: Record<ScenarioName, string> = { conservative: "Conservador", base: "Base", optimistic: "Otimista" }
const ORDER = ["conservative", "base", "optimistic"] as const
const RATES: { key: keyof Scenario; label: string; why: string }[] = [
  { key: "price_return", label: "Valorização ao ano", why: "Quanto os preços sobem por ano, sem contar proventos. Ponto de partida: a inflação, com folga ou perda conforme o cenário." },
  { key: "income_yield", label: "Rendimento inicial", why: "Proventos de um ano divididos pelo preço, no começo." },
  { key: "long_run_yield", label: "Rendimento de longo prazo", why: "Para onde o rendimento caminha ao longo dos anos de convergência. Projetar para sempre o rendimento de hoje superestima a renda." },
  { key: "inflation", label: "Inflação ao ano", why: "Traz os valores futuros para o poder de compra de hoje." },
]
type Defaults = { initial: Num; inflation_basis: string; yield_basis: string; scenarios: Record<ScenarioName, Scenario> }
type Form = { initial: string; monthly: string; growth: string; years: string; convergence: string; reinvest: boolean; tax: string; trade: string; annual: string; target: string; scenarios: Record<ScenarioName, Record<keyof Scenario, string>> }

const fromScenarios = (s: Partial<Record<ScenarioName, Scenario>>, base: Record<ScenarioName, Scenario>) =>
  Object.fromEntries(ORDER.map((n) => [n, Object.fromEntries(RATES.map((r) => [r.key, percentInput((s[n] ?? base[n])[r.key])]))])) as Form["scenarios"]

export function Simulator() {
  const defaults = useApi<Defaults>("/simulations/defaults")
  const auth = useQuery(authOptions)
  return (
    <>
      <PageHeader title="Renda passiva" lead="Projeta patrimônio e proventos em três cenários. São contas sobre hipóteses que você controla, não previsão." />
      <Load query={defaults} skeleton={<Skeleton className="h-96" />}>{(d) => <Body d={d} budget={auth.data?.settings?.monthly_budget} goal={auth.data?.settings?.income_goal} />}</Load>
    </>
  )
}
function Body({ d, budget, goal }: { d: Defaults; budget: Num; goal: Num }) {
  const refresh = useRefresh()
  const [f, setF] = useState<Form>(() => ({
    initial: toInput(d.initial), monthly: toInput(budget ?? 1000), growth: "0", years: "20", convergence: "5", reinvest: true, tax: "10", trade: "0,03", annual: "0", target: toInput(goal ?? null), scenarios: fromScenarios({}, d.scenarios),
  }))
  const set = (k: keyof Form) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value })
  const params = (): SimulationParams => {
    const pct = (v: string) => { const p = parsePercent(v || "0"); if (p === null) throw new Error(`"${v}" não é um percentual válido.`); return p }
    const dec = (v: string) => { const p = parseDecimal(v || "0"); if (p === null) throw new Error(`"${v}" não é um valor válido.`); return p }
    return {
      initial: dec(f.initial), monthly: dec(f.monthly), contribution_growth: pct(f.growth), years: Number(f.years), convergence_years: Number(f.convergence), reinvest: f.reinvest,
      income_tax: pct(f.tax), trade_cost: pct(f.trade), annual_cost: pct(f.annual), target_income: f.target ? dec(f.target) : null,
      scenarios: Object.fromEntries(ORDER.map((n) => [n, Object.fromEntries(RATES.map((r) => [r.key, pct(f.scenarios[n][r.key])]))])) as Record<ScenarioName, Scenario>,
    }
  }
  const run = useMutation({ mutationFn: async () => { const p = params(); return { p, r: await api<SimulationResult>("/simulations/run", { body: p }) } } })
  const { mutate } = run
  useEffect(() => { mutate() }, [mutate])
  const saved = useApi<SavedSimulation<SimulationParams>[]>("/simulations?kind=income")
  const [name, setName] = useState("")
  const save = useMutation({ mutationFn: async () => api("/simulations", { body: { name, params: params() } }), onSuccess: async () => { setName(""); await refresh() } })
  const remove = useMutation({ mutationFn: (id: number) => api(`/simulations/${id}`, { method: "DELETE" }), onSuccess: refresh })
  const load = (p: SimulationParams) => {
    setF({ initial: toInput(p.initial), monthly: toInput(p.monthly), growth: percentInput(p.contribution_growth), years: String(p.years), convergence: String(p.convergence_years), reinvest: p.reinvest, tax: percentInput(p.income_tax), trade: percentInput(p.trade_cost), annual: percentInput(p.annual_cost), target: toInput(p.target_income), scenarios: fromScenarios(p.scenarios, d.scenarios) })
    window.scrollTo({ top: 0 })
  }
  return (
    <>
      <Section title="Premissas">
        <form className="space-y-5" onSubmit={(e) => { e.preventDefault(); run.mutate() }}>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Patrimônio inicial"><NumberInput value={f.initial} onChange={set("initial")} /></Field>
            <Field label="Aporte mensal"><NumberInput value={f.monthly} onChange={set("monthly")} /></Field>
            <Field label="Aumento do aporte ao ano"><NumberInput unit="%" value={f.growth} onChange={set("growth")} /></Field>
            <Field label="Prazo"><NumberInput unit="anos" type="number" min={1} max={60} required value={f.years} onChange={set("years")} /></Field>
            <Field label="Meta de renda mensal" hint="Em dinheiro de hoje."><NumberInput value={f.target} onChange={set("target")} /></Field>
            <Field label="Imposto sobre proventos" hint="Média da carteira. FII é isento; JCP paga 17,5%."><NumberInput unit="%" value={f.tax} onChange={set("tax")} /></Field>
            <Field label="Custo por compra"><NumberInput unit="%" value={f.trade} onChange={set("trade")} /></Field>
            <Field label="Custo anual" hint="Sobre o patrimônio."><NumberInput unit="%" value={f.annual} onChange={set("annual")} /></Field>
          </div>
          <Table label="Premissas por cenário" head={[{ label: "Hipótese" }, ...ORDER.map((n) => ({ label: NAMES[n] }))]}>
            {RATES.map((r) => <tr key={r.key}><th scope="row" className="min-w-44 font-normal">{r.label} <Explain label={r.label.toLowerCase()}>{r.why}</Explain></th>{ORDER.map((n) => <td key={n} className="min-w-28"><NumberInput unit="%" aria-label={`${r.label}, cenário ${NAMES[n].toLowerCase()}`} value={f.scenarios[n][r.key]} onChange={(e) => setF({ ...f, scenarios: { ...f.scenarios, [n]: { ...f.scenarios[n], [r.key]: e.target.value } } })} /></td>)}</tr>)}
          </Table>
          <div className="flex flex-wrap items-end gap-x-8 gap-y-3"><Checkbox label="Reinvestir os proventos" checked={f.reinvest} onChange={set("reinvest")} /><Field label="Anos até o rendimento de longo prazo"><NumberInput type="number" min={0} max={60} value={f.convergence} onChange={set("convergence")} /></Field></div>
          <p className="text-sm text-tinta-2">Inflação de partida: {d.inflation_basis} Rendimento de partida: {d.yield_basis} A valorização acompanha a inflação, 2 pontos abaixo no conservador e 2 acima no otimista.</p>
          <ErrorMessage error={run.error} />
          <Button type="submit" variant="primary" busy={run.isPending}>Recalcular</Button>
        </form>
      </Section>
      {run.data && <Results r={run.data.r} p={run.data.p} />}
      <Section title="Simulações salvas">
        <form className="mb-4 flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); save.mutate() }}><Field label="Salvar as premissas atuais como"><Input required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} placeholder="Ex.: Aposentadoria aos 60" /></Field><Button type="submit" busy={save.isPending}>Salvar</Button></form>
        <ErrorMessage error={save.error} />
        {saved.data?.length ? <ul className="divide-y divide-grade">{saved.data.map((s) => <li key={s.id} className="flex flex-wrap items-baseline justify-between gap-3 py-2.5"><span>{s.name} <span className="text-sm text-tinta-2">{dateTime(s.created_at)}</span></span><span className="flex gap-4"><button type="button" className="elo" onClick={() => load(s.params)}>Carregar</button><button type="button" className="elo" onClick={() => remove.mutate(s.id)}>Excluir</button></span></li>)}</ul> : <p className="text-tinta-2">Nenhuma ainda.</p>}
      </Section>
    </>
  )
}
/** Próximo valor redondo, para a escala não terminar em número quebrado. */
const roundUp = (v: number) => { const step = 10 ** Math.floor(Math.log10(v)) / 2; return Math.ceil(v / step) * step }
function projection(r: SimulationResult, key: "income_month_real" | "value_real", target: number | null, c: Colors) {
  const color = { conservative: c.s2, base: c.s1, optimistic: c.s3 }
  const goalLine = target && { markLine: { silent: true, symbol: "none", lineStyle: { color: c.tinta2, width: 1.5, type: [6, 4] }, label: { position: "insideStartTop", color: c.tinta2, formatter: `Meta ${compactMoney(target)}` }, data: [{ yAxis: target }] } }
  return {
    legend: {}, xAxis: { type: "category", data: r.base!.points.map((x) => `Ano ${x.year}`), boundaryGap: false },
    yAxis: { type: "value", axisLabel: { color: c.tinta2, formatter: (v: number) => compactMoney(v) }, max: target ? (v: { max: number }) => roundUp(Math.max(v.max, target * 1.05)) : undefined },
    tooltip: { valueFormatter: (v: unknown) => money(v as number) },
    series: ORDER.map((n) => line(NAMES[n], r[n]!.points.map((x) => Number(x[key])), color[n], n === "base" && goalLine ? goalLine : {})),
  }
}
function Results({ r, p }: { r: SimulationResult; p: SimulationParams }) {
  const goal = p.target_income ? Number(p.target_income) : null
  const income = useCallback((c: Colors) => projection(r, "income_month_real", goal, c), [r, goal])
  const value = useCallback((c: Colors) => projection(r, "value_real", null, c), [r])
  const reach = (m: number | null | undefined) => (m == null ? `não alcança em ${p.years} anos` : m === 0 ? "já alcançada" : `em ${Math.floor(m / 12)} anos${m % 12 ? ` e ${m % 12} ${m % 12 === 1 ? "mês" : "meses"}` : ""}`)
  return (
    <>
      <Section title={`Em ${p.years} anos, em dinheiro de hoje`}>
        <Table label="Resultado por cenário" head={[{ label: "" }, ...ORDER.map((n) => ({ label: NAMES[n], right: true }))]}>
          <tr><th scope="row" className="font-normal">Renda mensal líquida</th>{ORDER.map((n) => <td key={n} className="text-right text-lg font-semibold whitespace-nowrap">{money(r[n]!.points.at(-1)!.income_month_real, 0)}</td>)}</tr>
          <tr><th scope="row" className="font-normal">Patrimônio</th>{ORDER.map((n) => <td key={n} className="text-right whitespace-nowrap">{money(r[n]!.points.at(-1)!.value_real, 0)}</td>)}</tr>
          <tr><th scope="row" className="font-normal">Patrimônio sem descontar a inflação</th>{ORDER.map((n) => <td key={n} className="text-right whitespace-nowrap text-tinta-2">{money(r[n]!.points.at(-1)!.value, 0)}</td>)}</tr>
          <tr><th scope="row" className="font-normal">Total aportado, sem descontar a inflação</th>{ORDER.map((n) => <td key={n} className="text-right whitespace-nowrap text-tinta-2">{money(r[n]!.points.at(-1)!.invested, 0)}</td>)}</tr>
          {goal && <tr><th scope="row" className="font-normal">Meta de {money(goal, 0)} por mês</th>{ORDER.map((n) => <td key={n} className="text-right">{reach(r[n]!.target_month)}</td>)}</tr>}
        </Table>
        <div className="mt-4"><Message>Três cenários não cobrem tudo que pode acontecer. Quedas longas, cortes de proventos e mudanças de imposto podem levar a um resultado pior que o conservador.</Message></div>
      </Section>
      <Section title="Renda mensal"><Chart label="Renda mensal líquida projetada" option={income} table={{ head: ["Ano", ...ORDER.map((n) => NAMES[n])], rows: r.base!.points.map((x, i) => [x.year, ...ORDER.map((n) => money(r[n]!.points[i]!.income_month_real))]) }} note="Valores em dinheiro de hoje, já sem o imposto informado." /></Section>
      <Section title="Patrimônio"><Chart label="Patrimônio projetado" option={value} table={{ head: ["Ano", ...ORDER.map((n) => NAMES[n])], rows: r.base!.points.map((x, i) => [x.year, ...ORDER.map((n) => money(r[n]!.points[i]!.value_real))]) }} note="Valores em dinheiro de hoje." /></Section>
    </>
  )
}
