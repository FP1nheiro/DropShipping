"""Fontes sem acesso autorizado no P0: apenas reportam estado verdadeiro e o fallback por CSV."""

from __future__ import annotations

from dataclasses import dataclass

from app.providers.base import Operation, ProviderHealth, ProviderState


@dataclass
class ManualSource:
    name: str
    title: str
    enabled_flag: bool
    state_if_enabled: ProviderState
    message: str
    fallback: str
    docs: list[str]

    def capabilities(self) -> list[Operation]:
        return [Operation.CSV_IMPORT]

    def health(self) -> ProviderHealth:
        state = self.state_if_enabled if self.enabled_flag else ProviderState.DISABLED
        msg = self.message if self.enabled_flag else f"Desativado. {self.message}"
        return ProviderHealth(self.name, state, msg, [Operation.CSV_IMPORT.value], docs_urls=self.docs,
                              fallback=self.fallback)


def manual_sources(settings) -> list[ManualSource]:  # noqa: ANN001
    return [
        ManualSource("google_trends", "Google Trends", settings.trends_api_enabled, ProviderState.NEEDS_APPROVAL,
                     "API alfa exige acesso aprovado pelo Google; adaptador automático é P1.",
                     "Exportar CSV (multiTimeline.csv) em trends.google.com e importar em Configurações > Importar.",
                     ["https://developers.google.com/search/apis/trends"]),
        ManualSource("google_ads_kp", "Google Ads Keyword Planner", settings.google_ads_enabled,
                     ProviderState.NEEDS_APPROVAL,
                     "API exige OAuth, developer token aprovado e conta Ads; adaptador é P1.",
                     "Exportar ideias de palavras-chave e importar pelo template 'keywords'.",
                     ["https://developers.google.com/google-ads/api/docs/keyword-planning/generate-keyword-ideas",
                      "https://developers.google.com/google-ads/api/docs/api-policy/developer-token"]),
        ManualSource("tiktok_ccapi", "TikTok Commercial Content API", settings.tiktok_enabled,
                     ProviderState.NEEDS_APPROVAL, "API sob aprovação e cobertura geográfica restrita.",
                     "Registrar anúncios observados no Creative Center pelo template 'ads'.",
                     ["https://developers.tiktok.com/products/commercial-content-api/",
                      "https://ads.tiktok.com/business/creativecenter/"]),
        ManualSource("meta_ad_library", "Meta Ads Library", settings.meta_enabled, ProviderState.NEEDS_APPROVAL,
                     "API restrita a escopos autorizados.", "Registrar anúncios/links pelo template 'ads'.",
                     ["https://www.facebook.com/ads/library/"]),
        ManualSource("other_suppliers", "AliExpress / BigBuy / vidaXL / Syncee / Avasam / AutoDS",
                     True, ProviderState.NOT_SUPPORTED, "Sem API licenciada configurada; não contratar planos.",
                     "Importar catálogo/custos pelo template 'products'.", []),
        ManualSource("competitors", "Concorrentes / varejistas", True, ProviderState.NOT_SUPPORTED,
                     "Sem coleta automática (termos de uso).", "Registrar ofertas pelo template 'competitors'.", []),
    ]
