import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Link, Outlet, useNavigate, useRouterState } from "@tanstack/react-router"
import clsx from "clsx"
import { ArrowLeftRight, Bell, BookOpen, ChartNoAxesCombined, Database, FlaskConical, Gauge, History, LogOut, Menu, Scale, Search, Settings, ShoppingBasket, Upload, Wallet } from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { api } from "@/lib/api"
import { useApi } from "@/lib/queries"
import type { Notifications } from "@/lib/types"
import { Dialog } from "./ui"

const groups = [
  { label: "Carteira", items: [
    { to: "/", label: "Painel", icon: Gauge }, { to: "/carteira", label: "Posições", icon: Wallet },
    { to: "/movimentacoes", label: "Movimentações", icon: ArrowLeftRight }, { to: "/importar", label: "Importar", icon: Upload },
  ] },
  { label: "Análise", items: [
    { to: "/ativos", label: "Ativos", icon: Search }, { to: "/comparar", label: "Comparar", icon: Scale },
    { to: "/historico", label: "Histórico de notas", icon: History }, { to: "/metodologia", label: "Metodologia", icon: BookOpen },
  ] },
  { label: "Planejamento", items: [
    { to: "/oportunidades", label: "Aporte do mês", icon: ShoppingBasket }, { to: "/simulador", label: "Renda passiva", icon: ChartNoAxesCombined },
    { to: "/backtest", label: "Teste histórico", icon: FlaskConical },
  ] },
  { label: "Sistema", items: [
    { to: "/avisos", label: "Avisos", icon: Bell }, { to: "/fontes", label: "Fontes de dados", icon: Database }, { to: "/configuracoes", label: "Configurações", icon: Settings },
  ] },
] as const

function Brand() {
  return (
    <Link to="/" className="flex items-center gap-2.5 text-lg font-bold" style={{ fontStretch: "118%" }}>
      <img src="/icone.svg" alt="" className="size-7" /> Lastro
    </Link>
  )
}
function NavList({ unread, onPick }: { unread: number; onPick?: () => void }) {
  const client = useQueryClient()
  const navigate = useNavigate()
  const logout = useMutation({
    mutationFn: () => api("/auth/logout", { method: "POST" }),
    onSuccess: () => { client.clear(); navigate({ to: "/entrar" }) },
  })
  return (
    <div className="flex flex-col gap-5">
      {groups.map((g) => (
        <div key={g.label}>
          <p className="mb-1 px-2.5 text-sm text-tinta-2">{g.label}</p>
          <ul>
            {g.items.map((i) => (
              <li key={i.to}>
                <Link to={i.to} onClick={onPick} activeOptions={{ exact: i.to === "/" }}
                  className="flex min-h-9 items-center gap-2.5 rounded-controle px-2.5 hover:bg-sulco aria-[current=page]:bg-agua-clara aria-[current=page]:font-semibold max-lg:min-h-11">
                  <i.icon aria-hidden className="size-4.5 text-tinta-2" />
                  {i.label}
                  {i.to === "/avisos" && unread > 0 && <span className="num ml-auto rounded-full bg-agua px-2 text-sm font-semibold text-sobre-agua">{unread}<span className="sr-only"> não lidos</span></span>}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      ))}
      <button type="button" className="flex min-h-9 items-center gap-2.5 rounded-controle px-2.5 text-left hover:bg-sulco max-lg:min-h-11" onClick={() => logout.mutate()}>
        <LogOut aria-hidden className="size-4.5 text-tinta-2" /> Sair
      </button>
    </div>
  )
}

export function Layout() {
  const [menu, setMenu] = useState(false)
  const unread = useApi<Notifications>("/notifications?unread=true", { refetchInterval: 120_000 }).data?.unread ?? 0
  const path = useRouterState({ select: (s) => s.location.pathname })
  const main = useRef<HTMLElement>(null)
  const first = useRef(true)
  useEffect(() => {
    // Ao trocar de tela, o foco vai para o conteúdo novo; o leitor de tela anuncia a página.
    if (first.current) first.current = false
    else main.current?.focus({ preventScroll: true })
    window.scrollTo(0, 0)
  }, [path])
  return (
    <div className="lg:grid lg:grid-cols-[15rem_minmax(0,1fr)]">
      <a href="#conteudo" className="sr-only focus:not-sr-only focus:fixed focus:z-50 focus:m-2 focus:bg-face focus:p-3">Ir para o conteúdo</a>
      <nav aria-label="Principal" className="sticky top-0 hidden h-dvh flex-col gap-6 overflow-y-auto border-r bg-face px-3 py-5 lg:flex">
        <div className="px-2.5"><Brand /></div>
        <NavList unread={unread} />
      </nav>
      <div className="sticky top-0 z-30 flex min-h-14 items-center justify-between border-b bg-face px-4 lg:hidden">
        <Brand />
        <button type="button" className="relative flex min-h-11 items-center gap-2 rounded-controle px-3 font-medium hover:bg-sulco" onClick={() => setMenu(true)}>
          <Menu aria-hidden className="size-5" /> Menu
          {unread > 0 && <span className="size-2 rounded-full bg-agua"><span className="sr-only">Há avisos não lidos</span></span>}
        </button>
      </div>
      <Dialog open={menu} onClose={() => setMenu(false)} title="Menu"><nav aria-label="Menu"><NavList unread={unread} onPick={() => setMenu(false)} /></nav></Dialog>
      <main id="conteudo" ref={main} tabIndex={-1} className={clsx("mx-auto w-full max-w-6xl min-w-0 px-4 py-6 outline-none sm:px-8 lg:py-9")}>
        <Outlet />
      </main>
    </div>
  )
}
