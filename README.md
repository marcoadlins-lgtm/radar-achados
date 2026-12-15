# Projeto 02 — Radar de Achados

Protótipo inicial, independente do Radar Econômico. A primeira fonte é a API oficial do Mercado Livre; o fluxo busca anúncios, identifica descontos declarados, classifica candidatos, salva novidades no Airtable e manda um resumo para um chat privado do Telegram.

## Limites desta versão

- O desconto é calculado a partir de `original_price` informado pelo anúncio. Ainda não é uma comparação com histórico próprio de preços.
- O protótipo não coleta páginas por scraping, não publica em canal público e não inventa links comissionados.
- O link do anúncio do marketplace não é um link de afiliado. Cada achado fica como `Pendente de revisão` até você substituir/adicionar um link afiliado válido.
- A busca do Mercado Livre precisa de uma aplicação/autorização com token válido. Shopee, Amazon, Magalu, TikTok Shop e AliExpress ficam para conectores posteriores, depois da aprovação e das credenciais oficiais de cada programa.

## Fluxo

`GitHub Actions (nuvem) → API oficial do Mercado Livre → filtro e pontuação → Airtable → Telegram privado`

Nesta etapa, a execução é somente manual em **Actions → Radar de Achados → Run workflow**. Não há agendamento ativo. Depois de confirmar os limites gratuitos da conta e validar as integrações, o agendamento poderá ser configurado.

## Preparação (uma vez)

1. A aprovação no programa de afiliados foi confirmada. Para a busca por API, ainda é necessário verificar/criar uma aplicação no DevCenter do Mercado Livre e obter o token autorizado. Configure-o como secret `MELI_ACCESS_TOKEN` no repositório GitHub.
2. A base independente `Radar de Achados` e a tabela `Ofertas` já foram criadas, sem alterar a base do Radar Econômico. O ID da base é `appwJbDGoNiSwiWxb`; crie um Personal Access Token restrito a ela, com permissões `data.records:read` e `data.records:write`.
3. Crie um bot com o `@BotFather`, inicie uma conversa com ele e obtenha o `chat_id`. Configure os secrets `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID`.
4. Em **Settings → Secrets and variables → Actions**, adicione:
   - `MELI_ACCESS_TOKEN`
   - `AIRTABLE_TOKEN`
   - `AIRTABLE_BASE_ID`
   - `AIRTABLE_TABLE_NAME` (valor `Ofertas`)
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
5. Ative Actions no repositório e rode **Run workflow** uma vez. Por segurança, use um repositório privado.

O código nunca precisa receber senha da conta do marketplace. Secrets não devem ser inseridos nos arquivos do projeto.

## Campos Airtable

Crie estes campos com os tipos indicados:

| Campo | Tipo Airtable |
|---|---|
| External ID | Single line text |
| Marketplace | Single line text |
| Título | Single line text |
| Preço | Currency (BRL) |
| Preço anterior | Currency (BRL) |
| Desconto (%) | Number (2 casas) |
| Link do produto | URL |
| Link afiliado | URL |
| Imagem | URL |
| Pontuação | Number (0 casas) |
| Status | Single select: Pendente de revisão, Aprovada, Rejeitada |
| Detectado em | Date with time |

O campo `External ID` precisa ter valor único na prática; o código o usa para evitar duplicatas.

## Validação local

Requer Python 3.11+ e nenhuma dependência externa:

```bash
python -m radar_achados --check-config
```

Para buscar de verdade, defina `MELI_ACCESS_TOKEN`. Para salvar e enviar o resumo, configure também Airtable e Telegram. O programa não envia Telegram se o Airtable estiver desativado, para evitar repetição de mensagens sem deduplicação persistente.

## Estado atual das plataformas

| Plataforma | Próximo passo técnico |
|---|---|
| Mercado Livre | Primeiro conector; busca oficial exige autorização/token. Link comissionado será inserido na revisão. |
| Shopee | API oficial de afiliados exige aprovação/acesso e credenciais do programa. |
| Amazon | Creators API/associados exige conta aprovada, qualificação de vendas e credenciais; não é conector sem aprovação. |
| Magalu | O programa Influenciador exige cadastro aprovado; iniciar com links/ofertas gerenciados pela loja do influenciador. |
| TikTok Shop | APIs de afiliados requerem cadastro de app/parceiro, escopos e autorização. |
| AliExpress | Implementar somente após acesso oficial às APIs de afiliados e credenciais do portal. |

Não há custo de hospedagem para a rotina neste desenho enquanto Actions estiver na franquia gratuita da conta. Limites e disponibilidade do plano do usuário precisam ser conferidos na conta GitHub/Airtable.
