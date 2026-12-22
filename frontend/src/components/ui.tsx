import type { UseQueryResult } from "@tanstack/react-query"
import clsx from "clsx"
import { AlertTriangle, CheckCircle2, CircleHelp, Info, OctagonAlert, X } from "lucide-react"
import { Dialog as RDialog, Popover } from "radix-ui"
import { createContext, useContext, useId, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from "react"
import { ApiError } from "@/lib/api"

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "plain" | "quiet" | "danger"; busy?: boolean }
export const buttonClass = (variant: ButtonProps["variant"] = "plain") =>
  clsx(
    "inline-flex min-h-10 items-center justify-center gap-2 rounded-controle px-3.5 font-medium transition-colors disabled:opacity-55",
    variant === "primary" && "bg-agua text-sobre-agua hover:bg-agua-forte",
    variant === "plain" && "border border-linha bg-face hover:bg-sulco",
    variant === "quiet" && "text-agua hover:bg-agua-clara",
    variant === "danger" && "bg-ruim-fundo text-ruim hover:brightness-95",
  )
export function Button({ variant, busy, className, children, disabled, type = "button", ...rest }: ButtonProps) {
  return (
    <button type={type} className={clsx(buttonClass(variant), className)} disabled={disabled || busy} aria-busy={busy || undefined} {...rest}>
      {children}
    </button>
  )
}

const FieldContext = createContext<{ id: string; describedBy?: string; invalid: boolean } | null>(null)
export function Field({ label, hint, error, children, className }: { label: ReactNode; hint?: ReactNode; error?: string | null; children: ReactNode; className?: string }) {
  const id = useId()
  const describedBy = [hint && `${id}-h`, error && `${id}-e`].filter(Boolean).join(" ") || undefined
  return (
    <div className={clsx("flex min-w-0 flex-col gap-1", className)}>
      <label htmlFor={id} className="font-medium">{label}</label>
      <FieldContext value={{ id, describedBy, invalid: !!error }}>{children}</FieldContext>
      {hint && <p id={`${id}-h`} className="text-sm text-tinta-2">{hint}</p>}
      {error && <p id={`${id}-e`} className="text-sm text-ruim">{error}</p>}
    </div>
  )
}
const control = "min-h-10 w-full rounded-controle border border-linha bg-face px-3 text-tinta aria-invalid:border-ruim disabled:opacity-60"
function useField() {
  const f = useContext(FieldContext)
  return f ? { id: f.id, "aria-describedby": f.describedBy, "aria-invalid": f.invalid || undefined } : {}
}
export function Input({ className, ...rest }: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...useField()} className={clsx(control, className)} {...rest} />
}
/** Campo numérico em formato brasileiro, com teclado decimal e unidade visível. */
export function NumberInput({ unit, className, ...rest }: InputHTMLAttributes<HTMLInputElement> & { unit?: string }) {
  return (
    <span className="relative block">
      <input {...useField()} inputMode="decimal" autoComplete="off" className={clsx(control, "num", unit && "pr-14", className)} {...rest} />
      {unit && <span aria-hidden className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-tinta-2">{unit}</span>}
    </span>
  )
}
export function Select({ className, ...rest }: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...useField()} className={clsx(control, className)} {...rest} />
}
export function Checkbox({ label, hint, ...rest }: InputHTMLAttributes<HTMLInputElement> & { label: ReactNode; hint?: ReactNode }) {
  return (
    <label className="flex min-h-10 items-start gap-2.5 py-1.5">
      <input type="checkbox" className="mt-0.5 size-5 shrink-0 accent-(--agua)" {...rest} />
      <span>{label}{hint && <span className="block text-sm text-tinta-2">{hint}</span>}</span>
    </label>
  )
}

