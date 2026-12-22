import { BarChart, LineChart } from "echarts/charts"
import { AriaComponent, GridComponent, LegendComponent, MarkLineComponent, TooltipComponent } from "echarts/components"
import * as echarts from "echarts/core"
import type { EChartsCoreOption } from "echarts/core"
import { SVGRenderer } from "echarts/renderers"
import { useEffect, useRef, useState, type ReactNode } from "react"
import { useTheme } from "@/lib/theme"
import { Table } from "./ui"

echarts.use([LineChart, BarChart, GridComponent, TooltipComponent, LegendComponent, MarkLineComponent, AriaComponent, SVGRenderer])

export type Colors = Record<"face" | "tinta" | "tinta2" | "linha" | "grade" | "s1" | "s2" | "s3" | "s4" | "ruim" | "agua", string>
function colors(): Colors {
  const css = getComputedStyle(document.documentElement)
  const get = (n: string) => css.getPropertyValue(n).trim()
  return { face: get("--face"), tinta: get("--tinta"), tinta2: get("--tinta-2"), linha: get("--linha"), grade: get("--grade"),
    s1: get("--s1"), s2: get("--s2"), s3: get("--s3"), s4: get("--s4"), ruim: get("--ruim"), agua: get("--agua") }
}
export const line = (name: string, data: unknown[], color: string, extra: object = {}) => ({
  name, data, type: "line", showSymbol: false, symbol: "circle", symbolSize: 8, lineStyle: { width: 2, color, cap: "round", join: "round" },
  itemStyle: { color, borderWidth: 2 }, emphasis: { disabled: true }, connectNulls: false, ...extra,
})
export const bar = (name: string, data: unknown[], color: string, extra: object = {}) => ({
  name, data, type: "bar", barMaxWidth: 24, itemStyle: { color, borderRadius: [4, 4, 0, 0] }, emphasis: { disabled: true }, ...extra,
})

/** Gráfico com dica ao apontar e a mesma informação em tabela, para leitor de tela, impressão ou conferência. */
export function Chart({ label, option, table, height = 300, note }: {
  label: string
  option: (c: Colors) => EChartsCoreOption
  table: { head: string[]; rows: ReactNode[][] }
  height?: number
  note?: ReactNode
}) {
  const box = useRef<HTMLDivElement>(null)
  const chart = useRef<echarts.ECharts | null>(null)
  const theme = useTheme()
  const [asTable, setAsTable] = useState(false)

  useEffect(() => {
    if (asTable || !box.current) return
    const instance = echarts.init(box.current, null, { renderer: "svg", locale: "PT-br" })
    chart.current = instance
    const observer = new ResizeObserver(() => instance.resize())
    observer.observe(box.current)
    return () => {
      observer.disconnect()
      instance.dispose()
      chart.current = null
    }
  }, [asTable])

  useEffect(() => {
    if (!chart.current) return
    const c = colors()
    const own = option(c) as Record<string, object | object[] | undefined>
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches
    const axis = { axisLine: { lineStyle: { color: c.linha } }, axisTick: { show: false }, axisLabel: { color: c.tinta2, hideOverlap: true }, splitLine: { lineStyle: { color: c.grade } } }
    chart.current.setOption({
      animation: !still, animationDuration: 350,
      textStyle: { fontFamily: "Archivo Variable, system-ui, sans-serif", color: c.tinta },
      ...own,
      grid: { left: 8, right: 12, top: own.legend ? 36 : 12, bottom: 4, containLabel: true, ...own.grid },
      tooltip: { trigger: "axis", backgroundColor: c.face, borderColor: c.linha, textStyle: { color: c.tinta, fontSize: 13 }, axisPointer: { lineStyle: { color: c.tinta2 } }, confine: true, ...own.tooltip },
      legend: own.legend ? { top: 0, left: 0, icon: "roundRect", itemWidth: 14, itemHeight: 4, textStyle: { color: c.tinta }, ...own.legend } : undefined,
      xAxis: { ...axis, splitLine: { show: false }, ...own.xAxis },
      yAxis: { ...axis, axisLine: { show: false }, ...own.yAxis },
    }, { notMerge: true })
  }, [option, theme, asTable])

  return (
    <figure className="min-w-0">
      {asTable ? (
        <div className="max-h-96 overflow-y-auto">
          <Table label={label} head={table.head.map((h, i) => ({ label: h, right: i > 0 }))}>
            {table.rows.map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j} className={j ? "text-right whitespace-nowrap" : "whitespace-nowrap"}>{v}</td>)}</tr>)}
          </Table>
        </div>
      ) : (
        <div ref={box} role="img" aria-label={`${label}. Os mesmos dados estão disponíveis em tabela.`} style={{ height }} />
      )}
      <figcaption className="mt-2 flex flex-wrap items-baseline justify-between gap-2 text-sm text-tinta-2">
        <span className="max-w-[75ch]">{note}</span>
        <button type="button" className="elo nao-imprimir min-h-6" onClick={() => setAsTable(!asTable)}>{asTable ? "Ver gráfico" : "Ver tabela"}</button>
      </figcaption>
    </figure>
  )
}
