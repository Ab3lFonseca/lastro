import { useMutation } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { Button, ErrorMessage, Facts, Load, Message, PageHeader, Section, Table, Tag } from "@/components/ui"
import { api } from "@/lib/api"
import { date, dateTime, number } from "@/lib/format"
import { useApi, useRefresh } from "@/lib/queries"
import type { Sources } from "@/lib/types"

const STATUS: Record<string, { label: string; tone: "good" | "warn" | "bad" | "info" }> = {
  ok: { label: "Atualizada", tone: "good" }, unchanged: { label: "Sem mudança", tone: "good" }, partial: { label: "Parcial", tone: "warn" }, error: { label: "Falhou", tone: "bad" }, running: { label: "Em andamento", tone: "info" },
}
export function SourcesPage() {
  const query = useApi<Sources>("/sources", { refetchInterval: (d) => (d?.runs.some((r) => r.status === "running") ? 4000 : 30_000) })
  const refresh = useRefresh()
  const sync = useMutation({ mutationFn: (target: string) => api<{ queued: boolean }>(`/sources/sync?target=${target}`, { method: "POST" }), onSuccess: refresh })
  return (
    <>
      <PageHeader title="Fontes de dados" lead="Tudo que o sistema consulta, quando consultou e o que falhou. Uma falha nunca apaga o que já estava guardado." />
      {sync.data && <div className="mb-5"><Message tone="good" role="status">{sync.data.queued ? "Atualização na fila. O resultado aparece na tabela abaixo." : "Esta atualização já estava na fila."}</Message></div>}
      <ErrorMessage error={sync.error} />
      <Load query={query}>{(s) => (
        <>
          <Section title="Cotações">
            <div className="grid gap-6 md:grid-cols-2">
              <div>
                <h3 className="mb-1 text-base">brapi, automática</h3>
                <p className="text-tinta-2">{s.brapi.configured ? "Token configurado: atualiza os ativos da carteira e os acompanhados depois do fechamento." : "Sem token, só PETR4, VALE3, MGLU3 e ITUB4 têm cotação automática. O plano grátis cobre os demais: crie a conta no site deles e coloque LASTRO_BRAPI_TOKEN no arquivo .env."}</p>
                <p className="num mt-2">{number(s.brapi.calls)} de {number(s.brapi.limit)} consultas usadas neste mês</p>
                <div className="mt-1 h-2 max-w-80 bg-linha" aria-hidden><div className="h-2 bg-(--s1)" style={{ width: `${Math.min(100, (s.brapi.calls / s.brapi.limit) * 100)}%` }} /></div>
                <Button className="mt-3" busy={sync.isPending} onClick={() => sync.mutate("quotes")}>Atualizar cotações</Button>
              </div>
              <div>
                <h3 className="mb-1 text-base">B3, arquivo anual</h3>
                <p className="text-tinta-2">{s.b3_prices.tickers ? `${number(s.b3_prices.tickers)} códigos, de ${date(s.b3_prices.first)} a ${date(s.b3_prices.last)}.` : "Nenhum arquivo carregado. É o que permite dar nota a todos os ativos e fazer testes históricos."}</p>
                <ol className="mt-2 list-decimal space-y-1 pl-5 text-tinta-2"><li>No site da B3, abra <a className="elo" href="https://www.b3.com.br/pt_br/market-data-e-indices/servicos-de-dados/market-data/historico/mercado-a-vista/cotacoes-historicas/" target="_blank" rel="noreferrer">Cotações históricas</a>.</li><li>Baixe o arquivo do ano, sem descompactar.</li><li><Link to="/importar" className="elo">Importe o .zip aqui</Link>.</li></ol>
              </div>
            </div>
          </Section>
          <Section title="Dados públicos">
            <Facts items={[{ label: "Ativos", value: number(s.coverage.assets) }, { label: "Balanços", value: number(s.coverage.filings) }, { label: "Análises", value: number(s.coverage.analyses) }, ...["CDI", "IPCA", "USD"].map((k) => ({ label: k === "USD" ? "Dólar" : k, value: s.macro[k] ? `até ${date(s.macro[k])}` : "sem dado" }))]} />
            <div className="mt-4 flex flex-wrap gap-2 border-t pt-4"><Button busy={sync.isPending} onClick={() => sync.mutate("public")}>Atualizar balanços da CVM</Button><Button busy={sync.isPending} onClick={() => sync.mutate("macro")}>Atualizar CDI, IPCA e dólar</Button></div>
          </Section>
          <Section title="Última consulta a cada fonte">
            <Table label="Consultas" head={[{ label: "Fonte" }, { label: "Parte" }, { label: "Situação" }, { label: "Quando" }, { label: "Registros", right: true }, { label: "Detalhe" }]}>
              {s.runs.map((r) => <tr key={r.source + r.scope}><td className="whitespace-nowrap">{r.source}</td><td>{r.scope}</td><td><Tag tone={STATUS[r.status]?.tone}>{STATUS[r.status]?.label ?? r.status}</Tag></td><td className="whitespace-nowrap">{dateTime(r.finished_at)}</td><td className="text-right">{number(r.rows)}</td><td className="min-w-56 text-sm text-tinta-2">{r.message}</td></tr>)}
            </Table>
          </Section>
        </>
      )}</Load>
    </>
  )
}
