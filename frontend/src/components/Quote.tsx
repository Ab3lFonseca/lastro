import { date, dateTime, money, signedPercent } from "@/lib/format"
import type { Quote } from "@/lib/types"
import { Delta, Tag } from "./ui"

const SOURCES: Record<string, string> = { b3: "arquivo B3", brapi: "brapi", manual: "informado por você" }
/** Preço sempre acompanhado da data: preço antigo não pode passar por atual. */
export function Price({ quote, long }: { quote: Quote; long?: boolean }) {
  if (!quote) return <span className="text-tinta-2">sem cotação</span>
  if (!long)
    return (
      <span className="whitespace-nowrap">
        <span className="num">{money(quote.price)}</span>
        <span className="block text-sm text-tinta-2">{quote.stale && <span className="text-alerta">antiga, </span>}{date(quote.date).slice(0, 5)}</span>
      </span>
    )
  return (
    <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
      <span className="num text-2xl font-semibold">{money(quote.price)}</span>
      {quote.change !== null && <Delta value={quote.change}>{signedPercent(quote.change, 2)}</Delta>}
      <span className="text-tinta-2">em {quote.quoted_at ? dateTime(quote.quoted_at) : date(quote.date)}, {SOURCES[quote.source] ?? quote.source}</span>
      {quote.stale && <Tag tone="warn">Cotação antiga</Tag>}
    </div>
  )
}
