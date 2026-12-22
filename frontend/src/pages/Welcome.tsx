import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import { FileSpreadsheet, PencilLine } from "lucide-react"
import { useState } from "react"
import { Button, ErrorMessage, Field, Load, Message, NumberInput, PageHeader, Section } from "@/components/ui"
import { api } from "@/lib/api"
import { number, parseDecimal } from "@/lib/format"
import { authKey, useApi } from "@/lib/queries"
import type { Settings, Sources } from "@/lib/types"

/** Primeiros passos: o que o sistema já tem, para onde a pessoa quer ir e de onde vem a carteira. */
export function Welcome() {
  const client = useQueryClient()
  const navigate = useNavigate()
  const sources = useApi<Sources>("/sources", { refetchInterval: 15_000 })
  const [budget, setBudget] = useState("")
  const [goal, setGoal] = useState("")
  const save = useMutation({
    mutationFn: async (to: "/importar" | "/movimentacoes") => {
      const body: Settings = { theme: "system", monthly_budget: parseDecimal(budget), income_goal: parseDecimal(goal), onboarded: true }
      await api("/settings", { method: "PUT", body })
      return to
    },
    onSuccess: async (to) => {
      await client.resetQueries({ queryKey: authKey })
      if (to === "/importar") await navigate({ to })
      else await navigate({ to, search: { nova: true } })
    },
  })
  const bad = (v: string) => (v && parseDecimal(v) === null ? "Use um valor como 1.500,00." : null)
  const invalid = !!bad(budget) || !!bad(goal)
  return (
    <>
      <PageHeader title="Vamos montar sua carteira" lead="Dois valores opcionais e a origem das suas operações. Você muda tudo depois." />
      <Section title="Seus números">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Quanto pretende investir por mês" hint="Preenche o aporte e o simulador." error={bad(budget)}><NumberInput placeholder="1.000,00" value={budget} onChange={(e) => setBudget(e.target.value)} /></Field>
          <Field label="Renda passiva mensal que quer alcançar" error={bad(goal)}><NumberInput placeholder="5.000,00" value={goal} onChange={(e) => setGoal(e.target.value)} /></Field>
        </div>
      </Section>
      <Section title="De onde vêm suas operações">
        <div className="grid gap-6 sm:grid-cols-2">
          <div>
            <h3 className="mb-1 text-base">Importar arquivos</h3>
            <p className="mb-3 text-tinta-2">Planilhas da Área do Investidor da B3, notas de corretagem em PDF ou o nosso modelo CSV. Nada entra na carteira antes da sua conferência.</p>
            <Button variant="primary" disabled={invalid} busy={save.isPending} onClick={() => save.mutate("/importar")}><FileSpreadsheet aria-hidden className="size-4.5" /> Importar arquivos</Button>
          </div>
          <div>
            <h3 className="mb-1 text-base">Digitar as operações</h3>
            <p className="mb-3 text-tinta-2">Bom para carteiras pequenas. Você pode importar depois; o que já existe é reconhecido e não se repete.</p>
            <Button disabled={invalid} busy={save.isPending} onClick={() => save.mutate("/movimentacoes")}><PencilLine aria-hidden className="size-4.5" /> Digitar operações</Button>
          </div>
        </div>
        <div className="mt-4"><ErrorMessage error={save.error} /></div>
      </Section>
      <Section title="Dados públicos" bare>
        <Load query={sources}>{(s) => s.coverage.analyses > 0
          ? <Message tone="good">{number(s.coverage.filings)} balanços da CVM carregados e {number(s.coverage.analyses)} ativos com análise.</Message>
          : <Message>A primeira carga dos balanços da CVM está em andamento e leva cerca de 10 minutos, por causa do intervalo exigido entre pedidos. Você já pode usar o resto do sistema.</Message>}
        </Load>
      </Section>
    </>
  )
}
