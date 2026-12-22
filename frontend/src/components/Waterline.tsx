import { useCallback } from "react"
import { compactMoney, date, money, signedMoney } from "@/lib/format"
import type { History } from "@/lib/types"
import { Chart, line, type Colors } from "./Chart"

/**
 * Linha d'água: o capital aplicado é a superfície. Acima dela, a carteira vale mais do que custou;
 * abaixo, está submersa. A área pintada é o próprio ganho ou perda.
 */
export function WaterlineChart({ history: h }: { history: History }) {
  const estimated = h.estimated.at(-1) ?? []
  const option = useCallback((c: Colors) => {
    const value = h.value.map(Number)
    const invested = h.invested.map(Number)
    const fill = (name: string, data: number[], color: string) => ({
      name, data, type: "line", stack: "s", symbol: "none", silent: true, lineStyle: { width: 0 }, areaStyle: { color, opacity: 0.16 }, tooltip: { show: false },
    })
    return {
      legend: { data: ["Valor da carteira", "Capital aplicado"] },
      xAxis: { type: "category", data: h.dates.map(date), boundaryGap: false },
      yAxis: { type: "value", scale: true, axisLabel: { color: c.tinta2, formatter: (v: number) => compactMoney(v) } },
      tooltip: {
        formatter: (points: { dataIndex: number }[]) => {
          const i = points[0]?.dataIndex ?? 0
          const difference = value[i]! - invested[i]!
          return `<strong>${date(h.dates[i])}</strong><br>Carteira: ${money(value[i])}<br>Aplicado: ${money(invested[i])}<br>${difference < 0 ? "Abaixo" : "Acima"}: ${signedMoney(difference)}`
        },
      },
      series: [
        { ...fill("base", value.map((v, i) => Math.min(v, invested[i]!)), c.face), areaStyle: { opacity: 0 } },
        fill("ganho", value.map((v, i) => Math.max(v - invested[i]!, 0)), c.s1),
        fill("perda", value.map((v, i) => Math.max(invested[i]! - v, 0)), c.ruim),
        line("Capital aplicado", invested, c.tinta2, { lineStyle: { width: 1.5, color: c.tinta2, type: [6, 4] } }),
        line("Valor da carteira", value, c.s1),
      ],
    }
  }, [h])
  if (h.dates.length < 2) return <p className="text-tinta-2">O gráfico aparece a partir do segundo dia de carteira.</p>
  return <Chart label="Valor da carteira em relação ao capital aplicado" option={option} height={320}
    table={{ head: ["Data", "Carteira", "Aplicado", "Diferença"], rows: h.dates.map((d, i) => [date(d), money(h.value[i]), money(h.invested[i]), signedMoney(Number(h.value[i]) - Number(h.invested[i]))]).reverse() }}
    note={estimated.length > 0 ? `Sem cotação histórica, estes ativos contam pelo custo: ${estimated.join(", ")}.` : "Acima da linha tracejada, a carteira vale mais do que o capital aplicado."} />
}
