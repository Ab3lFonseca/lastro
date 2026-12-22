/** Valores monetários chegam como texto decimal. Viram Number só para exibir, nunca para recalcular. */
export type Num = string | number | null | undefined

const L = "pt-BR"
const cache = new Map<string, Intl.NumberFormat>()
function nf(options: Intl.NumberFormatOptions) {
  const key = JSON.stringify(options)
  let f = cache.get(key)
  if (!f) cache.set(key, (f = new Intl.NumberFormat(L, options)))
  return f
}
export const NONE = "sem dado"
const val = (v: Num) => (v === null || v === undefined || v === "" || !Number.isFinite(Number(v)) ? null : Number(v))

export function money(v: Num, digits = 2) {
  const n = val(v)
  return n === null ? NONE : nf({ style: "currency", currency: "BRL", minimumFractionDigits: digits, maximumFractionDigits: digits }).format(n)
}
export function compactMoney(v: Num) {
  const n = val(v)
  if (n === null) return NONE
  return Math.abs(n) < 10_000 ? money(n, 0) : nf({ style: "currency", currency: "BRL", notation: "compact", maximumFractionDigits: 1 }).format(n)
}
export function number(v: Num, max = 2, min = 0) {
  const n = val(v)
  return n === null ? NONE : nf({ maximumFractionDigits: max, minimumFractionDigits: min }).format(n)
}
export function percent(v: Num, digits = 1) {
  const n = val(v)
  return n === null ? NONE : nf({ style: "percent", minimumFractionDigits: digits, maximumFractionDigits: digits }).format(n)
}
export function signedPercent(v: Num, digits = 1) {
  const n = val(v)
  if (n === null) return NONE
  return nf({ style: "percent", minimumFractionDigits: digits, maximumFractionDigits: digits, signDisplay: "exceptZero" }).format(n)
}
export function signedMoney(v: Num) {
  const n = val(v)
  return n === null ? NONE : nf({ style: "currency", currency: "BRL", signDisplay: "exceptZero" }).format(n)
}
export function date(v: string | null | undefined) {
  if (!v) return NONE
  const [y, m, d] = v.slice(0, 10).split("-")
  return `${d}/${m}/${y}`
}
export function monthYear(v: string) {
  const [y, m] = v.split("-")
  return `${m}/${y}`
}
export function dateTime(v: string | null | undefined) {
  if (!v) return NONE
  return new Intl.DateTimeFormat(L, { dateStyle: "short", timeStyle: "short" }).format(new Date(v))
}
/** Formata um indicador conforme a unidade declarada na metodologia. */
export function indicator(v: Num, unit: string) {
  if (val(v) === null) return NONE
  if (unit === "R$") return compactMoney(v)
  if (unit === "%") return percent(v)
  if (unit === "% a.a.") return `${percent(v)} a.a.`
  if (unit === "x") return `${number(v, 2, 2)}x`
  return `${number(v)} ${unit}`.trim()
}
/** "1.234,56" → "1234.56", sem passar por ponto flutuante. Devolve null se não for número. */
export function parseDecimal(input: string): string | null {
  const t = input.replace(/R\$|\s/g, "")
  if (!t) return null
  let clean: string
  if (t.includes(",")) {
    if (!/^-?(\d{1,3}(\.\d{3})+|\d+),\d*$/.test(t)) return null
    clean = t.replaceAll(".", "").replace(",", ".")
  } else if (/^-?\d{1,3}(\.\d{3})+$/.test(t)) {
    // Sem vírgula, ponto a cada três dígitos é separador de milhar.
    clean = t.replaceAll(".", "")
  } else {
    clean = t
  }
  return /^-?\d+(\.\d*)?$/.test(clean) ? clean.replace(/\.$/, "") : null
}
/** "7,5" (por cento) → "0.075", deslocando a vírgula sem arredondar. */
export function parsePercent(input: string): string | null {
  const d = parseDecimal(input.replace("%", ""))
  if (d === null) return null
  const sign = d.startsWith("-") ? "-" : ""
  const [i = "0", f = ""] = d.replace("-", "").split(".")
  const digits = i.padStart(3, "0")
  return `${sign}${digits.slice(0, -2)}.${digits.slice(-2)}${f}`.replace(/^(-?)0+(?=\d)/, "$1")
}
export const toInput = (v: Num) => (val(v) === null ? "" : nf({ maximumFractionDigits: 8, useGrouping: false }).format(Number(v)))
export const percentInput = (v: Num) => (val(v) === null ? "" : nf({ maximumFractionDigits: 4, useGrouping: false }).format(Number(v) * 100))
export function todayISO() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`
}
