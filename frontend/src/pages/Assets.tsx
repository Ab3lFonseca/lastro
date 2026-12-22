import { Link, useNavigate } from "@tanstack/react-router"
import { useEffect, useState } from "react"
import { Price } from "@/components/Quote"
import { Score } from "@/components/Score"
import { Button, buttonClass, Empty, Field, Input, LevelTag, Load, PageHeader, Section, Select, Skeleton, Table } from "@/components/ui"
import { number, percent } from "@/lib/format"
import { useApi } from "@/lib/queries"
import { KIND_LABEL, SECTOR_LABEL, type AssetRow } from "@/lib/types"
import { assetsRoute, type AssetSearch } from "@/router"
import { Pager } from "./Movements"

const SIZE = 25
export function Assets() {
  const search = assetsRoute.useSearch()
  const navigate = useNavigate({ from: "/ativos" })
  const [text, setText] = useState(search.q ?? "")
  const [picked, setPicked] = useState<string[]>([])
  const patch = (s: Partial<AssetSearch>, replace = false) => void navigate({ search: { ...search, pagina: undefined, ...s }, replace })
  useEffect(() => {
    const t = setTimeout(() => { if (text.trim() !== (search.q ?? "")) patch({ q: text.trim() || undefined }, true) }, 250)
    return () => clearTimeout(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text])
  const params = new URLSearchParams({ q: search.q ?? "", sort: search.ordem ?? "score", page: String(search.pagina ?? 1), size: String(SIZE) })
  if (search.tipo) params.set("kind", search.tipo)
  if (search.setor) params.set("sector", search.setor)
  const query = useApi<{ total: number; items: AssetRow[] }>(`/assets?${params}`, { keep: true })
  const watch = useApi<(AssetRow & { ticker: string })[]>("/watch")
  const toggle = (t: string) => setPicked(picked.includes(t) ? picked.filter((x) => x !== t) : [...picked, t].slice(-6))
  return (
    <>
      <PageHeader title="Ativos" lead="Ações, units e fundos imobiliários listados na CVM, com nota calculada pelos balanços oficiais." />
      {!!watch.data?.length && !search.q && (
        <Section title="Acompanhados">
          <ul className="flex flex-wrap gap-x-8 gap-y-3">{watch.data.map((w) => <li key={w.ticker} className="flex items-baseline gap-3"><Link to="/ativos/$ticker" params={{ ticker: w.ticker }} className="elo font-semibold">{w.ticker}</Link><Price quote={w.quote} /><Score value={w.score} partial={w.partial_score} /></li>)}</ul>
        </Section>
      )}
      <div className="mb-4 grid gap-3 sm:grid-cols-[2fr_1fr_1fr_1fr]">
        <Field label="Buscar por código ou nome"><Input type="search" value={text} maxLength={60} onChange={(e) => setText(e.target.value)} placeholder="Ex.: ITUB ou Itaú" /></Field>
        <Field label="Tipo"><Select value={search.tipo ?? ""} onChange={(e) => patch({ tipo: e.target.value || undefined })}><option value="">Todos</option>{["STOCK", "UNIT", "FII", "ETF", "BDR"].map((k) => <option key={k} value={k}>{KIND_LABEL[k]}</option>)}</Select></Field>
        <Field label="Setor"><Select value={search.setor ?? ""} onChange={(e) => patch({ setor: e.target.value || undefined })}><option value="">Todos</option>{Object.entries(SECTOR_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select></Field>
        <Field label="Ordenar por"><Select value={search.ordem ?? "score"} onChange={(e) => patch({ ordem: e.target.value as AssetSearch["ordem"] })}><option value="score">Nota</option><option value="dy">Dividendos</option><option value="ticker">Código</option></Select></Field>
      </div>
      <div className="rounded-quadro bg-face p-4 sm:p-5">
        <Load query={query} skeleton={<div className="space-y-3">{Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-10" />)}</div>}>{(d) => d.items.length === 0 ? <Empty title="Nenhum ativo encontrado.">Confira a grafia ou remova os filtros. ETFs e BDRs só aparecem depois que você registra uma operação com eles.</Empty> : (
          <>
            <Table label="Ativos" head={[{ label: <span className="sr-only">Comparar</span> }, { label: "Ativo" }, { label: "Nota" }, { label: "Preço", right: true }, { label: "Dividendos", right: true }, { label: "P/L", right: true }, { label: "P/VP", right: true }, { label: "Risco" }, { label: "Dados" }]}>
              {d.items.map((a) => (
                <tr key={a.ticker}>
                  <td className="w-8"><input type="checkbox" className="size-5 accent-(--agua)" aria-label={`Comparar ${a.ticker}`} checked={picked.includes(a.ticker)} onChange={() => toggle(a.ticker)} /></td>
                  <td><Link to="/ativos/$ticker" params={{ ticker: a.ticker }} className="elo font-semibold">{a.ticker}</Link><span className="block max-w-36 truncate text-sm text-tinta-2 sm:max-w-60">{a.name}</span></td>
                  <td><Score value={a.score} partial={a.partial_score} /></td>
                  <td className="text-right"><Price quote={a.quote} /></td>
                  <td className="text-right">{a.dy != null ? percent(a.dy) : ""}{!!a.flags && <span className="block text-sm whitespace-nowrap text-alerta">{a.flags} {a.flags === 1 ? "sinal" : "sinais"} de risco</span>}</td>
                  <td className="text-right">{a.pl != null ? number(a.pl, 1, 1) : ""}</td>
                  <td className="text-right">{a.pvp != null ? number(a.pvp, 2, 2) : ""}</td>
                  <td>{a.risk && <LevelTag about="risco" level={a.risk} />}</td>
                  <td>{a.quality && <LevelTag about="qualidade" level={a.quality} />}</td>
                </tr>
              ))}
            </Table>
            <Pager page={search.pagina ?? 1} total={d.total} size={SIZE} onPage={(p) => patch({ pagina: p > 1 ? p : undefined })} />
          </>
        )}</Load>
      </div>
      <p className="mt-3 max-w-[75ch] text-sm text-tinta-2">Nota parcial cobre só os fundamentos: sem preço, não há como avaliar valuation, risco nem liquidez. Célula vazia significa que o dado não existe ou não se aplica.</p>
      {picked.length > 0 && (
        <div className="sticky bottom-0 mt-4 flex flex-wrap items-center justify-between gap-3 rounded-t-quadro border bg-face p-3">
          <span>{picked.join(", ")}</span>
          <span className="flex gap-2"><Button onClick={() => setPicked([])}>Limpar</Button><Link to="/comparar" search={{ ativos: picked.join(",") }} className={buttonClass("primary")}>Comparar {picked.length}</Link></span>
        </div>
      )}
    </>
  )
}
