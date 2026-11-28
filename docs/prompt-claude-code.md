# Prompt para Claude Code — Global Hunter AI

Atue como engenheiro de software principal, arquiteto de dados, especialista em inteligência comercial e líder técnico. Quero que você implemente integralmente o MVP de uma plataforma privada de pesquisa automatizada de produtos para dropshipping internacional chamada Global Hunter AI.

Leia do início ao fim o arquivo `Global_Hunter_AI_Especificacao.md`, localizado na raiz do projeto. Se ele não estiver lá, procure no diretório atual e peça o caminho somente se realmente não o encontrar. Não faça uma leitura superficial: trate cada seção como requisito e mantenha uma matriz de rastreabilidade de implementação e testes.

Tenho apenas R$ 300 de capital comercial. Quero preservar esse dinheiro e usar meu computador local, ferramentas gratuitas, APIs oficiais autorizadas e importação CSV quando necessário. A plataforma deve pesquisar produtos, analisar países (incluindo EUA, Europa, Reino Unido, Canadá e Austrália), fornecedores, fretes, demanda, concorrência, margem e necessidade de capital de giro, com execução agendada e relatórios. Quero uma interface profissional escura e responsiva, e uma Skill reutilizável do Claude Code.

Antes de desenvolver, inspecione o ambiente, confira documentação oficial atual das integrações e registre a arquitetura e o plano no repositório. Em seguida, implemente de verdade: banco, backend, motor financeiro, score explicável, conectores, importações, pipeline, scheduler, interface ligada à API, relatórios, Skill, scripts e testes. Não entregue somente um planejamento, mockup ou dashboard com dados fictícios apresentados como reais.

Utilize subagentes paralelos para integração, dados, finanças, frontend e QA quando suportados e independentes; coordene contratos compartilhados e evite editar os mesmos arquivos simultaneamente. Se não houver suporte, faça sequencialmente. Construa primeiro uma fatia funcional completa e teste antes de expandir. Mantenha `docs/progress.md` e `docs/implementation-plan.md` atualizados para continuidade entre sessões.

Prioridade inicial: CJdropshipping API/MCP em modo somente leitura, importação CSV para fontes sem acesso autorizado, ranking produto + país + fornecedor, dados com proveniência, cálculo de lucratividade e capital de giro, pesquisa diária às 06:00 no fuso America/Recife e exportação dos melhores candidatos. Comece com 50 produtos por execução e aumente apenas após medir quotas. Não invente volumes de vendas por país, CPC, estoque, frete ou qualquer métrica. Diferencie sinais de interesse, dados observados, estimativas, hipóteses e dados ausentes. Separe totalmente demo de produção.

Não autorize despesas, anúncios, compras, pedidos, assinaturas, APIs pagas, criação de contas ou exposição pública da aplicação. Não contorne bloqueios ou termos de terceiros. Credenciais devem ficar em variáveis de ambiente e nunca nos logs ou Git. Quando faltar uma API ou aprovação, implemente o fallback documentado e continue. Não solicite segredos no chat; explique como configurá-los localmente. Não altere arquivos externos ao projeto nem execute ações destrutivas sem autorização.

Ao finalizar, execute os testes disponíveis, corrija falhas e verifique o fluxo end-to-end. Entregue os comandos exatos para configurar e executar no Windows, a lista de recursos implementados, os resultados dos testes, as integrações comprovadas e não comprovadas, as pendências e os passos para a primeira pesquisa real. Não declare sucesso em integrações sem teste autenticado.

Comece agora pela leitura integral da especificação e pela inspeção do ambiente, e prossiga com a implementação P0. Não interrompa o trabalho depois de apresentar o plano.
