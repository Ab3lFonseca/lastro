import { useMutation, useQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { useState } from "react"
import { Score } from "@/components/Score"
import { Button, Checkbox, Delta, Empty, ErrorMessage, Facts, Field, LevelTag, Message, NumberInput, PageHeader, Section, Table } from "@/components/ui"
import { api } from "@/lib/api"
import { date, money, number, parseDecimal, parsePercent, percent, signedMoney, toInput } from "@/lib/format"
import { authOptions } from "@/lib/queries"
import { SECTOR_LABEL, type Opportunities } from "@/lib/types"

const EXCLUDED: Record<string, string> = {
  price: "sem cotação recente", score: "nota abaixo do mínimo ou sem nota", quality: "qualidade dos dados baixa", flags: "alto risco nos proventos", kind: "outro tipo de ativo", same_company: "outra classe da mesma companhia",
}
export function OpportunitiesPage() {
  const saved = useQuery(authOptions).data?.settings?.monthly_budget
  const [v, setV] = useState({ budget: toInput(saved ?? null), min_score: "60", max_asset: "15", max_sector: "35", max_assets: "5", percent_cost: "0,03", fixed_cost: "0", stocks: true, funds: true, flagged: false })
  const set = (k: keyof typeof v) => (e: React.ChangeEvent<HTMLInputElement>) => setV({ ...v, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value })
  const find = useMutation({
    mutationFn: () => api<Opportunities>("/opportunities", { body: {
      budget: parseDecimal(v.budget), min_score: parseDecimal(v.min_score), max_asset: parsePercent(v.max_asset), max_sector: parsePercent(v.max_sector),
      max_assets: Number(v.max_assets), percent_cost: parsePercent(v.percent_cost), fixed_cost: parseDecimal(v.fixed_cost) ?? "0",
      kinds: [...(v.stocks ? ["STOCK", "UNIT"] : []), ...(v.funds ? ["FII"] : [])], include_flagged: v.flagged,
    } }),
  })
  const r = find.data
  return (
    <>
      <PageHeader title="Aporte do mês" lead="Distribui um valor entre os ativos que passam nos seus critérios. É uma conta, não uma recomendação: não comprar também é uma opção." />
      <Section title="Seus critérios">
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); find.mutate() }}>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Valor a investir"><NumberInput required placeholder="1.000,00" value={v.budget} onChange={set("budget")} /></Field>
            <Field label="Nota mínima"><NumberInput value={v.min_score} onChange={set("min_score")} /></Field>
            <Field label="Máximo por ativo"><NumberInput unit="%" value={v.max_asset} onChange={set("max_asset")} /></Field>
            <Field label="Máximo por setor"><NumberInput unit="%" value={v.max_sector} onChange={set("max_sector")} /></Field>
            <Field label="Máximo de ativos"><NumberInput inputMode="numeric" value={v.max_assets} onChange={set("max_assets")} /></Field>
            <Field label="Taxas sobre o valor" hint="Emolumentos e liquidação da B3."><NumberInput unit="%" value={v.percent_cost} onChange={set("percent_cost")} /></Field>
            <Field label="Corretagem por ordem"><NumberInput value={v.fixed_cost} onChange={set("fixed_cost")} /></Field>
          </div>
          <div className="flex flex-wrap gap-x-8"><Checkbox label="Ações e units" checked={v.stocks} onChange={set("stocks")} /><Checkbox label="Fundos imobiliários" checked={v.funds} onChange={set("funds")} /><Checkbox label="Incluir ativos com alto risco nos proventos" checked={v.flagged} onChange={set("flagged")} /></div>
          <ErrorMessage error={find.error} />
          <Button type="submit" variant="primary" busy={find.isPending} disabled={!v.stocks && !v.funds}>Calcular distribuição</Button>
        </form>
      </Section>
      {r && (
        <>
          <Section title="Distribuição calculada">
            {r.purchases.length === 0 ? <Empty title="Nada passou nos seus critérios.">Veja abaixo o motivo de cada exclusão. Se quase tudo ficou sem cotação, <Link to="/fontes" className="elo">atualize os preços</Link>.</Empty> : (
              <>
                <Table label="Distribuição calculada" head={[{ label: "Ativo" }, { label: "Nota" }, { label: "Quantidade", right: true }, { label: "Preço", right: true }, { label: "Total com custos", right: true }, { label: "Peso na carteira", right: true }, { label: "Proventos em 12m, se repetirem", right: true }, { label: "Se caírem à metade", right: true }, { label: "Se o preço cair 30%", right: true }]}>
                  {r.purchases.map((p) => (
                    <tr key={p.ticker}>
                      <td><Link to="/ativos/$ticker" params={{ ticker: p.ticker }} className="elo font-semibold">{p.ticker}</Link><span className="block text-sm text-tinta-2">{SECTOR_LABEL[p.sector]}</span></td>
                      <td><Score value={p.score} /></td><td className="text-right font-semibold">{number(p.quantity)}</td>
                      <td className="text-right whitespace-nowrap">{money(p.price)}<span className="block text-sm text-tinta-2">{date(p.price_date).slice(0, 5)}</span></td>
                      <td className="text-right whitespace-nowrap">{money(p.total)}</td><td className="text-right whitespace-nowrap">{percent(p.weight_before)} para {percent(p.weight_after)}</td>
                      <td className="text-right whitespace-nowrap">{money(p.scenarios.income_repeats)}</td><td className="text-right whitespace-nowrap">{money(p.scenarios.income_halves)}</td><td className="text-right"><Delta value={p.scenarios.price_down_30}>{signedMoney(p.scenarios.price_down_30)}</Delta></td>
                    </tr>
                  ))}
                </Table>
                <div className="mt-4 border-t pt-4"><Facts items={[{ label: "Usado", value: money(Number(r.budget) - Number(r.leftover)) }, { label: "Sobra", value: money(r.leftover), note: "Quantidades inteiras; guarde para o próximo mês." }]} /></div>
              </>
            )}
            <ul className="mt-4 list-disc space-y-1 pl-5 text-sm text-tinta-2">{r.notes.map((n) => <li key={n}>{n}</li>)}<li>Os cenários mostram sensibilidade; não são previsões.</li></ul>
          </Section>
          <Section title="Por que os outros ficaram de fora">
            <ul className="flex flex-wrap gap-x-8 gap-y-1">{Object.entries(r.excluded).filter(([, n]) => n > 0).map(([k, n]) => <li key={k}><strong className="num">{number(n)}</strong> {EXCLUDED[k] ?? k}</li>)}</ul>
            {Object.keys(r.skipped).length > 0 && <ul className="mt-3 list-disc space-y-1 border-t pt-3 pl-5">{Object.entries(r.skipped).map(([t, why]) => <li key={t}><strong>{t}</strong>: {why}</li>)}</ul>}
          </Section>
          {r.compared.length > 0 && <Section title="Candidatos comparados"><Table label="Candidatos comparados" head={[{ label: "Ativo" }, { label: "Nota" }, { label: "Preço", right: true }, { label: "Dividendos", right: true }, { label: "Payout", right: true }, { label: "P/VP", right: true }, { label: "Risco" }, { label: "Dados" }, { label: "Método" }]}>
            {r.compared.map((c) => <tr key={c.ticker}><td><Link to="/ativos/$ticker" params={{ ticker: c.ticker }} className="elo font-semibold">{c.ticker}</Link><span className="block max-w-52 truncate text-sm text-tinta-2">{c.name}</span></td><td><Score value={c.score} /></td><td className="text-right whitespace-nowrap">{money(c.price)}</td><td className="text-right">{c.dy === null ? "" : percent(c.dy)}</td><td className="text-right">{c.payout === null ? "" : percent(c.payout, 0)}</td><td className="text-right">{c.pvp === null ? "" : number(c.pvp, 2, 2)}</td><td><LevelTag about="risco" level={c.risk} /></td><td><LevelTag about="qualidade" level={c.quality} /></td><td><LevelTag about="qualidade" level={c.confidence} /></td></tr>)}
          </Table></Section>}
        </>
      )}
      {!r && <Message>O sistema nunca envia ordens nem se conecta à sua corretora.</Message>}
    </>
  )
}
