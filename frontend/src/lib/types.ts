import type { Num } from "./format"

export type Level = "alta" | "média" | "baixa"
export type RiskLevel = "alto" | "médio" | "baixo"
export type Settings = { theme: "system" | "light" | "dark"; monthly_budget: Num; income_goal: Num; onboarded: boolean }
export type AuthStatus = { configured: boolean; authenticated: boolean; name: string | null; settings: Partial<Settings> | null }

export type Quote = { price: Num; date: string; quoted_at: string | null; source: string; stale: boolean; change: Num } | null

export type Position = {
  ticker: string; name: string; kind: string; sector: string; quantity: Num; average_price: Num; cost: Num
  price: Num; price_date: string | null; price_source: string | null; price_stale: boolean | null; day_change: Num
  market_value: Num; unrealized: Num; unrealized_pct: Num; realized: Num; income: Num; income_12m: Num
  yield_on_cost: Num; total_return: Num; total_return_pct: Num; weight: Num
}
export type Group = { key: string; value: Num; weight: Num }
export type Portfolio = {
  positions: Position[]
  closed: { ticker: string; realized: Num; income: Num }[]
  totals: {
    cost: Num; market_value: Num; unrealized: Num; unrealized_pct: Num; realized: Num; income: Num; income_12m: Num
    yield_on_cost: Num; irr: Num; unpriced: string[]; stale: string[]; oldest_price: string | null; newest_price: string | null
  }
  allocation: { sector: Group[]; kind: Group[] }
  concentration: { largest: Num; top5: Num; effective_assets: Num } | null
}
export type History = {
  dates: string[]; value: string[]; invested: string[]; income: string[]; twr: string[]; estimated: string[][]
  benchmarks: Record<"CDI" | "IPCA" | "BOVA11", (string | null)[]>
}
export type Income = {
  months: { month: string; amount: Num }[]
  by_asset: { ticker: string; amount: Num }[]
  upcoming: { id: number; ticker: string; kind: string; pay_date: string | null; net_amount: Num; source: string }[]
}
export type Movement = {
  id: number; kind: string; ticker: string; date: string; quantity: Num; unit_price: Num; factor: Num; amount: Num
  costs: Num; tax: Num; broker: string | null; notes: string | null; source: string; reverses_id: number | null
  reversed_by: number | null; created_at: string
}
export type Batch = {
  id: number; filename: string; layout: string; layout_label: string; status: string
  summary: { prices?: number; tickers?: number; first?: string; last?: string; movements?: number; upcoming?: number; error?: string }
  created_at: string; committed_at: string | null; counts: Record<string, number>
}
export type ImportLine = {
  id: number; line: number; status: string; reason: string | null
  data: Record<string, string | boolean | null>; raw: Record<string, unknown> | null
}
export type Headline = {
  score: Num; partial_score?: Num; as_of?: string; dy?: Num; pl?: Num; pvp?: Num; roe?: Num; risk?: RiskLevel; quality?: Level; flags?: number
}
export type AssetRow = Headline & { ticker: string; name: string; kind: string; sector: string | null; quote: Quote }
export type Indicator = {
  code: string; label: string; unit: string; value: number | null; status: "ok" | "missing" | "not_applicable" | string
  note: string | null; source: string | null; ref_date: string | null; formula: string; explanation: string
}
export type Dimension = {
  code: string; label: string; weight: number; effective_weight: number; score: number | null
  lines: { code: string; points: number | null; share: number; contribution: number }[]
}
export type Analysis = {
  as_of: string; score: number | null; partial_score: number | null; sector: string; sector_label: string; ticker: string
  methodology: string; dimensions: Dimension[]; indicators: Indicator[]; disclaimer: string
  data_quality: { level: Level; coverage: number; stale: boolean; issues: string[] }
  method_confidence: { level: Level; limits: string[] }
  financial_risk: { level: RiskLevel | string; reasons: string[]; note: string; qualitative: Record<string, string> }
  dividend_flags: { code: string; level: string; text: string }[]
}
export type Asset = {
  ticker: string; name: string; kind: string; sector: string | null; sector_label: string; cvm_sector: string | null; cnpj: string | null
  source: string; unit: { on: number; pn: number } | null; quote: Quote; watched: boolean
  position: { quantity: Num; average: Num; income: Num } | null
  analysis: Analysis | null
  analysis_history: { as_of: string; score: Num; methodology: string }[]
  events: { ex_date: string; factor: Num; source: string }[]
  notices: { category: string; subject: string | null; date: string; link: string | null }[]
  filings: { doc: string; ref_date: string; version: number; received_at: string | null; link: string | null }[]
}
export type Fundamentals =
  | { type: "fund"; rows: { date: string; yield: Num; nav_per_share: Num; holders: Num }[] }
  | { type: "company"; rows: { year: number; revenue: Num; net_income: Num; dividends: Num; equity: Num; operating_cash_flow: Num }[] }
