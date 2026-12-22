import { useMutation } from "@tanstack/react-query"
import { useState } from "react"
import { Button, Checkbox, Empty, ErrorMessage, Field, Input, Load, NumberInput, PageHeader, Section, Select } from "@/components/ui"
import { api } from "@/lib/api"
import { date, dateTime, number, parseDecimal } from "@/lib/format"
import { useApi, useRefresh } from "@/lib/queries"
import type { AlertRules, Notifications } from "@/lib/types"

export function Alerts() {
  const refresh = useRefresh()
  const list = useApi<Notifications>("/notifications")
  const rules = useApi<AlertRules>("/alerts")
  const read = useMutation({ mutationFn: () => api("/notifications/read", { method: "POST" }), onSuccess: refresh })
  return (
    <>
      <PageHeader title="Avisos">{!!list.data?.unread && <Button busy={read.isPending} onClick={() => read.mutate()}>Marcar todos como lidos</Button>}</PageHeader>
      <Section title="Recebidos">
        <Load query={list}>{(d) => d.items.length === 0 ? <Empty title="Nenhum aviso até agora.">Os alertas abaixo são conferidos a cada atualização de dados.</Empty> : (
          <ul className="divide-y divide-grade">{d.items.map((n) => (
            <li key={n.id} className="py-3 first:pt-0 last:pb-0"><p className={n.read_at ? "" : "font-semibold"}>{!n.read_at && <span className="mr-2 inline-block size-2 rounded-full bg-agua align-middle"><span className="sr-only">Não lido</span></span>}{n.title}</p><p className="max-w-[75ch] text-tinta-2">{n.body}{n.link && <> <a href={n.link} target={n.link.startsWith("http") ? "_blank" : undefined} rel="noreferrer" className="elo">Abrir documento</a></>}</p><p className="text-sm text-tinta-2">Dado de {date(n.reference_date)}, avisado em {dateTime(n.created_at)}</p></li>
          ))}</ul>
        )}</Load>
      </Section>
      <Section title="Alertas ativos"><Load query={rules}>{(r) => <Rules r={r} />}</Load></Section>
    </>
  )
}
function Rules({ r }: { r: AlertRules }) {
  const refresh = useRefresh()
  const [kind, setKind] = useState("price_below")
  const [ticker, setTicker] = useState("")
  const [limit, setLimit] = useState("")
  const by = new Map(r.kinds.map((k) => [k.code, k]))
  const picked = by.get(kind)
  const create = useMutation({ mutationFn: () => api("/alerts", { body: { kind, ticker: ticker.trim().toUpperCase() || null, threshold: picked?.unit ? parseDecimal(limit) : null } }), onSuccess: async () => { setTicker(""); setLimit(""); await refresh() } })
  const edit = useMutation({ mutationFn: ({ id, enabled }: { id: number; enabled: boolean }) => api(`/alerts/${id}`, { method: "PATCH", body: { enabled } }), onSuccess: refresh })
  const remove = useMutation({ mutationFn: (id: number) => api(`/alerts/${id}`, { method: "DELETE" }), onSuccess: refresh })
  return (
    <>
      <ul className="mb-5 divide-y divide-grade">{r.rules.map((x) => {
        const k = by.get(x.kind)
        const text = `${k?.label ?? x.kind}${x.threshold !== null && k?.unit ? ` ${k.unit === "R$" ? `R$ ${number(x.threshold, 2, 2)}` : `${number(x.threshold)}${k.unit === "%" ? "%" : ` ${k.unit}`}`}` : ""}`
        return <li key={x.id} className="flex flex-wrap items-center justify-between gap-3 py-1.5"><Checkbox checked={x.enabled} onChange={(e) => edit.mutate({ id: x.id, enabled: e.target.checked })} label={text} hint={x.ticker ?? "Carteira e ativos acompanhados"} /><button type="button" className="elo min-h-9" onClick={() => remove.mutate(x.id)}>Excluir<span className="sr-only"> {text} {x.ticker}</span></button></li>
      })}</ul>
      <form className="grid items-start gap-4 border-t pt-4 sm:grid-cols-[2fr_1fr_1fr_auto]" onSubmit={(e) => { e.preventDefault(); create.mutate() }}>
        <Field label="Novo alerta"><Select value={kind} onChange={(e) => setKind(e.target.value)}>{r.kinds.map((k) => <option key={k.code} value={k.code}>{k.label}</option>)}</Select></Field>
        <Field label="Ativo" hint={picked?.needs_ticker ? undefined : "Vazio vale para todos."}><Input required={picked?.needs_ticker} value={ticker} onChange={(e) => setTicker(e.target.value.toUpperCase())} placeholder="PETR4" /></Field>
        {picked?.unit ? <Field label="Limite"><NumberInput required unit={picked.unit} value={limit} onChange={(e) => setLimit(e.target.value)} /></Field> : <span />}
        <Button type="submit" className="sm:mt-6.5" busy={create.isPending}>Criar alerta</Button>
      </form>
      <div className="mt-3"><ErrorMessage error={create.error ?? edit.error ?? remove.error} /></div>
    </>
  )
}
