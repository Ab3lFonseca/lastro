import { Link, useNavigate } from "@tanstack/react-router"
import { X } from "lucide-react"
import { useState } from "react"
import { Price } from "@/components/Quote"
import { DraftGauge } from "@/components/Score"
import { Button, Empty, Field, Input, LevelTag, Load, Message, PageHeader, Section, Table } from "@/components/ui"
import { indicator, number } from "@/lib/format"
import { useApi } from "@/lib/queries"
import type { Analysis, Quote } from "@/lib/types"
import { compareRoute } from "@/router"

type Item = { ticker: string; name: string; kind: string; quote: Quote; analysis: Analysis | null }
export function Compare() {
  const names = (compareRoute.useSearch().ativos ?? "").split(",").filter(Boolean)
  const navigate = useNavigate({ from: "/comparar" })
  const [text, setText] = useState("")
  const query = useApi<Item[]>(`/compare?tickers=${names.join(",")}`, { enabled: names.length > 0, keep: true })
  const set = (list: string[]) => void navigate({ search: { ativos: list.join(",") || undefined } })
  const missing = query.data && !query.isPlaceholderData ? names.filter((n) => !query.data.some((d) => d.ticker === n)) : []
  return (
    <>
      <PageHeader title="Comparar" lead="Até seis ativos lado a lado." />
      <form className="mb-5 flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); const t = text.trim().toUpperCase(); if (t && !names.includes(t)) set([...names, t].slice(-6)); setText("") }}>
        <Field label="Adicionar ativo"><Input className="w-44" value={text} onChange={(e) => setText(e.target.value.toUpperCase())} placeholder="ITUB4" /></Field><Button type="submit">Adicionar</Button>
      </form>
      {missing.length > 0 && <div className="mb-4"><Message tone="warn">Não está na base: {missing.join(", ")}.</Message></div>}
      {names.length === 0 ? <div className="rounded-quadro bg-face p-5"><Empty title="Nenhum ativo escolhido.">Digite um código acima ou marque ativos na <Link to="/ativos" className="elo">lista de ativos</Link>.</Empty></div> : <Load query={query}>{(items) => <Result items={items} onRemove={(t) => set(names.filter((n) => n !== t))} />}</Load>}
    </>
  )
}
function Result({ items, onRemove }: { items: Item[]; onRemove: (t: string) => void }) {
  const sectors = new Set(items.map((i) => i.analysis?.sector).filter(Boolean))
  const codes = [...new Map(items.flatMap((i) => i.analysis?.indicators ?? []).map((i) => [i.code, i])).values()]
  const dimensions = items.find((i) => i.analysis)?.analysis?.dimensions ?? []
  const head = [{ label: "" }, ...items.map((i) => ({ right: true, label: <span className="inline-flex items-center gap-1"><Link to="/ativos/$ticker" params={{ ticker: i.ticker }} className="elo font-semibold">{i.ticker}</Link><button type="button" aria-label={`Remover ${i.ticker}`} className="grid size-7 place-items-center rounded-controle hover:bg-sulco" onClick={() => onRemove(i.ticker)}><X className="size-4" /></button></span> }))]
  const get = (i: Item, code: string) => i.analysis?.indicators.find((x) => x.code === code)
  return (
    <>
      {sectors.size > 1 && <div className="mb-4"><Message>Estes ativos são de setores diferentes, avaliados por critérios diferentes. Compare as notas com cautela: 70 em um banco não equivale a 70 em um fundo imobiliário.</Message></div>}
      <Section title="Visão geral">
        <Table label="Visão geral" head={head}>
          <tr><th scope="row" className="font-normal">Preço</th>{items.map((i) => <td key={i.ticker} className="text-right"><Price quote={i.quote} /></td>)}</tr>
          <tr><th scope="row" className="font-normal">Setor</th>{items.map((i) => <td key={i.ticker} className="text-right">{i.analysis?.sector_label ?? ""}</td>)}</tr>
          <tr><th scope="row" className="font-semibold">Nota</th>{items.map((i) => { const s = i.analysis?.score ?? i.analysis?.partial_score; return <td key={i.ticker} className="text-right">{s == null ? "sem nota" : <span className="ml-auto block w-24"><strong className="text-lg">{number(s, 0)}</strong>{i.analysis?.score == null && <span className="text-sm text-tinta-2"> parcial</span>}<DraftGauge score={s} size="sm" /></span>}</td> })}</tr>
          {dimensions.map((d) => <tr key={d.code}><th scope="row" className="pl-3 font-normal text-tinta-2">{d.label}</th>{items.map((i) => { const v = i.analysis?.dimensions.find((x) => x.code === d.code)?.score; return <td key={i.ticker} className="text-right">{v == null ? <span className="text-tinta-2">sem dado</span> : number(v, 0)}</td> })}</tr>)}
          <tr><th scope="row" className="font-normal">Risco financeiro</th>{items.map((i) => <td key={i.ticker} className="text-right"><LevelTag about="risco" level={i.analysis?.financial_risk.level} /></td>)}</tr>
          <tr><th scope="row" className="font-normal">Qualidade dos dados</th>{items.map((i) => <td key={i.ticker} className="text-right"><LevelTag about="qualidade" level={i.analysis?.data_quality.level} /></td>)}</tr>
          <tr><th scope="row" className="font-normal">Sinais nos proventos</th>{items.map((i) => <td key={i.ticker} className="text-right">{i.analysis?.dividend_flags.length ?? ""}</td>)}</tr>
        </Table>
      </Section>
      <Section title="Indicadores">
        <Table label="Indicadores comparados" head={head}>
          {codes.map((c) => <tr key={c.code}><th scope="row" className="font-normal">{c.label}</th>{items.map((i) => { const v = get(i, c.code); return <td key={i.ticker} className="text-right whitespace-nowrap">{v?.value != null ? indicator(v.value, v.unit) : <span className="text-tinta-2">{!v || v.status === "not_applicable" ? "não se aplica" : "sem dado"}</span>}</td> })}</tr>)}
        </Table>
      </Section>
    </>
  )
}
