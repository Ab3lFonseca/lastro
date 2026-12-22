import { useMutation } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { Star } from "lucide-react"
import { useCallback, useState } from "react"
import { bar, Chart, line, type Colors } from "@/components/Chart"
import { Price } from "@/components/Quote"
import { DraftGauge } from "@/components/Score"
import { Button, buttonClass, Dialog, Empty, ErrorMessage, Explain, Facts, Field, Input, LevelTag, Load, Message, NumberInput, Section, Select, Skeleton, Table } from "@/components/ui"
import { api } from "@/lib/api"
import { compactMoney, date, indicator, money, number, parseDecimal, percent, todayISO } from "@/lib/format"
import { useApi, useRefresh } from "@/lib/queries"
import { KIND_LABEL, type Analysis, type Asset, type Dimension, type Fundamentals } from "@/lib/types"
import { assetRoute } from "@/router"

export function AssetPage() {
  const { ticker } = assetRoute.useParams()
  const query = useApi<Asset>(`/assets/${ticker}`)
  return <Load query={query} skeleton={<div className="space-y-4"><Skeleton className="h-16 w-2/3" /><Skeleton className="h-56" /><Skeleton className="h-56" /></div>}>{(a) => <Details key={a.ticker} a={a} />}</Load>
}

function Details({ a }: { a: Asset }) {
  const refresh = useRefresh()
  const [dialog, setDialog] = useState<"price" | "event" | "edit" | null>(null)
  const watch = useMutation({ mutationFn: () => api(`/watch/${a.ticker}`, { method: a.watched ? "DELETE" : "PUT" }), onSuccess: refresh })
  return (
    <>
      <header className="mb-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <h1 className="text-[1.75rem]">{a.ticker} <span className="font-normal text-tinta-2" style={{ fontStretch: "100%" }}>{a.name}</span></h1>
            <p className="mt-1 text-tinta-2">{KIND_LABEL[a.kind]}, {a.sector_label}{a.cvm_sector && ` (na CVM: ${a.cvm_sector})`}{a.unit && `. Cada unit reúne ${a.unit.on} ON e ${a.unit.pn} PN`}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button aria-pressed={a.watched} busy={watch.isPending} onClick={() => watch.mutate()}><Star aria-hidden className="size-4.5" fill={a.watched ? "currentColor" : "none"} />{a.watched ? "Acompanhando" : "Acompanhar"}</Button>
            <Link to="/movimentacoes" search={{ nova: true, ativo: a.ticker }} className={buttonClass()}>Registrar operação</Link>
          </div>
        </div>
        <div className="mt-4"><Price quote={a.quote} long /></div>
        <div className="mt-2 flex flex-wrap gap-x-4"><button type="button" className="elo min-h-8" onClick={() => setDialog("price")}>Informar preço</button><button type="button" className="elo min-h-8" onClick={() => setDialog("event")}>Eventos de preço</button>{a.source === "usuário" && <button type="button" className="elo min-h-8" onClick={() => setDialog("edit")}>Corrigir cadastro</button>}</div>
        <ErrorMessage error={watch.error} />
      </header>
      {a.position && <Section title="Na sua carteira"><Facts items={[{ label: "Quantidade", value: number(a.position.quantity, 8) }, { label: "Preço médio", value: money(a.position.average) }, { label: "Proventos recebidos", value: money(a.position.income) }]} /></Section>}
      {a.analysis ? <AnalysisView a={a.analysis} /> : (
        <Section title="Análise"><Empty title="Sem análise para este ativo.">{["ETF", "BDR", "OTHER"].includes(a.kind) ? "A metodologia cobre ações, units e fundos imobiliários. ETFs e BDRs não entregam os balanços que ela usa." : "Faltam balanços recentes na CVM para calcular os indicadores."}</Empty></Section>
      )}
      <PriceHistory ticker={a.ticker} />
      <Evolution ticker={a.ticker} />
      {a.notices.length > 0 && <Section title="Comunicados"><ul className="divide-y divide-grade">{a.notices.map((n, i) => <li key={i} className="py-2 first:pt-0 last:pb-0"><span className="text-tinta-2">{date(n.date)}</span> {n.link ? <a href={n.link} target="_blank" rel="noreferrer" className="elo">{n.subject || n.category}</a> : n.subject || n.category}<span className="block text-sm text-tinta-2">{n.category}</span></li>)}</ul></Section>}
      {a.filings.length > 0 && <Section title="Balanços usados"><Table label="Balanços" head={[{ label: "Documento" }, { label: "Data-base" }, { label: "Versão", right: true }, { label: "Recebido pela CVM" }]}>{a.filings.map((f, i) => <tr key={i}><td>{f.link ? <a className="elo" href={f.link} target="_blank" rel="noreferrer">{f.doc}</a> : f.doc}</td><td>{date(f.ref_date)}</td><td className="text-right">{f.version}</td><td>{date(f.received_at)}</td></tr>)}</Table></Section>}
      <Dialog open={dialog === "price"} onClose={() => setDialog(null)} title={`Informar preço de ${a.ticker}`}><PriceForm ticker={a.ticker} onDone={() => setDialog(null)} /></Dialog>
      <Dialog open={dialog === "event"} onClose={() => setDialog(null)} title={`Eventos de preço de ${a.ticker}`}><EventForm a={a} /></Dialog>
      <Dialog open={dialog === "edit"} onClose={() => setDialog(null)} title={`Cadastro de ${a.ticker}`}><EditForm a={a} onDone={() => setDialog(null)} /></Dialog>
    </>
  )
}

