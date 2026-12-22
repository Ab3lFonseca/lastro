import { useMutation } from "@tanstack/react-query"
import { Link, useNavigate } from "@tanstack/react-router"
import { FileUp } from "lucide-react"
import { useRef, useState } from "react"
import { MovementForm, type MovementBody } from "@/components/MovementForm"
import { Button, buttonClass, Checkbox, Dialog, Empty, ErrorMessage, Load, Message, PageHeader, Section, Table, Tag } from "@/components/ui"
import { api } from "@/lib/api"
import { date, dateTime, money, number } from "@/lib/format"
import { useApi, useRefresh } from "@/lib/queries"
import { MOVE_LABEL, type Batch, type ImportLine } from "@/lib/types"
import { importRoute } from "@/router"

const STATUS: Record<string, { label: string; tone?: "good" | "warn" | "bad" | "info" }> = {
  pending: { label: "Aguarda conferência", tone: "warn" }, processing: { label: "Carregando", tone: "info" }, committed: { label: "Concluída", tone: "good" },
  discarded: { label: "Descartada" }, failed: { label: "Falhou", tone: "bad" },
}
const LINE: Record<string, { label: string; tone?: "good" | "warn" | "info" }> = {
  new: { label: "Nova", tone: "good" }, review: { label: "Revisar", tone: "warn" }, duplicate: { label: "Já existe" },
  ignored: { label: "Ignorada" }, committed: { label: "Registrada", tone: "good" }, discarded: { label: "Descartada" },
}

export function Imports() {
  const navigate = useNavigate()
  const refresh = useRefresh()
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const list = useApi<Batch[]>("/imports", { refetchInterval: (d) => (d?.some((b) => b.status === "processing") ? 3000 : false) })
  const send = useMutation({
    mutationFn: async (files: File[]) => {
      let last: Batch | null = null
      for (const file of files) {
        const form = new FormData()
        form.append("file", file)
        try {
          last = await api<Batch>("/imports", { form })
        } catch (error) {
          throw new Error(`${file.name}: ${error instanceof Error ? error.message : "falhou"}`, { cause: error })
        }
      }
      return { last, many: files.length > 1 }
    },
    onSettled: refresh,
    onSuccess: ({ last, many }) => { if (last && !many) void navigate({ to: "/importar/$id", params: { id: String(last.id) } }) },
  })
  const pick = (files: FileList | null) => { if (files?.length) send.mutate([...files]) }
  return (
    <>
      <PageHeader title="Importar" lead="O arquivo é lido neste computador. Você confere cada linha antes de ela entrar na carteira." />
      <div onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files) }}
        className={`mb-4 rounded-quadro border-2 border-dashed p-8 text-center ${over ? "border-agua bg-agua-clara" : "border-linha bg-face"}`}>
        <FileUp aria-hidden className="mx-auto mb-3 size-8 text-agua" />
        <p className="mb-3 font-medium">Solte arquivos aqui ou escolha no computador</p>
        <input ref={input} type="file" multiple accept=".xlsx,.csv,.pdf,.zip,.txt" className="sr-only" id="arquivo" aria-label="Arquivos para importar" onChange={(e) => { pick(e.target.files); e.target.value = "" }} />
        <Button variant="primary" busy={send.isPending} onClick={() => input.current?.click()}>{send.isPending ? "Lendo arquivo…" : "Escolher arquivos"}</Button>
      </div>
      <div className="mb-8"><ErrorMessage error={send.error} /></div>
      <Section title="O que você pode importar">
        <dl className="grid gap-x-8 gap-y-4 sm:grid-cols-2">
          <div><dt className="font-semibold">Planilhas da B3 (.xlsx)</dt><dd className="text-tinta-2">Na Área do Investidor, exporte Negociação, Movimentação ou Proventos. A de Negociação traz os preços; a de Movimentação, os proventos e eventos.</dd></div>
          <div><dt className="font-semibold">Notas de corretagem (.pdf)</dt><dd className="text-tinta-2">Padrão Sinacor, com texto selecionável. Nota digitalizada como imagem não é lida.</dd></div>
          <div><dt className="font-semibold">Histórico de cotações (.zip)</dt><dd className="text-tinta-2">Arquivo anual COTAHIST, baixado por você no site da B3. A B3 não permite baixá-lo por robô.</dd></div>
          <div><dt className="font-semibold">Modelo CSV</dt><dd className="text-tinta-2">Para outras origens. <a className="elo" href="/api/imports/template" download>Baixar o modelo</a></dd></div>
        </dl>
      </Section>
      <Section title="Importações anteriores">
        <Load query={list}>{(rows) => rows.length === 0 ? <p className="text-tinta-2">Nenhum arquivo importado ainda.</p> : (
          <Table label="Importações" head={[{ label: "Arquivo" }, { label: "Tipo" }, { label: "Enviado em" }, { label: "Situação" }]}>
            {rows.map((b) => <tr key={b.id}><td><Link to="/importar/$id" params={{ id: String(b.id) }} className="elo break-all">{b.filename}</Link></td><td>{b.layout_label}</td><td className="whitespace-nowrap">{dateTime(b.created_at)}</td><td><Tag tone={STATUS[b.status]?.tone}>{STATUS[b.status]?.label ?? b.status}</Tag></td></tr>)}
          </Table>
        )}</Load>
      </Section>
    </>
  )
}