export function PageHeader({ title, children, lead }: { title: ReactNode; children?: ReactNode; lead?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
      <div className="min-w-0">
        <h1 className="text-[1.75rem]">{title}</h1>
        {lead && <p className="mt-1 max-w-[70ch] text-tinta-2">{lead}</p>}
      </div>
      {children && <div className="flex flex-wrap gap-2">{children}</div>}
    </header>
  )
}
export function Section({ title, aside, children, className, bare }: { title: ReactNode; aside?: ReactNode; children: ReactNode; className?: string; bare?: boolean }) {
  return (
    <section className={clsx("mb-8 min-w-0", className)}>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg">{title}</h2>
        {aside}
      </div>
      {bare ? children : <div className="rounded-quadro bg-face p-4 sm:p-5">{children}</div>}
    </section>
  )
}

const tones = {
  info: { icon: Info, box: "bg-agua-clara", mark: "text-agua" },
  good: { icon: CheckCircle2, box: "bg-bom-fundo", mark: "text-bom" },
  warn: { icon: AlertTriangle, box: "bg-alerta-fundo", mark: "text-alerta" },
  bad: { icon: OctagonAlert, box: "bg-ruim-fundo", mark: "text-ruim" },
}
export function Message({ tone = "info", title, children, role }: { tone?: keyof typeof tones; title?: ReactNode; children?: ReactNode; role?: "alert" | "status" }) {
  const t = tones[tone]
  return (
    <div role={role} className={clsx("flex gap-3 rounded-quadro p-3.5", t.box)}>
      <t.icon aria-hidden className={clsx("mt-0.5 size-5 shrink-0", t.mark)} />
      <div className="min-w-0 max-w-[75ch]">{title && <p className="font-semibold">{title}</p>}{children}</div>
    </div>
  )
}
export function ErrorMessage({ error }: { error: unknown }) {
  if (!error) return null
  const fields = error instanceof ApiError ? error.fields : []
  return (
    <Message tone="bad" role="alert" title={error instanceof Error ? error.message : "Algo falhou."}>
      {fields.length > 0 && <ul className="list-disc pl-5">{fields.map((f) => <li key={f.field}>{f.field}: {f.message}</li>)}</ul>}
    </Message>
  )
}
export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="py-6">
      <p className="text-lg font-semibold">{title}</p>
      {children && <div className="mt-1 max-w-[65ch] text-tinta-2">{children}</div>}
      {action && <div className="mt-4 flex flex-wrap gap-2">{action}</div>}
    </div>
  )
}

const levels: Record<string, keyof typeof tones> = {
  "qualidade:alta": "good", "qualidade:média": "warn", "qualidade:baixa": "bad",
  "risco:baixo": "good", "risco:médio": "warn", "risco:alto": "bad",
}
/** Nível com ícone e texto: a cor nunca é a única pista. */
export function LevelTag({ about, level }: { about: "qualidade" | "risco"; level: string | null | undefined }) {
  if (!level) return <span className="text-tinta-2">sem dado</span>
  const tone = levels[`${about}:${level}`]
  if (!tone) return <span>{level}</span>
  const t = tones[tone]
  return <span className={clsx("inline-flex items-center gap-1.5 whitespace-nowrap", t.mark)}><t.icon aria-hidden className="size-4" />{level}</span>
}
export function Tag({ children, tone }: { children: ReactNode; tone?: keyof typeof tones }) {
  return <span className={clsx("inline-block rounded-[3px] px-1.5 py-0.5 text-sm font-medium whitespace-nowrap", tone ? `${tones[tone].box} ${tones[tone].mark}` : "bg-sulco text-tinta-2")}>{children}</span>
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={clsx("animate-pulse rounded-controle bg-linha/60", className)} />
}
export function Load<T>({ query, skeleton, children }: { query: UseQueryResult<T>; skeleton?: ReactNode; children: (data: T) => ReactNode }) {
  if (query.data !== undefined)
    return (
      <>
        {query.isError && <div className="mb-3"><Message tone="warn" role="status">Não foi possível atualizar. Você está vendo os últimos dados carregados.</Message></div>}
        {children(query.data)}
      </>
    )
  if (query.isError)
    return <div className="flex flex-col items-start gap-3"><ErrorMessage error={query.error} /><Button onClick={() => query.refetch()}>Tentar de novo</Button></div>
  return <div role="status" aria-label="Carregando">{skeleton ?? <div className="space-y-3"><Skeleton className="h-6 w-1/3" /><Skeleton className="h-40" /></div>}</div>
}