function AnalysisView({ a }: { a: Analysis }) {
  const by = new Map(a.indicators.map((i) => [i.code, i]))
  const score = a.score ?? a.partial_score
  return (
    <>
      <Section title={a.score === null && a.partial_score !== null ? "Nota parcial" : "Nota"} aside={<span className="text-sm text-tinta-2">Calculada em {date(a.as_of)}, <Link to="/metodologia" className="elo">metodologia {a.methodology}</Link></span>}>
        {score === null ? <Message tone="warn">Os dados cobrem menos da metade dos critérios; uma nota seria enganosa. Os indicadores disponíveis estão abaixo.</Message> : (
          <div className="grid items-end gap-4 sm:grid-cols-[auto_1fr]">
            <p className="num text-6xl leading-none font-semibold">{number(score, 0)}<span className="text-lg font-normal text-tinta-2"> de 100</span></p>
            <div><DraftGauge score={score} /><p className="mt-2 text-sm text-tinta-2">{a.score === null ? "Só fundamentos: sem preço recente, valuation, risco e liquidez ficam de fora." : a.disclaimer}</p></div>
          </div>
        )}
        <dl className="mt-6 grid gap-5 border-t pt-5 md:grid-cols-3">
          <Aspect title="Risco financeiro" tag={<LevelTag about="risco" level={a.financial_risk.level} />} lines={a.financial_risk.reasons} empty="Nenhum critério de alerta foi atingido." note={a.financial_risk.note} />
          <Aspect title="Qualidade dos dados" tag={<LevelTag about="qualidade" level={a.data_quality.level} />} lines={a.data_quality.issues} empty="Sem pendências." note={`${percent(a.data_quality.coverage, 0)} dos critérios têm dado.`} />
          <Aspect title="Confiança na metodologia" tag={<LevelTag about="qualidade" level={a.method_confidence.level} />} lines={a.method_confidence.limits} empty="O modelo se aplica bem a este tipo de ativo." />
        </dl>
      </Section>
      {a.dividend_flags.length > 0 && <Section title="Sinais de risco nos proventos" bare><div className="space-y-2">{a.dividend_flags.map((f) => <Message key={f.code} tone={f.level === "alto" ? "bad" : "warn"}>{f.text}</Message>)}</div></Section>}
      <Section title="De onde vem a nota"><Breakdown dimensions={a.dimensions} label={(c) => by.get(c)?.label ?? c} /></Section>
      <Section title="Indicadores">
        <Table label="Indicadores" head={[{ label: "Indicador" }, { label: "Valor", right: true }, { label: "Origem" }]}>
          {a.indicators.map((i) => (
            <tr key={i.code}>
              <td>{i.label} <Explain label={i.label}><p>{i.explanation}</p><p className="mt-2 text-tinta-2">Cálculo: {i.formula}</p></Explain></td>
              <td className="text-right whitespace-nowrap">{i.value !== null ? <strong>{indicator(i.value, i.unit)}</strong> : <span className="text-tinta-2">{i.status === "not_applicable" ? "não se aplica" : i.status === "undefined" ? "indefinido" : "sem dado"}</span>}</td>
              <td className="text-sm text-tinta-2">{i.note && <span className="block text-tinta">{i.note}</span>}{i.source}</td>
            </tr>
          ))}
        </Table>
      </Section>
      <Section title="Riscos próprios do setor" aside={<span className="text-sm text-tinta-2">Texto geral do setor, não calculado</span>}>
        <dl className="grid gap-4 sm:grid-cols-2">{Object.entries(a.financial_risk.qualitative).map(([k, v]) => <div key={k}><dt className="font-semibold first-letter:uppercase">{k}</dt><dd className="text-tinta-2">{v}</dd></div>)}</dl>
      </Section>
    </>
  )
}
function Aspect({ title, tag, lines, empty, note }: { title: string; tag: React.ReactNode; lines: string[]; empty: string; note?: string }) {
  return <div><dt className="flex items-baseline gap-2 font-semibold">{title} {tag}</dt><dd className="mt-1 text-tinta-2">{lines.length ? <ul className="list-disc space-y-0.5 pl-4">{lines.map((l) => <li key={l}>{l}</li>)}</ul> : empty}{note && <p className="mt-1 text-sm">{note}</p>}</dd></div>
}
/** Cada critério mostra quantos dos seus pontos possíveis entregou; a soma das contribuições é a nota. */
function Breakdown({ dimensions, label }: { dimensions: Dimension[]; label: (code: string) => string }) {
  return (
    <div>
      {dimensions.map((d) => (
        <details key={d.code} className="border-b border-grade py-3 first:pt-0 last:border-0 last:pb-0">
          <summary className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 sm:grid-cols-[15rem_1fr_9rem]">
            <span className="font-medium">{d.label}</span>
            <span className="max-sm:order-3 max-sm:col-span-2">{d.score !== null && <DraftGauge score={d.score} size="sm" />}</span>
            <span className="num text-right text-tinta-2">{d.score === null ? "sem dado" : <><strong className="text-tinta">+{number((d.score * d.effective_weight), 1, 1)}</strong> de {number(d.effective_weight * 100, 1)}</>}</span>
          </summary>
          <Table label={d.label} className="mt-2" head={[{ label: "Critério" }, { label: "Pontos (0 a 100)", right: true }, { label: "Peso na dimensão", right: true }, { label: "Contribuição", right: true }]}>
            {d.lines.map((l) => <tr key={l.code}><td>{label(l.code)}</td><td className="text-right">{l.points === null ? "sem dado" : number(l.points, 0)}</td><td className="text-right">{l.points === null ? "0%" : percent(l.share, 0)}</td><td className="text-right">{l.points === null ? "" : `+${number(l.contribution, 2, 2)}`}</td></tr>)}
          </Table>
        </details>
      ))}
      <p className="mt-3 text-sm text-tinta-2">Abra uma dimensão para ver os critérios. Quando falta um dado, o peso dele se redistribui entre os demais, e a qualidade dos dados cai.</p>
    </div>
  )
}

