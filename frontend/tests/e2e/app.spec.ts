import { expect, test } from "@playwright/test";
import path from "node:path";
import { API, clearWatchlistFor, waitNoActiveRun } from "./helpers";

const DEMO_TEXT = "MODO DEMONSTRAÇÃO — dados fictícios, não usar para decisões";

test("dashboard carrega com banner de demo", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("demo-banner")).toHaveText(DEMO_TEXT);
  await expect(page.getByRole("heading", { level: 1, name: "Dashboard" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Pesquisar agora" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Saúde dos conectores" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Capital" })).toBeVisible();
  // banner persiste em outras páginas
  await page.getByRole("link", { name: "Watchlist" }).first().click();
  await expect(page.getByTestId("demo-banner")).toBeVisible();
});

test("products: tabela com linhas e filtro por mercado US reduz o conjunto", async ({ page }) => {
  await page.goto("/products");
  const rows = page.getByTestId("opp-row");
  await expect(rows.first()).toBeVisible();
  const total = await rows.count();
  expect(total).toBeGreaterThan(0);
  const marketsBefore = new Set(await rows.evaluateAll((els) => els.map((e) => e.getAttribute("data-market"))));

  await page.getByLabel("País").selectOption("US");
  await page.getByRole("button", { name: "Aplicar filtros" }).click();
  await expect(page).toHaveURL(/market=US/);
  await expect(rows.first()).toBeVisible();
  await expect.poll(async () => new Set(await rows.evaluateAll((els) => els.map((e) => e.getAttribute("data-market")))).size).toBe(1);
  const markets = await rows.evaluateAll((els) => els.map((e) => e.getAttribute("data-market")));
  expect(markets.every((m) => m === "US")).toBe(true);
  if (marketsBefore.size > 1) expect(markets.length).toBeLessThanOrEqual(total);
});

test("detalhe do produto mostra pontuação por dimensão e finanças; simulador calcula", async ({ page }) => {
  await page.goto("/products?market=US");
  await page.getByTestId("opp-row").first().getByRole("link").first().click();
  await expect(page).toHaveURL(/\/products\/\d+/);
  await expect(page.getByTestId("score-breakdown")).toBeVisible();
  await expect(page.getByTestId("score-breakdown").locator("tbody tr").first()).toBeVisible();
  await expect(page.getByTestId("finance-scenarios")).toBeVisible();
  await expect(page.getByText("Orgânico (sem ads)").first()).toBeVisible();
  await expect(page.getByText("interesse relativo 0–100, não é volume de vendas").first()).toBeVisible();

  await page.getByRole("button", { name: "Calcular cenário" }).click();
  const res = page.getByTestId("simulator-result");
  await expect(res).toBeVisible();
  await expect(res.getByText("Contribuição pré-ads").first()).toBeVisible();
});

test("settings mostra conectores e templates de importação", async ({ page }) => {
  await page.goto("/settings");
  const conn = page.getByTestId("connectors-table");
  await expect(conn).toBeVisible();
  await expect(conn.getByRole("rowheader", { name: /CJdropshipping/ })).toBeVisible();
  await expect(conn.getByText(/validada ao vivo/).first()).toBeVisible();
  const kind = page.getByLabel("1. Tipo de dados");
  expect(await kind.locator("option").count()).toBeGreaterThan(2);
  await kind.selectOption("fx");
  await expect(page.getByTestId("template-doc")).toBeVisible();
  await expect(page.getByRole("link", { name: /Baixar template fx\.csv/ })).toHaveAttribute("href", /imports\/templates\/fx\.csv$/);
  await expect(page.getByTestId("environment-table")).toBeVisible();
});

test("importação CSV inválida mostra erros por linha na pré-visualização", async ({ page }) => {
  await page.goto("/settings#import");
  await page.getByLabel("1. Tipo de dados").selectOption("fx");
  await page.getByLabel("2. Arquivo CSV (UTF-8)").setInputFiles(path.join(import.meta.dirname, "..", "fixtures", "fx_invalid.csv"));
  await page.getByRole("button", { name: "3. Pré-visualizar" }).click();
  const prev = page.getByTestId("import-preview");
  await expect(prev).toBeVisible();
  await expect(page.getByTestId("rows-invalid")).toHaveText("2");
  await expect(page.getByTestId("rows-valid")).toHaveText("1");
  const errs = page.getByTestId("import-errors");
  await expect(errs).toBeVisible();
  expect(await errs.locator("tbody tr").count()).toBeGreaterThanOrEqual(2);
  // importação parcial exige opt-in explícito
  await expect(page.getByRole("button", { name: "4. Confirmar importação" })).toBeDisabled();
  await expect(page.getByText(/Importar parcialmente/)).toBeVisible();
});

test("iniciar execução em /runs e acompanhar até estado terminal", async ({ page, request }) => {
  await waitNoActiveRun(request);
  await page.goto("/runs");
  const start = page.getByRole("button", { name: "Iniciar pesquisa" });
  await expect(start).toBeVisible();
  await page.getByLabel("Máx. produtos (1–500)").fill("20");
  await start.click();
  await expect(page).toHaveURL(/\/runs\/\d+$/, { timeout: 15_000 });
  await expect(page.getByTestId("run-status")).toHaveText(/Concluída|Parcial/, { timeout: 45_000 });
  await expect(page.getByRole("link", { name: "Relatório Markdown" })).toHaveAttribute("href", /format=markdown/);
});

test("watchlist: adicionar a partir do produto e remover com confirmação", async ({ page, request }) => {
  const r = await request.get(`${API}/opportunities?market=US&page_size=1`);
  const { items } = (await r.json()) as { items: { product_id: number }[] };
  const pid = items[0].product_id;
  await clearWatchlistFor(request, pid);

  await page.goto(`/products/${pid}?market=US`);
  await page.getByRole("button", { name: /Adicionar à watchlist/ }).click();
  await expect(page.getByText(/Adicionado à watchlist/)).toBeVisible();

  await page.goto("/watchlist");
  const productName = (await (await request.get(`${API}/products/${pid}`)).json()).name as string;
  const card = page.getByTestId("watch-item").filter({ hasText: productName });
  await expect(card).toHaveCount(1);
  await card.getByRole("button", { name: "Remover" }).click();
  await card.getByRole("button", { name: "Confirmar remoção" }).click();
  await expect(page.getByTestId("watch-item").filter({ hasText: productName })).toHaveCount(0);
});
