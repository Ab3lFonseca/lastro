import { money, percent } from "@/lib/format"
import type { Group } from "@/lib/types"

/** Participações em barras: comparar comprimentos é mais fácil do que comparar fatias. */
export function Shares({ items, label }: { items: Group[]; label: (key: string) => string }) {
  if (!items.length) return <p className="text-tinta-2">Aparece quando houver cotação dos seus ativos.</p>
  return (
    <ul className="space-y-3">
      {items.map((i) => (
        <li key={i.key}>
          <div className="flex items-baseline justify-between gap-3"><span>{label(i.key)}</span><span className="num whitespace-nowrap"><span className="font-semibold">{percent(i.weight)}</span> <span className="text-tinta-2">{money(i.value, 0)}</span></span></div>
          <div className="mt-1 h-2 rounded-r-[3px] bg-(--s1)" style={{ width: `${Math.max(Number(i.weight) * 100, 0.5)}%` }} />
        </li>
      ))}
    </ul>
  )
}