function PriceHistory({ ticker }: { ticker: string }) {
  const query = useApi<{ dates: string[]; close: number[] }>(`/assets/${ticker}/prices`)
  const d = query.data
  const option = useCallback((c: Colors) => ({
    xAxis: { type: "category", data: d?.dates.map(date), boundaryGap: false }, yAxis: { type: "value", scale: true, axisLabel: { color: c.tinta2, formatter: (v: number) => number(v) } },
    tooltip: { valueFormatter: (v: unknown) => money(v as number) }, series: [line("Fechamento", d?.close ?? [], c.s1)],
  }), [d])
  return (
    <Section title="Preço">
      <Load query={query}>{(p) => p.dates.length < 2 ? <p className="text-tinta-2">Sem histórico de preços. <Link to="/fontes" className="elo">Veja como carregar o histórico da B3</Link>.</p> :
        <Chart label={`Fechamento de ${ticker}`} option={option} height={260} table={{ head: ["Data", "Fechamento"], rows: p.dates.map((x, i) => [date(x), money(p.close[i])]).reverse() }} note={`De ${date(p.dates[0])} a ${date(p.dates.at(-1))}. Ajustado por desdobramentos e grupamentos, não por proventos.`} />}</Load>
    </Section>
  )
}
function Evolution({ ticker }: { ticker: string }) {
  const query = useApi<Fundamentals>(`/assets/${ticker}/fundamentals`)
  const f = query.data
  const results = useCallback((c: Colors) => {
    if (f?.type !== "company") return {}
    const n = (v: unknown) => (v === null ? null : Number(v))
    return {
      legend: {}, xAxis: { type: "category", data: f.rows.map((r) => String(r.year)) }, yAxis: { type: "value", axisLabel: { color: c.tinta2, formatter: (v: number) => compactMoney(v) } },
      tooltip: { valueFormatter: (v: unknown) => compactMoney(v as number) },
      series: [bar("Lucro líquido", f.rows.map((r) => n(r.net_income)), c.s1, { barGap: "8%" }), bar("Caixa operacional", f.rows.map((r) => n(r.operating_cash_flow)), c.s2), bar("Proventos pagos", f.rows.map((r) => n(r.dividends)), c.s3)],
    }
  }, [f])
  const fund = useCallback((c: Colors) => f?.type !== "fund" ? {} : {
    xAxis: { type: "category", data: f.rows.map((r) => r.date.slice(0, 7).split("-").reverse().join("/")) }, yAxis: { type: "value", axisLabel: { color: c.tinta2, formatter: (v: number) => percent(v) } },
    tooltip: { valueFormatter: (v: unknown) => percent(v as number, 2) }, series: [bar("Rendimento no mês", f.rows.map((r) => (r.yield === null ? null : Number(r.yield))), c.s1)],
  }, [f])
  return (
    <Load query={query} skeleton={<Skeleton className="mb-8 h-64" />}>{(d) => {
      if (!d.rows.length) return null
      if (d.type === "fund")
        return <Section title="Rendimento mensal informado à CVM"><Chart label={`Rendimento mensal de ${ticker}`} option={fund} height={240} table={{ head: ["Mês", "Rendimento", "Valor patrimonial da cota", "Cotistas"], rows: d.rows.map((r) => [date(r.date), percent(r.yield, 2), money(r.nav_per_share), number(r.holders, 0)]).reverse() }} note="Rendimento sobre o valor patrimonial da cota, como informado pelo administrador." /></Section>
      return <Section title="Resultado por ano"><Chart label={`Resultado anual de ${ticker}`} option={results} height={280} table={{ head: ["Ano", "Receita", "Lucro líquido", "Caixa operacional", "Proventos pagos", "Patrimônio"], rows: d.rows.map((r) => [r.year, compactMoney(r.revenue), compactMoney(r.net_income), compactMoney(r.operating_cash_flow), compactMoney(r.dividends), compactMoney(r.equity)]).reverse() }} note="Demonstrações anuais entregues à CVM." /></Section>
    }}</Load>
  )
}

