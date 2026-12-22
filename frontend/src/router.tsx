import type { QueryClient } from "@tanstack/react-query"
import { createRootRouteWithContext, createRoute, createRouter, lazyRouteComponent, Link, Outlet, redirect } from "@tanstack/react-router"
import { Layout } from "@/components/Layout"
import { Empty, ErrorMessage } from "@/components/ui"
import { authOptions } from "@/lib/queries"

const root = createRootRouteWithContext<{ client: QueryClient }>()({
  component: Outlet,
  notFoundComponent: () => <div className="p-8"><Empty title="Esta página não existe." action={<Link to="/" className="elo">Voltar ao painel</Link>} /></div>,
  errorComponent: ({ error }) => <div className="p-8"><ErrorMessage error={error} /></div>,
})
const login = createRoute({ getParentRoute: () => root, path: "/entrar", component: lazyRouteComponent(() => import("@/pages/Access"), "Login") })
const start = createRoute({ getParentRoute: () => root, path: "/comecar", component: lazyRouteComponent(() => import("@/pages/Access"), "Setup") })
const app = createRoute({
  getParentRoute: () => root, id: "app", component: Layout,
  beforeLoad: async ({ context, location }) => {
    const auth = await context.client.ensureQueryData(authOptions)
    if (!auth.configured) throw redirect({ to: "/comecar" })
    if (!auth.authenticated) throw redirect({ to: "/entrar", search: { de: location.pathname } as never })
  },
})
const text = (v: unknown) => (typeof v === "string" ? v : undefined)

export const welcomeRoute = createRoute({ getParentRoute: () => app, path: "/boas-vindas", component: lazyRouteComponent(() => import("@/pages/Welcome"), "Welcome") })
export const homeRoute = createRoute({ getParentRoute: () => app, path: "/", component: lazyRouteComponent(() => import("@/pages/Home"), "Home") })
export const holdingsRoute = createRoute({ getParentRoute: () => app, path: "/carteira", component: lazyRouteComponent(() => import("@/pages/Holdings"), "Holdings") })
export const movementsRoute = createRoute({
  getParentRoute: () => app, path: "/movimentacoes", component: lazyRouteComponent(() => import("@/pages/Movements"), "Movements"),
  validateSearch: (s: Record<string, unknown>): { ativo?: string; tipo?: string; pagina?: number; nova?: boolean } => ({
    ativo: text(s.ativo), tipo: text(s.tipo), pagina: Number(s.pagina) > 1 ? Number(s.pagina) : undefined, nova: s.nova === true || undefined,
  }),
})
export const importsRoute = createRoute({ getParentRoute: () => app, path: "/importar", component: lazyRouteComponent(() => import("@/pages/Imports"), "Imports") })
export const importRoute = createRoute({ getParentRoute: () => app, path: "/importar/$id", component: lazyRouteComponent(() => import("@/pages/Imports"), "ImportReview") })
export type AssetSearch = { q?: string; tipo?: string; setor?: string; ordem?: "score" | "ticker" | "dy"; pagina?: number }
export const assetsRoute = createRoute({
  getParentRoute: () => app, path: "/ativos", component: lazyRouteComponent(() => import("@/pages/Assets"), "Assets"),
  validateSearch: (s: Record<string, unknown>): AssetSearch => ({
    q: text(s.q), tipo: text(s.tipo), setor: text(s.setor),
    ordem: s.ordem === "ticker" || s.ordem === "dy" ? s.ordem : undefined, pagina: Number(s.pagina) > 1 ? Number(s.pagina) : undefined,
  }),
})
export const assetRoute = createRoute({ getParentRoute: () => app, path: "/ativos/$ticker", component: lazyRouteComponent(() => import("@/pages/Asset"), "AssetPage") })
export const compareRoute = createRoute({
  getParentRoute: () => app, path: "/comparar", component: lazyRouteComponent(() => import("@/pages/Compare"), "Compare"),
  validateSearch: (s: Record<string, unknown>): { ativos?: string } => ({ ativos: text(s.ativos)?.toUpperCase().replace(/[^A-Z0-9,]/g, "") }),
})
const historyRoute = createRoute({ getParentRoute: () => app, path: "/historico", component: lazyRouteComponent(() => import("@/pages/ScoreHistory"), "ScoreHistory") })
const methodologyRoute = createRoute({ getParentRoute: () => app, path: "/metodologia", component: lazyRouteComponent(() => import("@/pages/Methodology"), "MethodologyPage") })
const opportunitiesRoute = createRoute({ getParentRoute: () => app, path: "/oportunidades", component: lazyRouteComponent(() => import("@/pages/Opportunities"), "OpportunitiesPage") })
const simulatorRoute = createRoute({ getParentRoute: () => app, path: "/simulador", component: lazyRouteComponent(() => import("@/pages/Simulator"), "Simulator") })
const backtestRoute = createRoute({ getParentRoute: () => app, path: "/backtest", component: lazyRouteComponent(() => import("@/pages/Backtest"), "Backtest") })
const alertsRoute = createRoute({ getParentRoute: () => app, path: "/avisos", component: lazyRouteComponent(() => import("@/pages/Alerts"), "Alerts") })
const sourcesRoute = createRoute({ getParentRoute: () => app, path: "/fontes", component: lazyRouteComponent(() => import("@/pages/Sources"), "SourcesPage") })
const settingsRoute = createRoute({ getParentRoute: () => app, path: "/configuracoes", component: lazyRouteComponent(() => import("@/pages/Settings"), "SettingsPage") })

const tree = root.addChildren([
  login, start,
  app.addChildren([welcomeRoute, homeRoute, holdingsRoute, movementsRoute, importsRoute, importRoute, assetsRoute, assetRoute, compareRoute, historyRoute, methodologyRoute, opportunitiesRoute, simulatorRoute, backtestRoute, alertsRoute, sourcesRoute, settingsRoute]),
])
export const makeRouter = (client: QueryClient) => createRouter({ routeTree: tree, context: { client }, defaultPreload: false })
declare module "@tanstack/react-router" {
  interface Register { router: ReturnType<typeof makeRouter> }
}
