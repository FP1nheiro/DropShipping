/** Rótulos pt-BR para estados e métricas da API. Fallback: a própria chave. */

export type Tone = "ok" | "warn" | "bad" | "info" | "neutral" | "accent";

export const OPP_STATUS: Record<string, { label: string; tone: Tone }> = {
  review_ready: { label: "Pronto p/ revisão", tone: "ok" },
  approved_for_test: { label: "Aprovado p/ teste", tone: "accent" },
  below_target: { label: "Abaixo da meta", tone: "warn" },
  needs_evidence: { label: "Faltam evidências", tone: "info" },
  not_viable: { label: "Inviável", tone: "bad" },
  blocked: { label: "Bloqueado", tone: "bad" },
};
export const OPP_STATUS_ORDER = ["review_ready", "approved_for_test", "below_target", "needs_evidence", "not_viable", "blocked"];

export const RUN_STATUS: Record<string, { label: string; tone: Tone }> = {
  queued: { label: "Na fila", tone: "info" },
  running: { label: "Em execução", tone: "accent" },
  completed: { label: "Concluída", tone: "ok" },
  partial: { label: "Parcial", tone: "warn" },
  canceled: { label: "Cancelada", tone: "neutral" },
  failed: { label: "Falhou", tone: "bad" },
};
export const RUN_ACTIVE = new Set(["queued", "running"]);

export const PROVIDER_STATE: Record<string, { label: string; tone: Tone }> = {
  ready: { label: "Pronto", tone: "ok" },
  missing_credentials: { label: "Credenciais ausentes", tone: "warn" },
  not_supported: { label: "Não suportado", tone: "neutral" },
  needs_approval: { label: "Aguardando aprovação", tone: "warn" },
  quota_exhausted: { label: "Quota esgotada", tone: "bad" },
  disabled: { label: "Desativado", tone: "neutral" },
  error: { label: "Erro", tone: "bad" },
};

export const PROVIDER_NAME: Record<string, string> = {
  cj: "CJdropshipping",
  bcb_ptax: "BCB PTAX (câmbio)",
  csv_import: "Importação CSV",
  google_trends: "Google Trends",
  google_ads_kp: "Google Ads Keyword Planner",
  tiktok_ccapi: "TikTok Commercial Content API",
  meta_ad_library: "Meta Ad Library",
  other_suppliers: "Outros fornecedores",
  competitors: "Concorrentes",
};

export const EVIDENCE_TYPE: Record<string, { label: string; tone: Tone }> = {
  observed: { label: "observado", tone: "ok" },
  estimated: { label: "estimado", tone: "info" },
  assumed: { label: "hipótese", tone: "warn" },
  demo: { label: "demo", tone: "neutral" },
};

export const PRICE_BASIS: Record<string, { label: string; tone: Tone }> = {
  competitor_median: { label: "mediana concorrentes", tone: "ok" },
  markup_assumed: { label: "hipótese (markup)", tone: "warn" },
};

export const DIMENSION: Record<string, string> = {
  demand: "Demanda",
  growth: "Crescimento",
  profitability: "Rentabilidade",
  logistics: "Logística",
  competition: "Concorrência",
  creative: "Criativos / anúncios",
  risk: "Risco",
};

export const SCENARIO: Record<string, string> = {
  organic: "Orgânico (sem ads)",
  paid_base: "Pago — base",
  paid_pessimistic: "Pago — pessimista (CAC ×1,5)",
  paid_optimistic: "Pago — otimista (CAC ×0,7)",
  stress_returns: "Estresse de devoluções",
};
export const SCENARIO_ORDER = ["organic", "paid_base", "paid_pessimistic", "paid_optimistic", "stress_returns"];

