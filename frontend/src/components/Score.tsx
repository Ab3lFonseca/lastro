import clsx from "clsx"
import { number } from "@/lib/format"
import type { Num } from "@/lib/format"

/**
 * Régua de calado: a escala pintada no casco que mostra até onde o navio afunda.
 * Aqui mostra até onde a nota chega, com marcas a cada 20 pontos.
 */
export function DraftGauge({ score, size = "md" }: { score: number; size?: "sm" | "md" }) {
  const at = Math.max(0, Math.min(100, score))
  return (
    <div aria-hidden className={clsx("relative w-full", size === "sm" ? "h-2" : "h-4")}>
      <div className="absolute inset-x-0 bottom-0 h-2 rounded-[2px] bg-linha" />
      <div className="absolute bottom-0 left-0 h-2 rounded-l-[2px] bg-agua" style={{ width: `${at}%` }} />
      {[20, 40, 60, 80].map((m) => <span key={m} className="absolute bottom-0 h-2 w-0.5 bg-face" style={{ left: `calc(${m}% - 1px)` }} />)}
      {size === "md" && <span className="absolute bottom-0 h-4 w-0.5 bg-tinta" style={{ left: `calc(${at}% - 1px)` }} />}
    </div>
  )
}
export function Score({ value, partial }: { value: Num; partial?: Num }) {
  if (value !== null && value !== undefined)
    return <span className="inline-flex items-center gap-2"><span className="num w-7 text-right font-semibold">{number(value, 0)}</span><span className="w-14"><DraftGauge score={Number(value)} size="sm" /></span></span>
  if (partial !== null && partial !== undefined)
    return <span className="whitespace-nowrap text-tinta-2" title="Sem preço: a nota cobre só os fundamentos">parcial {number(partial, 0)}</span>
  return <span className="whitespace-nowrap text-tinta-2">sem nota</span>
}
