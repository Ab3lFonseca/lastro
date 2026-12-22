import AxeBuilder from "@axe-core/playwright"
import { expect, test, type BrowserContext, type Page } from "@playwright/test"

const PASSWORD = "uma-senha-bem-longa"
const files = new URL("./.arquivos/", import.meta.url).pathname
let context: BrowserContext
let page: Page
const problems: string[] = []

test.describe.configure({ mode: "serial" })
test.beforeAll(async ({ browser }) => {
  context = await browser.newContext()
  page = await context.newPage()
  page.on("pageerror", (e) => problems.push(`${page.url()}: ${e.message}`))
  page.on("console", (m) => { if (m.type() === "error" && !m.text().includes("Failed to load resource")) problems.push(`${page.url()}: ${m.text()}`) })
})
test.afterAll(async () => context.close())

const go = async (path: string) => { await page.goto(path); await page.waitForLoadState("networkidle") }
const row = (text: string | RegExp) => page.getByRole("row").filter({ hasText: text })

test("primeiro acesso exige senha forte e leva às boas-vindas", async () => {
  await go("/carteira")
  await expect(page).toHaveURL(/\/comecar$/)
  await page.getByLabel("Como quer ser chamado").fill("Ana")
  await page.getByLabel("Senha", { exact: true }).fill(PASSWORD)
  await page.getByLabel("Repita a senha").fill("outra")
  await expect(page.getByText("As senhas são diferentes.")).toBeVisible()
  await page.getByLabel("Repita a senha").fill(PASSWORD)
  await page.getByRole("button", { name: "Criar acesso" }).click()
  await page.getByLabel("Quanto pretende investir por mês").fill("1.500,00")
  await page.getByRole("button", { name: "Importar arquivos" }).click()
  await expect(page).toHaveURL(/\/importar$/)
})

test("planilha só entra na carteira depois da conferência", async () => {
  await page.getByLabel("Arquivos para importar").setInputFiles(`${files}negociacao.xlsx`)
  await expect(page.getByRole("heading", { name: "3 linhas" })).toBeVisible()
  await expect(row("ITUB4")).toContainText("Nova")
  await page.getByRole("button", { name: "Registrar 3 linhas" }).click()
  await expect(page.getByText("3 movimentações")).toBeVisible()
  await page.getByRole("link", { name: "Ver posições" }).click()
  await expect(row("SAPR4")).toContainText("200")
  await expect(row("SAPR4")).toContainText("sem cotação")
})

test("mesmo arquivo de novo não duplica", async () => {
  await go("/importar")
  await page.getByLabel("Arquivos para importar").setInputFiles(`${files}negociacao.xlsx`)
  await expect(row("PETR4")).toContainText("Já existe")
  await expect(page.getByRole("button", { name: "Nada novo para registrar" })).toBeDisabled()
  await page.getByRole("button", { name: "Descartar arquivo" }).click()
  await expect(page.getByText("nada entrou na carteira")).toBeVisible()
})

test("histórico de cotações é carregado em segundo plano e dá valor à carteira", async () => {
  await go("/importar")
  await page.getByLabel("Arquivos para importar").setInputFiles(`${files}COTAHIST_TESTE.ZIP`)
  await page.getByRole("button", { name: "Carregar cotações" }).click()
  await expect(page.getByText("Cotações carregadas.")).toBeVisible({ timeout: 30_000 })
  await go("/")
  await expect(page.getByRole("img", { name: /Valor da carteira/ })).toBeVisible()
  await expect(page.getByText("Sem cotação:")).toHaveCount(0)
  await page.getByRole("button", { name: "Ver tabela" }).first().click()
  await expect(page.getByRole("region", { name: /Valor da carteira/ }).getByRole("row")).not.toHaveCount(1)
})

test("registro manual valida, recusa venda a descoberto e aceita provento", async () => {
  await go("/movimentacoes")
  await page.getByRole("button", { name: "Registrar" }).click()
  const dialog = page.getByRole("dialog")
  await dialog.getByRole("button", { name: "Registrar" }).click()
  await expect(dialog.getByText("Preencha este campo.").first()).toBeVisible()
  await dialog.getByLabel("Tipo").selectOption({ label: "Venda" })
  await dialog.getByLabel("Ativo").fill("petr4")
  await dialog.getByLabel("Quantidade").fill("5.000")
  await dialog.getByLabel("Preço unitário").fill("40,00")
  await expect(dialog.getByText("R$ 200.000,00")).toBeVisible()
  await dialog.getByRole("button", { name: "Registrar" }).click()
  await expect(dialog.getByRole("alert")).toBeVisible()
  await dialog.getByLabel("Tipo").selectOption({ label: "Juros sobre capital próprio" })
  await dialog.getByLabel("Valor bruto total").fill("100,00")
  await dialog.getByLabel("Imposto retido").fill("17,50")
  await dialog.getByRole("button", { name: "Registrar" }).click()
  await expect(dialog).toBeHidden()
  await expect(row("Juros sobre capital próprio")).toContainText("R$ 82,50")
})

test("estorno mantém o original visível", async () => {
  await row("Juros sobre capital próprio").getByRole("button", { name: /Estornar/ }).click()
  const dialog = page.getByRole("dialog")
  await dialog.getByLabel("Motivo").fill("valor errado")
  await dialog.getByRole("button", { name: "Estornar" }).click()
  await expect(row("estornada")).toHaveCount(1)
  await expect(row("valor errado")).toHaveCount(1)
})

