import { useState } from "react"
import { Field, Load, PageHeader, Section, Select, Table } from "@/components/ui"
import { indicator, percent } from "@/lib/format"
import { useApi } from "@/lib/queries"
import type { Methodology } from "@/lib/types"

/** Lê as mesmas regras que o cálculo usa: a página não pode divergir do que é aplicado. */
export function MethodologyPage() {
  const query = useApi<Methodology>("/methodology")
  const [sector, setSector] = useState("general")
  return (
    <>
      <PageHeader title="Metodologia" lead="Os critérios, pesos e faixas abaixo são os que o sistema aplica. Foram escolhidos por julgamento, não por ajuste estatístico ao passado." />
      <Load query={query}>{(m) => {
        const s = m.sectors.find((x) => x.code === sector)!
        const by = new Map(m.indicators.map((i) => [i.code, i]))
        const total = m.dimensions.filter((d) => s.rules.some((r) => r.dimension === d.code)).reduce((a, d) => a + d.weight, 0)
        return (
          <>
            <Section title="Como a nota é formada" aside={<span className="text-sm text-tinta-2">Versão {m.version}</span>}>
              <ol className="max-w-[75ch] list-decimal space-y-1 pl-5">
                <li>Cada indicador vira de 0 a 100 pontos pela faixa do setor. Entre dois valores da faixa, a pontuação é proporcional.</li>
                <li>Os pontos formam a nota de cada dimensão, pelo peso do critério.</li>
                <li>As dimensões formam a nota final, pelo peso da dimensão.</li>
                <li>Dado ausente não vale zero nem média: sai da conta e reduz a qualidade dos dados. Com menos de metade dos critérios, não há nota.</li>
              </ol>
            </Section>
            <Section title="Critérios por setor" aside={<Field label="Setor"><Select value={sector} onChange={(e) => setSector(e.target.value)}>{m.sectors.map((x) => <option key={x.code} value={x.code}>{x.label}</option>)}</Select></Field>}>
              {m.dimensions.map((d) => {
                const rules = s.rules.filter((r) => r.dimension === d.code)
                if (!rules.length) return null
                const sum = rules.reduce((a, r) => a + r.weight, 0)
                return (
                  <div key={d.code} className="mb-6 last:mb-0">
                    <h3 className="mb-1 text-base">{d.label} <span className="font-normal text-tinta-2">{percent(d.weight / total, 0)} da nota</span></h3>
                    <Table label={d.label} head={[{ label: "Critério" }, { label: "Peso", right: true }, { label: "Faixa: valor e pontos" }]}>
                      {rules.map((r) => <tr key={r.code}><td className="min-w-44">{by.get(r.code)?.label ?? r.code}</td><td className="text-right">{percent(r.weight / sum, 0)}</td><td className="text-sm">{r.curve.map(([x, y]) => `${indicator(x, by.get(r.code)?.unit ?? "").replace(/,0+(?=\D|$)/, "")} vale ${y}`).join("; ")}</td></tr>)}
                    </Table>
                  </div>
                )
              })}
              {Object.keys(s.not_applicable).length > 0 && <div className="mt-5 border-t pt-4"><h3 className="mb-1 text-base">Não se aplica a {s.label.toLowerCase()}</h3><ul className="list-disc space-y-1 pl-5 text-tinta-2">{Object.entries(s.not_applicable).map(([c, why]) => <li key={c}><span className="text-tinta">{by.get(c)?.label ?? c}:</span> {why}</li>)}</ul></div>}
            </Section>
            <Section title="Indicadores">
              <dl className="grid gap-x-8 gap-y-4 md:grid-cols-2">{m.indicators.map((i) => <div key={i.code}><dt className="font-semibold">{i.label}</dt><dd>{i.explanation}</dd><dd className="text-sm text-tinta-2">Cálculo: {i.formula}</dd></div>)}</dl>
            </Section>
          </>
        )
      }}</Load>
    </>
  )
}