export function Dialog({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  return (
    <RDialog.Root open={open} onOpenChange={(v) => !v && onClose()}>
      <RDialog.Portal>
        <RDialog.Overlay className="fixed inset-0 z-40 bg-[#0c1721]/55" />
        <RDialog.Content aria-describedby={undefined} className={clsx("fixed inset-x-0 bottom-0 z-50 max-h-[92dvh] overflow-y-auto rounded-t-quadro bg-face p-5 sm:inset-auto sm:top-1/2 sm:left-1/2 sm:w-[calc(100vw-3rem)] sm:-translate-1/2 sm:rounded-quadro", wide ? "sm:max-w-3xl" : "sm:max-w-xl")}>
          <div className="mb-4 flex items-start justify-between gap-4">
            <RDialog.Title className="text-xl">{title}</RDialog.Title>
            <RDialog.Close className="grid size-10 shrink-0 place-items-center rounded-controle hover:bg-sulco" aria-label="Fechar"><X className="size-5" /></RDialog.Close>
          </div>
          {children}
        </RDialog.Content>
      </RDialog.Portal>
    </RDialog.Root>
  )
}
/** Explicação sob demanda. É popover, e não dica ao passar o mouse, para funcionar no toque e no teclado. */
export function Explain({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Popover.Root>
      <Popover.Trigger className="inline-grid size-6 place-items-center rounded-full align-middle text-tinta-2 hover:text-agua" aria-label={`O que é ${label}`}><CircleHelp aria-hidden className="size-4" /></Popover.Trigger>
      <Popover.Portal>
        <Popover.Content sideOffset={4} collisionPadding={12} className="z-50 max-w-80 rounded-quadro border border-linha bg-face p-3.5 text-sm shadow-lg">{children}</Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}

/** Tabela rolável só quando necessário; a região recebe foco para rolar pelo teclado. */
export function Table({ label, head, children, className }: { label: string; head: { label: ReactNode; right?: boolean }[]; children: ReactNode; className?: string }) {
  return (
    <div className={clsx("relative -mx-4 overflow-x-auto px-4 sm:-mx-5 sm:px-5", className)} role="region" aria-label={label} tabIndex={0}>
      <table className="w-full border-collapse text-left">
        <thead><tr className="border-b border-linha text-sm text-tinta-2">{head.map((h, i) => <th key={i} scope="col" className={clsx("py-2 pr-4 font-medium whitespace-nowrap last:pr-0", h.right && "text-right")}>{h.label}</th>)}</tr></thead>
        <tbody className="[&>tr]:border-b [&>tr]:border-grade [&>tr:last-child]:border-0 [&_td]:py-2.5 [&_td]:pr-4 [&_td:last-child]:pr-0">{children}</tbody>
      </table>
    </div>
  )
}
/** Sinal por cor e por símbolo (+/−), nunca só por cor. */
export function Delta({ value, children }: { value: string | number | null | undefined; children: ReactNode }) {
  const n = value === null || value === undefined ? 0 : Number(value)
  return <span className={clsx("whitespace-nowrap", n > 0 && "text-bom", n < 0 && "text-ruim")}>{children}</span>
}
export function Facts({ items }: { items: { label: ReactNode; value: ReactNode; note?: ReactNode }[] }) {
  return (
    <dl className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-3 lg:flex lg:flex-wrap lg:gap-x-10">
      {items.map((i, n) => (
        <div key={n} className="min-w-0">
          <dt className="text-sm text-tinta-2">{i.label}</dt>
          <dd className="num text-lg font-semibold">{i.value}</dd>
          {i.note && <dd className="text-sm text-tinta-2">{i.note}</dd>}
        </div>
      ))}
    </dl>
  )
}