function PriceForm({ ticker, onDone }: { ticker: string; onDone: () => void }) {
  const refresh = useRefresh()
  const [day, setDay] = useState(todayISO())
  const [price, setPrice] = useState("")
  const value = parseDecimal(price)
  const save = useMutation({ mutationFn: () => api(`/assets/${ticker}/price`, { body: { date: day, price: value } }), onSuccess: async () => { await refresh(); onDone() } })
  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (value) save.mutate() }}>
      <p className="text-tinta-2">Para ativos sem cotação automática. O preço fica marcado como informado por você; um preço da B3 ou da brapi na mesma data tem prioridade.</p>
      <div className="grid gap-4 sm:grid-cols-2"><Field label="Data"><Input type="date" required max={todayISO()} value={day} onChange={(e) => setDay(e.target.value)} /></Field><Field label="Preço de fechamento" error={price && !value ? "Use um valor como 12,34." : null}><NumberInput required value={price} onChange={(e) => setPrice(e.target.value)} /></Field></div>
      <ErrorMessage error={save.error} /><div className="flex justify-end"><Button type="submit" variant="primary" busy={save.isPending}>Salvar preço</Button></div>
    </form>
  )
}
function EventForm({ a }: { a: Asset }) {
  const refresh = useRefresh()
  const [day, setDay] = useState("")
  const [factor, setFactor] = useState("")
  const value = parseDecimal(factor)
  const save = useMutation({ mutationFn: () => api(`/assets/${a.ticker}/events`, { body: { ex_date: day, factor: value } }), onSuccess: async () => { setDay(""); setFactor(""); await refresh() } })
  const remove = useMutation({ mutationFn: (d: string) => api(`/assets/${a.ticker}/events/${d}`, { method: "DELETE" }), onSuccess: refresh })
  return (
    <div className="space-y-4">
      <p className="text-tinta-2">Desdobramentos e grupamentos corrigem o gráfico e as medidas de risco. Não mexem na quantidade da sua carteira: para isso, registre uma movimentação.</p>
      {a.events.length > 0 && <Table label="Eventos" head={[{ label: "Data ex" }, { label: "Fator", right: true }, { label: "Origem" }, { label: <span className="sr-only">Ações</span> }]}>{a.events.map((e) => <tr key={e.ex_date}><td>{date(e.ex_date)}</td><td className="text-right">{number(e.factor, 6)}</td><td>{e.source}</td><td className="text-right"><button type="button" className="elo" onClick={() => remove.mutate(e.ex_date)}>Remover</button></td></tr>)}</Table>}
      <form className="grid items-start gap-4 sm:grid-cols-[1fr_1fr_auto]" onSubmit={(e) => { e.preventDefault(); if (value) save.mutate() }}>
        <Field label="Data ex"><Input type="date" required value={day} onChange={(e) => setDay(e.target.value)} /></Field>
        <Field label="Fator" hint="1 para 10: 10. Grupamento 10 para 1: 0,1."><NumberInput required value={factor} onChange={(e) => setFactor(e.target.value)} /></Field>
        <Button type="submit" className="sm:mt-6.5" busy={save.isPending}>Adicionar</Button>
      </form>
      <ErrorMessage error={save.error ?? remove.error} />
    </div>
  )
}
function EditForm({ a, onDone }: { a: Asset; onDone: () => void }) {
  const refresh = useRefresh()
  const [kind, setKind] = useState(a.kind)
  const [name, setName] = useState(a.name)
  const save = useMutation({ mutationFn: () => api(`/assets/${a.ticker}`, { method: "PATCH", body: { kind, name } }), onSuccess: async () => { await refresh(); onDone() } })
  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
      <Field label="Tipo"><Select value={kind} onChange={(e) => setKind(e.target.value)}>{Object.entries(KIND_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select></Field>
      <Field label="Nome"><Input required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} /></Field>
      <ErrorMessage error={save.error} /><div className="flex justify-end"><Button type="submit" variant="primary" busy={save.isPending}>Salvar cadastro</Button></div>
    </form>
  )
}