export function ImportReview() {
  const { id } = importRoute.useParams()
  const refresh = useRefresh()
  const query = useApi<Batch & { items: ImportLine[] }>(`/imports/${id}`, { refetchInterval: (d) => (d?.status === "processing" ? 2500 : false) })
  const [editing, setEditing] = useState<ImportLine | null>(null)
  const [skip, setSkip] = useState(false)
  const [filter, setFilter] = useState("")
  const commit = useMutation({ mutationFn: () => api(`/imports/${id}/commit`, { body: { ignore_review: skip } }), onSuccess: refresh })
  const discard = useMutation({ mutationFn: () => api(`/imports/${id}/discard`, { method: "POST" }), onSuccess: refresh })
  const edit = useMutation({
    mutationFn: ({ item, accept, data }: { item: number; accept: boolean; data?: MovementBody }) => api(`/imports/${id}/items/${item}`, { method: "PATCH", body: { accept, data: data ?? null } }),
    onSuccess: async () => { setEditing(null); await refresh() },
  })
  return (
    <Load query={query}>{(b) => {
      const open = b.status === "pending" || (b.status === "failed" && b.layout === "cotahist")
      const review = b.counts.review ?? 0
      const fresh = b.counts.new ?? 0
      const rows = b.items.filter((i) => !filter || i.status === filter)
      return (
        <>
          <PageHeader title={b.filename} lead={`${b.layout_label}, enviado em ${dateTime(b.created_at)}`}><Tag tone={STATUS[b.status]?.tone}>{STATUS[b.status]?.label}</Tag></PageHeader>
          {b.layout === "cotahist" ? (
            <Section title="Cotações encontradas">
              <p>{number(b.summary.prices)} preços de {number(b.summary.tickers)} códigos, de {date(b.summary.first)} a {date(b.summary.last)}.</p>
              {b.summary.error && <div className="mt-3"><Message tone="bad">{b.summary.error}</Message></div>}
              {b.status === "processing" && <p role="status" className="mt-3 text-tinta-2">Carregando as cotações e recalculando as análises. Pode sair desta tela.</p>}
            </Section>
          ) : (
            <Section title={`${b.items.length} linhas`} aside={
              <div className="flex flex-wrap gap-1" role="group" aria-label="Filtrar linhas">
                {["", ...Object.keys(b.counts)].map((s) => <button key={s} type="button" aria-pressed={filter === s} onClick={() => setFilter(s)} className="min-h-9 rounded-controle px-3 hover:bg-face aria-pressed:bg-face aria-pressed:font-semibold">{s ? `${LINE[s]?.label ?? s} (${b.counts[s]})` : "Todas"}</button>)}
              </div>}>
              <Table label="Linhas do arquivo" head={[{ label: "Linha", right: true }, { label: "Situação" }, { label: "Data" }, { label: "Tipo" }, { label: "Ativo" }, { label: "Quantidade", right: true }, { label: "Preço", right: true }, { label: "Valor", right: true }, { label: <span className="sr-only">Ações</span> }]}>
                {rows.slice(0, 500).map((i) => <Line key={i.id} i={i} open={b.status === "pending"} busy={edit.isPending} onEdit={() => { edit.reset(); setEditing(i) }} onSet={(accept) => edit.mutate({ item: i.id, accept })} />)}
              </Table>
              {rows.length > 500 && <p className="mt-3 text-sm text-tinta-2">Mostrando 500 de {number(rows.length)}. Use os filtros para ver as demais.</p>}
              {rows.length === 0 && <Empty title="Nenhuma linha nesta situação." />}
            </Section>
          )}
          {open && (
            <div className="sticky bottom-0 -mx-4 space-y-3 border-t bg-face p-4 sm:mx-0 sm:rounded-t-quadro">
              {review > 0 && <Checkbox checked={skip} onChange={(e) => setSkip(e.target.checked)} label={`Deixar de fora as ${review} linhas que pedem revisão`} hint="Sem marcar, é preciso corrigir, aceitar ou descartar cada uma." />}
              <ErrorMessage error={commit.error ?? discard.error ?? (editing ? null : edit.error)} />
              <div className="flex flex-wrap items-center justify-end gap-2">
                <Button onClick={() => discard.mutate()} busy={discard.isPending}>Descartar arquivo</Button>
                <Button variant="primary" busy={commit.isPending} disabled={b.layout !== "cotahist" && (fresh === 0 || (review > 0 && !skip))} onClick={() => commit.mutate()}>
                  {b.layout === "cotahist" ? "Carregar cotações" : fresh === 0 ? "Nada novo para registrar" : `Registrar ${number(fresh)} ${fresh === 1 ? "linha" : "linhas"}`}
                </Button>
              </div>
            </div>
          )}
          {b.status === "committed" && <Message tone="good" title={b.layout === "cotahist" ? "Cotações carregadas." : `${number(b.summary.movements ?? 0)} movimentações e ${number(b.summary.upcoming ?? 0)} proventos previstos registrados.`}><Link to="/carteira" className="elo">Ver posições</Link></Message>}
          {b.status === "discarded" && <Message>Este arquivo foi descartado e nada entrou na carteira. <Link to="/importar" className={buttonClass("quiet")}>Importar outro</Link></Message>}
          <Dialog open={!!editing} onClose={() => setEditing(null)} title={`Corrigir linha ${editing?.line ?? ""}`} wide>
            {editing && <>
              {editing.reason && <div className="mb-4"><Message tone="warn">{editing.reason}</Message></div>}
              {editing.raw && <details className="mb-4"><summary className="elo">Ver a linha original</summary><dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">{Object.entries(editing.raw).map(([k, v]) => <div key={k} className="contents"><dt className="text-tinta-2">{k}</dt><dd className="break-all">{String(v ?? "")}</dd></div>)}</dl></details>}
              <MovementForm initial={editing.data as Record<string, string | null>} submitLabel="Aceitar linha" busy={edit.isPending} error={edit.error} onSubmit={(data) => edit.mutate({ item: editing.id, accept: true, data })} />
            </>}
          </Dialog>
        </>
      )
    }}</Load>
  )
}
function Line({ i, open, busy, onEdit, onSet }: { i: ImportLine; open: boolean; busy: boolean; onEdit: () => void; onSet: (accept: boolean) => void }) {
  const d = i.data as Record<string, string | null>
  const gross = d.amount ?? d.net_amount ?? (d.quantity && d.unit_price ? String(Number(d.quantity) * Number(d.unit_price)) : null)
  const s = LINE[i.status]
  const name = <span className="sr-only"> linha {i.line}</span>
  return (
    <tr className={["duplicate", "ignored", "discarded"].includes(i.status) ? "text-tinta-2" : undefined}>
      <td className="text-right">{i.line}</td>
      <td><Tag tone={s?.tone}>{s?.label ?? i.status}</Tag>{i.reason && <span className="mt-1 block max-w-72 min-w-44 text-sm text-tinta-2">{i.reason}</span>}</td>
      <td className="whitespace-nowrap">{date(d.date ?? d.pay_date)}</td>
      <td>{d.kind ? (MOVE_LABEL[d.kind] ?? d.kind) : "não identificado"}{(i.data as { upcoming?: boolean }).upcoming && <span className="block text-sm text-tinta-2">previsto</span>}</td>
      <td className="font-semibold">{d.ticker ?? ""}</td>
      <td className="text-right">{d.quantity ? number(d.quantity, 8) : d.factor ? `fator ${number(d.factor, 8)}` : ""}</td>
      <td className="text-right whitespace-nowrap">{d.unit_price ? money(d.unit_price) : ""}</td>
      <td className="text-right whitespace-nowrap">{gross ? money(gross) : ""}</td>
      <td className="text-right whitespace-nowrap">{open && (i.status === "review" || i.status === "new") && <span className="inline-flex gap-3">
        <button type="button" className="elo min-h-9" onClick={onEdit}>Corrigir{name}</button>
        {i.status === "review" && d.kind && d.ticker && <button type="button" className="elo min-h-9" disabled={busy} onClick={() => onSet(true)}>Aceitar{name}</button>}
        <button type="button" className="elo min-h-9" disabled={busy} onClick={() => onSet(false)}>Descartar{name}</button>
      </span>}</td>
    </tr>
  )
}