export type Scenario = { price_return: string; income_yield: string; long_run_yield: string; inflation: string }
export type ScenarioName = "conservative" | "base" | "optimistic"
export type SimulationParams = {
  initial: string; monthly: string; contribution_growth: string; years: number; convergence_years: number; reinvest: boolean
  income_tax: string; trade_cost: string; annual_cost: string; target_income: string | null
  scenarios: Partial<Record<ScenarioName, Scenario>>
}
export type SimulationPoint = {
  year: number; invested: Num; value: Num; value_real: Num; income_month: Num; income_month_real: Num; income_accumulated: Num; income_yield: Num
}
export type SimulationResult = Partial<Record<ScenarioName, { points: SimulationPoint[]; target_month: number | null }>>
export type Metrics = { total: number | null; annual: number | null; volatility: number | null; drawdown: number | null }
export type BacktestResult = {
  error?: string; dates: string[]; strategy: number[]; benchmark: (number | null)[]
  metrics: { strategy: Metrics; benchmark: Metrics }
  rebalances: { decided_on: string; executed_on: string; selected: string[]; turnover: number; universe: number }[]
  lost_quotes: { ticker: string; last_price: string }[]; warnings: string[]; limitations: string[]
}
export type SavedSimulation<P = unknown> = { id: number; name: string; params: P; status: string; created_at: string }
export type Opportunities = {
  budget: Num; leftover: Num; skipped: Record<string, string>; excluded: Record<string, number>; notes: string[]
  purchases: {
    ticker: string; name: string; sector: string; quantity: number; price: Num; price_date: string; costs: Num; total: Num
    weight_before: Num; weight_after: Num; score: Num
    scenarios: { price_down_30: Num; income_repeats: Num; income_halves: Num }
  }[]
  compared: {
    ticker: string; name: string; kind: string; sector: string; score: Num; price: Num; price_date: string; dy: Num; payout: Num; pvp: Num
    risk: RiskLevel; quality: Level; confidence: Level; flags: number
  }[]
}
export type AlertRules = {
  kinds: { code: string; label: string; unit: string | null; needs_ticker: boolean }[]
  rules: { id: number; kind: string; ticker: string | null; threshold: Num; enabled: boolean }[]
}
export type Notifications = {
  unread: number
  items: { id: number; kind: string; ticker: string | null; title: string; body: string; link: string | null; reference_date: string; created_at: string; read_at: string | null }[]
}
export type Sources = {
  runs: { source: string; scope: string; status: string; finished_at: string | null; rows: number; message: string | null }[]
  last_success: Record<string, string>
  brapi: { configured: boolean; calls: number; limit: number }
  b3_prices: { first: string | null; last: string | null; tickers: number }
  macro: Record<string, string>
  coverage: { assets: number; filings: number; analyses: number }
}
export type Methodology = {
  version: string
  dimensions: { code: string; label: string; weight: number }[]
  indicators: { code: string; label: string; unit: string; formula: string; explanation: string }[]
  sectors: { code: string; label: string; rules: { code: string; dimension: string; weight: number; curve: [number, number][] }[]; not_applicable: Record<string, string> }[]
}
export type AnalysisRow = {
  ticker: string; as_of: string; score: Num; delta: Num; methodology: string; risk: RiskLevel; quality: Level; dimensions: Record<string, number | null>
}

export const KIND_LABEL: Record<string, string> = {
  STOCK: "Ação", UNIT: "Unit", FII: "Fundo imobiliário", ETF: "ETF", BDR: "BDR", OTHER: "Outro",
}
export const SECTOR_LABEL: Record<string, string> = {
  general: "Geral", bank: "Bancos", insurance: "Seguradoras", energy: "Energia elétrica", sanitation: "Saneamento",
  commodity: "Commodities", retail: "Varejo", fii: "Fundos imobiliários",
}
export const MOVE_LABEL: Record<string, string> = {
  BUY: "Compra", SELL: "Venda", SPLIT: "Desdobramento ou grupamento", BONUS: "Bonificação", AMORTIZATION: "Amortização",
  DIVIDEND: "Dividendo", JCP: "Juros sobre capital próprio", FII_INCOME: "Rendimento de FII", OTHER_INCOME: "Outro provento",
  REVERSAL: "Estorno",
}