/** kind: money (na moeda de cálculo), brl, pct (fração), ratio, int */
export const FINANCE_VALUE: Record<string, { label: string; kind: "money" | "brl" | "pct" | "ratio" | "int" }> = {
  receita_liquida_tributos: { label: "Receita líquida de tributos", kind: "money" },
  tributos_cobrados_a_recolher: { label: "Tributos cobrados a recolher", kind: "money" },
  custo_variavel_sem_ads: { label: "Custo variável (sem ads)", kind: "money" },
  contribuicao_pre_ads: { label: "Contribuição pré-ads", kind: "money" },
  margem_pre_ads: { label: "Margem pré-ads", kind: "pct" },
  custo_antecipado_por_pedido: { label: "Custo antecipado por pedido", kind: "money" },
  cac_equilibrio_variavel: { label: "CAC de equilíbrio (variável)", kind: "money" },
  cac_max_meta: { label: "CAC máximo p/ meta de margem", kind: "money" },
  roas_equilibrio_variavel: { label: "ROAS de equilíbrio", kind: "ratio" },
  roas_meta: { label: "ROAS p/ meta", kind: "ratio" },
  contribuicao_pos_ads: { label: "Contribuição pós-ads", kind: "money" },
  margem_pos_ads: { label: "Margem pós-ads", kind: "pct" },
  contribuicao_pos_ads_brl: { label: "Contribuição pós-ads (BRL)", kind: "brl" },
  pedidos_meta: { label: "Pedidos p/ lucro-meta no período", kind: "int" },
  faturamento_brl: { label: "Faturamento (BRL)", kind: "brl" },
  resultado_periodo_brl: { label: "Resultado do período (BRL)", kind: "brl" },
  margem_periodo: { label: "Margem do período", kind: "pct" },
};

export const FINANCE_FLAG: Record<string, string> = {
  pedidos_meta_indefinido: "pedidos p/ meta indefinido (contribuição pós-ads ≤ 0)",
  preco_invalido: "preço inválido",
  inviavel_contribuicao_nao_positiva: "inviável: contribuição não positiva",
  meta_de_margem_inatingivel_com_ads: "meta de margem inatingível com ads",
};

export const ESSENTIAL: Record<string, string> = {
  demand: "Demanda",
  payment_fees: "Taxas de pagamento",
  product_cost: "Custo do produto",
  shipping: "Frete",
  stock: "Estoque",
  taxes: "Tributos",
};

export const DECISION: Record<string, string> = {
  approved_for_test: "Aprovar para teste",
  rejected: "Rejeitar",
  needs_more_evidence: "Pedir mais evidências",
};

export const WATCH_EVENT: Record<string, string> = {
  status_change: "Mudança de estado",
  score_change: "Mudança de score",
  price_change: "Mudança de custo",
  stock_change: "Mudança de estoque",
};

export const ASSUMPTION_KEY: Record<string, string> = {
  cac_usd: "CAC por pedido (USD)",
  conversion_rate: "Taxa de conversão",
  cpc_usd: "CPC (USD)",
  fx_spread_pct: "Spread de câmbio",
  gateway_fee_fixed: "Taxa fixa do gateway",
  gateway_fee_pct: "Taxa % do gateway",
  loss_provision_pct: "Provisão de perdas/devoluções",
  payout_hold_days: "Retenção de repasse (dias)",
  platform_fee_pct: "Taxa % da plataforma",
  collected_tax_rate: "Tributo cobrado do cliente (IVA/GST)",
  seller_borne_tax_pct: "Tributo suportado pelo vendedor",
};

export const ENV_LABEL: Record<string, string> = {
  mode: "Modo",
  app_host: "Host da aplicação",
  cj_enabled: "CJ habilitado",
  cj_api_key: "Chave CJ (CJ_API_KEY)",
  cj_daily_points_budget: "Orçamento diário de pontos CJ",
  fx_bcb_enabled: "Câmbio BCB habilitado",
  allow_paid_apis: "APIs pagas permitidas",
  ai_provider: "Provedor de IA",
  telegram_enabled: "Telegram habilitado",
  scheduler_enabled: "Agendador habilitado",
};

export const COUNTER_LABEL: Record<string, string> = {
  analyzed: "Analisadas",
  blocked: "Bloqueados",
  candidates: "Candidatos",
  discovered: "Descobertos",
  fx_updated: "Câmbios atualizados",
  prefiltered_out: "Descartados no pré-filtro",
  provider_calls_failed: "Chamadas com falha",
  quotes_cached: "Cotações em cache",
  quotes_fetched: "Cotações consultadas",
};

export const TOTALS_LABEL: Record<string, string> = {
  products: "Produtos",
  listings: "Ofertas de fornecedor",
  shipping_quotes: "Cotações de frete",
  demand_signals: "Sinais de demanda",
  watchlist: "Na watchlist",
};

export function labelOf(map: Record<string, string | { label: string }>, key: string | null | undefined): string {
  if (!key) return "—";
  const v = map[key];
  if (!v) return key;
  return typeof v === "string" ? v : v.label;
}
