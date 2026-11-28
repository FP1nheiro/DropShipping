# CJdropshipping API v2 — notas de contrato (verificadas em 28/11/2026)

Fonte: documentação oficial lida em 28/11/2026 (sem chamada autenticada).
Estado da integração: **não validada ao vivo** — nenhuma credencial real foi usada.

Base: `https://developers.cjdropshipping.com/api2.0/v1`. Envelope: `{code, result, message, data, requestId}` (+ `success`, `pointsInfo {usedToday, remaining, total}` quando presentes).
Cabeçalho autenticado: `CJ-Access-Token`.

| Operação | Método/Path | Pontos | Usado no MVP |
|---|---|---:|---|
| Token | POST `/authentication/getAccessToken` body `{apiKey}` (QPS 1; tokens 180 dias; mesma resposta por 24h) | 0 | sim |
| Refresh | POST `/authentication/refreshAccessToken` body `{refreshToken}` | 0 | sim |
| Categorias | GET `/product/getCategory` | 0 | sim |
| Lista V2 | GET `/product/listV2` (`keyWord`, `page`, `size<=100`, `categoryId`, `countryCode`, `features`) → `data.content[].productList[]` (`id`, `nameEn`, `sku`, `bigImage`, `sellPrice` str USD, `listedNum`, `warehouseInventoryNum`, `threeCategoryName`) | 50 | sim |
| Detalhe | GET `/product/query` (`pid`, `features`, `countryCode`) → `variants[]` (`vid`, `variantSku`, `variantKey`, `variantSellPrice` USD, `variantWeight` g, dims mm, `inventories[] {countryCode,totalInventory,cjInventory,factoryInventory}`) | 10 | sim |
| Frete | POST `/logistic/freightCalculate` `{startCountryCode,endCountryCode,zip?,products:[{quantity,vid}]}` → `data[] {logisticAging "2-5", logisticPrice USD, logisticName, taxesFee, clearanceOperationFee, totalPostageFee}` | 10 | sim (leitura, sem transação) |

Erros mapeados: 1600001/1600002/1600003/1600004-6 (auth → intervenção humana, sem retry), 1600014 (API desativada por inatividade), 1600200 (rate limit → backoff), 1600201 / HTTP 429 de pontos (quota esgotada), 1600300 (parâmetro), 1602001/1602002/1602003 (produto/variante indisponível).

Lacunas que precisam de verificação ao vivo: forma exata do erro de pontos insuficientes (doc mostra HTTP 429 com `code 429`; tabela de códigos cita 16900500), QPS por nível de conta (`limit.html` não lido), seções de variant/stock query.

MCP oficial: remoto em `https://developers.cjdropshipping.com/mcp/<MCP_TOKEN>` (token no path) ou local (repo `CJ-dropshipping/api-mcp`). Expõe ferramentas mutáveis (`create_order`, `add_to_cart`, `merge_orders`, `create_dispute`, `cancel_dispute`). Allowlist de leitura recomendada em `.claude/skills/global-hunter/SKILL.md`. Não configurado automaticamente.
