import { useMutation } from "@tanstack/react-query"
import { Link, useNavigate } from "@tanstack/react-router"
import { Download, Plus } from "lucide-react"
import { useState } from "react"
import { MovementForm, type MovementBody } from "@/components/MovementForm"
import { Button, buttonClass, Dialog, Empty, ErrorMessage, Field, Input, Load, Message, PageHeader, Select, Table, Tag } from "@/components/ui"
import { api } from "@/lib/api"
import { date, dateTime, money, number } from "@/lib/format"
import { useApi, useRefresh } from "@/lib/queries"
import { MOVE_LABEL, type Movement } from "@/lib/types"
import { movementsRoute } from "@/router"

const SIZE = 50
function detail(m: Movement) {
  if (m.kind === "BUY" || m.kind === "SELL") return `${number(m.quantity, 8)} × ${money(m.unit_price)}`
  if (m.kind === "SPLIT") return `Fator ${number(m.factor, 8)}`
  if (m.kind === "BONUS") return `${number(m.quantity, 8)} recebidas`
  return Number(m.tax) ? `Bruto ${money(m.amount)}, imposto ${money(m.tax)}` : ""
}
function total(m: Movement) {
  if (m.kind === "BUY") return money(Number(m.quantity) * Number(m.unit_price) + Number(m.costs))
  if (m.kind === "SELL") return money(Number(m.quantity) * Number(m.unit_price) - Number(m.costs))
  return m.amount === null ? "" : money(Number(m.amount) - Number(m.tax))
}
export function Movements() {
  const search = movementsRoute.useSearch()
  const navigate = useNavigate({ from: "/movimentacoes" })
  const refresh = useRefresh()
  const page = search.pagina ?? 1
  const params = new URLSearchParams({ page: String(page), size: String(SIZE) })
  if (search.ativo) params.set("ticker", search.ativo)
  if (search.tipo) params.set("kind", search.tipo)
  const query = useApi<{ total: number; items: Movement[] }>(`/movements?${params}`, { keep: true })
  const [filter, setFilter] = useState(search.ativo ?? "")
  const [reversing, setReversing] = useState<Movement | null>(null)
  const [done, setDone] = useState("")
  const close = () => navigate({ search: { ...search, nova: undefined } })
  const create = useMutation({
    mutationFn: (body: MovementBody) => api<Movement>("/movements", { body }),
    onSuccess: async (m) => { setDone(`${MOVE_LABEL[m.kind]} de ${m.ticker} registrada.`); await close(); await refresh() },
  })
  return (
    <>
      <PageHeader title="Movimentações" lead="O registro não se apaga nem se altera. Para corrigir, estorne e registre de novo: as duas versões ficam no histórico.">
        <a href="/api/movements/export" download className={buttonClass()}><Download aria-hidden className="size-4.5" /> Exportar CSV</a>
        <Button variant="primary" onClick={() => { create.reset(); void navigate({ search: { ...search, nova: true } }) }}><Plus aria-hidden className="size-4.5" /> Registrar</Button>
      </PageHeader>
      {done && <div className="mb-4"><Message tone="good" role="status">{done}</Message></div>}
      <form className="mb-4 flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); const t = filter.trim().toUpperCase(); void navigate({ search: { ...search, ativo: /^[A-Z][A-Z0-9]{3}\d{1,2}$/.test(t) ? t : undefined, pagina: undefined } }) }}>
        <Field label="Ativo"><Input className="w-36" value={filter} onChange={(e) => setFilter(e.target.value.toUpperCase())} placeholder="Todos" /></Field>
        <Field label="Tipo"><Select value={search.tipo ?? ""} onChange={(e) => navigate({ search: { ...search, tipo: e.target.value || undefined, pagina: undefined } })}><option value="">Todos</option>{Object.entries(MOVE_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select></Field>
        <Button type="submit">Filtrar</Button>
      </form>
      <div className="rounded-quadro bg-face p-4 sm:p-5">
        <Load query={query}>{(d) => d.items.length === 0 ? <Empty title="Nenhuma movimentação encontrada.">{search.ativo || search.tipo ? "Mude ou limpe os filtros." : <>Registre a primeira ou <Link to="/importar" className="elo">importe um arquivo</Link>.</>}</Empty> : (
          <>
            <Table label="Movimentações" head={[{ label: "Data" }, { label: "Tipo" }, { label: "Ativo" }, { label: "Detalhe" }, { label: "Total líquido", right: true }, { label: "Origem" }, { label: <span className="sr-only">Ações</span> }]}>
              {d.items.map((m) => (
                <tr key={m.id} className={m.reversed_by ? "text-tinta-2" : undefined}>
                  <td className="whitespace-nowrap">{date(m.date)}</td>
                  <td>{MOVE_LABEL[m.kind]}{m.reversed_by && <span className="ml-2"><Tag>estornada</Tag></span>}{m.kind === "REVERSAL" && <span className="block text-sm text-tinta-2">da nº {m.reverses_id}: {m.notes}</span>}</td>
                  <td className="font-semibold">{m.ticker}</td>
                  <td>{detail(m)}{m.notes && m.kind !== "REVERSAL" && <span className="block max-w-60 truncate text-sm text-tinta-2" title={m.notes}>{m.notes}</span>}</td>
                  <td className="text-right whitespace-nowrap">{m.kind === "REVERSAL" ? "" : total(m)}</td>
                  <td className="text-sm text-tinta-2"><span title={`Registrada em ${dateTime(m.created_at)}, nº ${m.id}`}>{m.source === "manual" ? "Digitada" : m.source}</span>{m.broker && <span className="block max-w-40 truncate">{m.broker}</span>}</td>
                  <td className="text-right">{m.kind !== "REVERSAL" && !m.reversed_by && <button type="button" className="elo min-h-9" onClick={() => setReversing(m)}>Estornar<span className="sr-only"> {MOVE_LABEL[m.kind]} de {m.ticker} em {date(m.date)}</span></button>}</td>
                </tr>
              ))}
            </Table>
            <Pager page={page} total={d.total} size={SIZE} onPage={(p) => navigate({ search: { ...search, pagina: p > 1 ? p : undefined } })} />
          </>
        )}</Load>
      </div>
      <Dialog open={!!search.nova} onClose={close} title="Registrar movimentação" wide>
        <MovementForm initial={{ ticker: search.ativo }} submitLabel="Registrar" busy={create.isPending} error={create.error} onSubmit={(b) => create.mutate(b)} />
      </Dialog>
      {reversing && <Reverse m={reversing} onClose={() => setReversing(null)} onDone={() => { setDone(`${MOVE_LABEL[reversing.kind]} de ${reversing.ticker} estornada.`); setReversing(null) }} />}
    </>
  )
}
function Reverse({ m, onClose, onDone }: { m: Movement; onClose: () => void; onDone: () => void }) {
  const refresh = useRefresh()
  const [reason, setReason] = useState("")
  const reverse = useMutation({ mutationFn: () => api(`/movements/${m.id}/reverse`, { body: { reason } }), onSuccess: async () => { await refresh(); onDone() } })
  return (
    <Dialog open onClose={onClose} title={`Estornar ${MOVE_LABEL[m.kind]?.toLowerCase()} de ${m.ticker}`}>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); reverse.mutate() }}>
        <p>A movimentação de {date(m.date)} ({detail(m) || total(m)}) deixa de contar na carteira e continua visível no histórico.</p>
        <Field label="Motivo"><Input required maxLength={200} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Ex.: quantidade digitada errada" /></Field>
        <ErrorMessage error={reverse.error} />
        <div className="flex justify-end gap-2"><Button onClick={onClose}>Manter</Button><Button type="submit" variant="danger" busy={reverse.isPending}>Estornar</Button></div>
      </form>
    </Dialog>
  )
}
export function Pager({ page, total, size, onPage }: { page: number; total: number; size: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / size))
  if (pages === 1) return <p className="mt-3 text-sm text-tinta-2">{number(total)} no total</p>
  return (
    <nav aria-label="Páginas" className="mt-3 flex flex-wrap items-center justify-between gap-3 text-sm text-tinta-2">
      <span>Página {page} de {number(pages)}, {number(total)} no total</span>
      <span className="flex gap-2"><Button disabled={page <= 1} onClick={() => onPage(page - 1)}>Anterior</Button><Button disabled={page >= pages} onClick={() => onPage(page + 1)}>Próxima</Button></span>
    </nav>
  )
}
