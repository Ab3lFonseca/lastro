import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { Button, ErrorMessage, Field, Input, Load, Message, NumberInput, PageHeader, Section, Select, Table } from "@/components/ui"
import { api } from "@/lib/api"
import { dateTime, parseDecimal, toInput } from "@/lib/format"
import { authKey, authOptions, useApi } from "@/lib/queries"
import { applyTheme } from "@/lib/theme"
import type { Settings } from "@/lib/types"

const ACTIONS: Record<string, string> = {
  "auth.setup": "Acesso criado", "auth.login": "Entrada", "auth.failure": "Senha incorreta", "auth.password": "Senha alterada", "settings.update": "Preferências alteradas",
  "movement.create": "Movimentação registrada", "movement.reverse": "Movimentação estornada", "movement.export": "Movimentações exportadas",
  "import.preview": "Arquivo lido", "import.commit": "Importação confirmada", "import.discard": "Importação descartada",
  "asset.edit": "Cadastro corrigido", "event.create": "Evento de preço incluído", "event.delete": "Evento de preço removido", "price.manual": "Preço informado",
}
export function SettingsPage() {
  const auth = useQuery(authOptions)
  return <><PageHeader title="Configurações" /><Load query={auth}>{(a) => <Preferences s={a.settings ?? {}} />}</Load><Password /><Audit /></>
}
function Preferences({ s }: { s: Partial<Settings> }) {
  const client = useQueryClient()
  const [v, setV] = useState({ theme: s.theme ?? "system", budget: toInput(s.monthly_budget), goal: toInput(s.income_goal) })
  const bad = (x: string) => (x && parseDecimal(x) === null ? "Use um valor como 1.500,00." : null)
  const save = useMutation({
    mutationFn: () => api("/settings", { method: "PUT", body: { theme: v.theme, monthly_budget: parseDecimal(v.budget), income_goal: parseDecimal(v.goal), onboarded: true } }),
    onSuccess: () => { applyTheme(v.theme); return client.invalidateQueries({ queryKey: authKey }) },
  })
  return (
    <Section title="Preferências">
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (!bad(v.budget) && !bad(v.goal)) save.mutate() }}>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Tema"><Select value={v.theme} onChange={(e) => setV({ ...v, theme: e.target.value as Settings["theme"] })}><option value="system">Igual ao do computador</option><option value="light">Claro</option><option value="dark">Escuro</option></Select></Field>
          <Field label="Aporte mensal" error={bad(v.budget)}><NumberInput value={v.budget} onChange={(e) => setV({ ...v, budget: e.target.value })} /></Field>
          <Field label="Meta de renda mensal" error={bad(v.goal)}><NumberInput value={v.goal} onChange={(e) => setV({ ...v, goal: e.target.value })} /></Field>
        </div>
        <ErrorMessage error={save.error} />{save.isSuccess && <Message tone="good" role="status">Preferências salvas.</Message>}
        <Button type="submit" variant="primary" busy={save.isPending}>Salvar preferências</Button>
      </form>
    </Section>
  )
}
function Password() {
  const [current, setCurrent] = useState("")
  const [next, setNext] = useState("")
  const save = useMutation({ mutationFn: () => api("/auth/password", { body: { current, new: next } }), onSuccess: () => { setCurrent(""); setNext("") } })
  return (
    <Section title="Senha">
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
        <div className="grid gap-4 sm:grid-cols-2"><Field label="Senha atual"><Input type="password" required autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} /></Field><Field label="Nova senha" hint="Pelo menos 12 caracteres."><Input type="password" required minLength={12} autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} /></Field></div>
        <ErrorMessage error={save.error} />{save.isSuccess && <Message tone="good" role="status">Senha alterada. As outras sessões foram encerradas.</Message>}
        <Button type="submit" busy={save.isPending}>Alterar senha</Button>
      </form>
    </Section>
  )
}
const DETAILS: Record<string, string> = { ids: "movimentações nº", id: "movimentação nº", source: "origem", reason: "motivo", batch: "importação nº", layout: "formato", ticker: "ativo", ex_date: "data", date: "data", factor: "fator", price: "preço", created: "registradas", skipped: "ignoradas" }
function describe(detail: Record<string, unknown>) {
  return Object.entries(detail).filter(([, v]) => v !== null && v !== "").map(([k, v]) => {
    const text = Array.isArray(v) ? (v.length > 5 ? `${v[0]} a ${v.at(-1)}` : v.join(", ")) : v === "manual" ? "digitada" : String(v)
    return `${DETAILS[k] ?? k} ${text}`
  }).join("; ")
}
function Audit() {
  const [page, setPage] = useState(1)
  const query = useApi<{ id: number; at: string; action: string; detail: Record<string, unknown> }[]>(`/audit?page=${page}`, { keep: true })
  return (
    <Section title="Registro de atividades">
      <Load query={query}>{(rows) => (
        <>
          <Table label="Atividades" head={[{ label: "Quando" }, { label: "O quê" }, { label: "Detalhe" }]}>{rows.map((r) => <tr key={r.id}><td className="whitespace-nowrap">{dateTime(r.at)}</td><td>{ACTIONS[r.action] ?? r.action}</td><td className="text-sm break-all text-tinta-2">{describe(r.detail)}</td></tr>)}</Table>
          <div className="mt-3 flex gap-2"><Button disabled={page === 1} onClick={() => setPage(page - 1)}>Mais recentes</Button><Button disabled={rows.length < 50} onClick={() => setPage(page + 1)}>Mais antigas</Button></div>
        </>
      )}</Load>
    </Section>
  )
}