test("busca, análise explicada, acompanhar e comparar", async () => {
  await go("/ativos")
  await page.getByLabel("Buscar por código ou nome").fill("petro")
  await expect(row("PETR4")).toBeVisible()
  await expect(row("SAPR4")).toHaveCount(0)
  await row("PETR4").getByRole("link").click()
  await expect(page.getByRole("heading", { name: "Nota", exact: true })).toBeVisible()
  await page.getByText("Valuation", { exact: true }).click()
  await expect(page.getByRole("region", { name: "Valuation" })).toContainText("P/L")
  await page.getByRole("button", { name: "O que é P/L" }).click()
  await expect(page.getByText(/Cálculo:/)).toBeVisible()
  await page.keyboard.press("Escape")
  await page.getByRole("button", { name: "Acompanhar" }).click()
  await expect(page.getByRole("button", { name: "Acompanhando" })).toBeVisible()
  await go("/comparar?ativos=PETR4,ITUB4,ZZZZ3")
  await expect(page.getByText("Não está na base: ZZZZ3.")).toBeVisible()
  await expect(page.getByText("setores diferentes")).toBeVisible()
})

test("aporte usa o valor informado e explica as exclusões", async () => {
  await go("/oportunidades")
  await expect(page.getByLabel("Valor a investir")).toHaveValue("1500")
  await page.getByLabel("Nota mínima").fill("0")
  await page.getByLabel("Máximo por ativo").fill("60")
  await page.getByLabel("Máximo por setor").fill("80")
  await page.getByRole("button", { name: "Calcular distribuição" }).click()
  await expect(page.getByRole("heading", { name: "Por que os outros ficaram de fora" })).toBeVisible()
  await expect(page.getByRole("region", { name: "Candidatos comparados" })).toBeVisible()
})

test("simulador recalcula e salva", async () => {
  await go("/simulador")
  await expect(page.getByRole("heading", { name: "Em 20 anos, em dinheiro de hoje" })).toBeVisible()
  await page.getByLabel("Prazo", { exact: true }).fill("10")
  await page.getByLabel("Aporte mensal").fill("2.000,00")
  await page.getByRole("button", { name: "Recalcular" }).click()
  await expect(page.getByRole("heading", { name: "Em 10 anos, em dinheiro de hoje" })).toBeVisible()
  await page.getByLabel("Salvar as premissas atuais como").fill("Plano de teste")
  await page.getByRole("button", { name: "Salvar" }).click()
  await expect(page.getByText("Plano de teste")).toBeVisible()
})

test("teste histórico sem dados suficientes explica o motivo", async () => {
  await go("/backtest")
  await page.getByRole("button", { name: "Executar teste" }).click()
  await expect(page.getByText(/Importe os arquivos anuais COTAHIST/)).toBeVisible({ timeout: 20_000 })
})

test("alerta criado aparece na lista", async () => {
  await go("/avisos")
  await page.getByLabel("Novo alerta").selectOption({ label: "Preço abaixo de" })
  await page.getByLabel("Ativo", { exact: true }).fill("PETR4")
  await page.getByLabel("Limite").fill("10,50")
  await page.getByRole("button", { name: "Criar alerta" }).click()
  await expect(page.getByLabel("Preço abaixo de R$ 10,50")).toBeVisible()
})

const PAGES = ["/", "/carteira", "/movimentacoes", "/importar", "/importar/1", "/ativos", "/ativos/PETR4", "/comparar?ativos=PETR4,ITUB4", "/historico", "/metodologia", "/oportunidades", "/simulador", "/backtest", "/avisos", "/fontes", "/configuracoes", "/boas-vindas"]
for (const scheme of ["light", "dark"] as const)
  test(`acessibilidade automática sem falhas, tema ${scheme}`, async () => {
    test.setTimeout(120_000)
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" })
    const found: string[] = []
    for (const path of PAGES) {
      await go(path)
      const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze()
      found.push(...violations.map((v) => `${path} ${v.id}: ${v.nodes.slice(0, 3).map((n) => n.html.slice(0, 160)).join(" | ")}`))
    }
    expect(found).toEqual([])
  })

test("no celular nada transborda e o menu funciona", async () => {
  test.setTimeout(60_000)
  await page.emulateMedia({ colorScheme: "light" })
  await page.setViewportSize({ width: 360, height: 740 })
  for (const path of PAGES) {
    await go(path)
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0)
  }
  await page.getByRole("button", { name: "Menu" }).click()
  await page.getByRole("dialog").getByRole("link", { name: "Posições" }).click()
  await expect(page.getByRole("heading", { name: "Posições" })).toBeVisible()
  await page.setViewportSize({ width: 1280, height: 900 })
})

test("queda do servidor é explicada e não apaga a tela", async () => {
  await go("/carteira")
  await page.route("**/api/portfolio", (r) => r.abort())
  await page.reload()
  await expect(page.getByText("Sem resposta do servidor local")).toBeVisible()
  await page.unroute("**/api/portfolio")
  await page.getByRole("button", { name: "Tentar de novo" }).click()
  await expect(row("PETR4")).toBeVisible()
})

test("sair protege as telas, e entrar volta para onde estava", async () => {
  await page.getByRole("button", { name: "Sair" }).click()
  await expect(page).toHaveURL(/\/entrar/)
  await go("/movimentacoes")
  await expect(page).toHaveURL(/\/entrar\?de=/)
  await page.getByLabel("Senha").fill("senha-errada")
  await page.getByRole("button", { name: "Entrar" }).click()
  await expect(page.getByRole("alert")).toContainText("Senha incorreta")
  await page.getByLabel("Senha").fill(PASSWORD)
  await page.getByRole("button", { name: "Entrar" }).click()
  await expect(page.getByRole("heading", { name: "Movimentações" })).toBeVisible()
})

test("nenhum erro de execução durante todo o roteiro", () => expect(problems).toEqual([]))
