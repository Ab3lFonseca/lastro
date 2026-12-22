import { useState } from "react"
import { date, money, parseDecimal, todayISO, toInput } from "@/lib/format"
import { MOVE_LABEL } from "@/lib/types"
import { Button, ErrorMessage, Field, Input, NumberInput, Select } from "./ui"

export type MovementBody = {
  kind: string; ticker: string; date: string; quantity?: string | null; unit_price?: string | null; factor?: string | null
  amount?: string | null; costs: string; tax: string; broker?: string | null; notes?: string | null
}
const KINDS = ["BUY", "SELL", "DIVIDEND", "JCP", "FII_INCOME", "OTHER_INCOME", "SPLIT", "BONUS", "AMORTIZATION"]
const trade = (k: string) => k === "BUY" || k === "SELL"
const income = (k: string) => ["DIVIDEND", "JCP", "FII_INCOME", "OTHER_INCOME"].includes(k)

/** Um formulário para todos os tipos; mostra só os campos que o tipo escolhido usa. */
export function MovementForm({ initial = {}, submitLabel, busy, error, onSubmit }: {
  initial?: Partial<Record<keyof MovementBody, string | null>>
  submitLabel: string; busy: boolean; error: unknown; onSubmit: (body: MovementBody) => void
}) {
  const text = (k: keyof MovementBody, numeric = true) => (initial[k] ? (numeric ? toInput(initial[k]) : String(initial[k])) : "")
  const [v, setV] = useState({
    kind: initial.kind ?? "BUY", ticker: initial.ticker ?? "", date: initial.date ?? todayISO(),
    quantity: text("quantity"), unit_price: text("unit_price"), factor: text("factor"), amount: text("amount"),
    costs: Number(initial.costs) ? text("costs") : "", tax: Number(initial.tax) ? text("tax") : "", broker: text("broker", false), notes: text("notes", false),
  })
  const [touched, setTouched] = useState(false)
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value })
  const k = v.kind
  const needs = {
    quantity: trade(k) || k === "BONUS", unit_price: trade(k), factor: k === "SPLIT", amount: income(k) || k === "AMORTIZATION",
  }
  const problem = (field: keyof typeof needs | "costs" | "tax") => {
    const required = field in needs && needs[field as keyof typeof needs]
    if (!v[field]) return required && touched ? "Preencha este campo." : null
    const n = parseDecimal(v[field])
    return n === null || Number(n) < 0 || (required && Number(n) === 0) ? "Use um número positivo, como 1.234,56." : null
  }
  const ticker = v.ticker.trim().toUpperCase()
  const tickerError = (touched || ticker.length > 6) && !/^[A-Z][A-Z0-9]{3}\d{1,2}$/.test(ticker) ? "Código de negociação, como PETR4 ou HGLG11." : null
  const q = parseDecimal(v.quantity), u = parseDecimal(v.unit_price), costs = parseDecimal(v.costs) ?? "0"
  const total = trade(k) && q && u ? Number(q) * Number(u) + (k === "BUY" ? 1 : -1) * Number(costs) : null

  function submit() {
    setTouched(true)
    const missing = (Object.keys(needs) as (keyof typeof needs)[]).some((f) => needs[f] && !Number(parseDecimal(v[f]) ?? 0))
    const wrong = (["quantity", "unit_price", "factor", "amount", "costs", "tax"] as const).some((f) => v[f] && parseDecimal(v[f]) === null)
    if (missing || wrong || !/^[A-Z][A-Z0-9]{3}\d{1,2}$/.test(ticker) || !v.date) return
    onSubmit({
      kind: k, ticker, date: v.date, costs, tax: parseDecimal(v.tax) ?? "0",
      quantity: needs.quantity ? q : null, unit_price: trade(k) || (k === "BONUS" && u) ? u : null,
      factor: needs.factor ? parseDecimal(v.factor) : null, amount: needs.amount ? parseDecimal(v.amount) : null,
      broker: v.broker.trim() || null, notes: v.notes.trim() || null,
    })
  }
  return (
    <form noValidate onSubmit={(e) => { e.preventDefault(); submit() }} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Tipo"><Select value={k} onChange={set("kind")}>{KINDS.map((x) => <option key={x} value={x}>{MOVE_LABEL[x]}</option>)}</Select></Field>
        <Field label="Ativo" error={tickerError}><Input value={v.ticker} onChange={(e) => setV({ ...v, ticker: e.target.value.toUpperCase() })} autoCapitalize="characters" autoComplete="off" spellCheck={false} placeholder="PETR4" /></Field>
        <Field label={income(k) || k === "AMORTIZATION" ? "Data do pagamento" : trade(k) ? "Data do pregão" : "Data ex"}><Input type="date" required max={todayISO()} value={v.date} onChange={set("date")} /></Field>
        {needs.quantity && <Field label={k === "BONUS" ? "Ações recebidas" : "Quantidade"} error={problem("quantity")}><NumberInput value={v.quantity} onChange={set("quantity")} /></Field>}
        {(trade(k) || k === "BONUS") && <Field label={k === "BONUS" ? "Custo atribuído por ação" : "Preço unitário"} hint={k === "BONUS" ? "Do aviso da companhia. Vazio conta como zero." : undefined} error={problem("unit_price")}><NumberInput value={v.unit_price} onChange={set("unit_price")} /></Field>}
        {needs.factor && <Field className="sm:col-span-2" label="Fator" hint="Cada ação passa a valer quantas. 1 para 10: informe 10. Grupamento de 10 para 1: informe 0,1." error={problem("factor")}><NumberInput value={v.factor} onChange={set("factor")} /></Field>}
        {needs.amount && <Field label="Valor bruto total" error={problem("amount")}><NumberInput value={v.amount} onChange={set("amount")} /></Field>}
        {(income(k) || k === "AMORTIZATION") && <Field label="Imposto retido" hint={k === "JCP" ? "17,5% na fonte desde 2026." : undefined} error={problem("tax")}><NumberInput value={v.tax} onChange={set("tax")} /></Field>}
        {trade(k) && <Field label="Custos" hint="Corretagem, emolumentos e taxas." error={problem("costs")}><NumberInput value={v.costs} onChange={set("costs")} /></Field>}
        <Field label="Corretora"><Input value={v.broker} maxLength={200} onChange={set("broker")} /></Field>
        <Field className="sm:col-span-2" label="Observações"><Input value={v.notes} maxLength={200} onChange={set("notes")} /></Field>
      </div>
      {total !== null && <p className="num border-t pt-3">{k === "BUY" ? "Total pago" : "Total recebido"} em {date(v.date)}: <strong>{money(total)}</strong></p>}
      <ErrorMessage error={error} />
      <div className="flex justify-end"><Button type="submit" variant="primary" busy={busy}>{submitLabel}</Button></div>
    </form>
  )
}
