# 🤖 Robô de Achadinhos — Shopee + Mercado Livre

Garimpa ofertas sozinho, confere se o desconto é real, calcula a comissão, dá uma nota de 0 a 100, gera o link de afiliado de cada produto e publica no Telegram (o WhatsApp está pronto como módulo opcional).

**Não usa IA em execução.** Pesquisa, filtros, cálculos, duplicidade, fila e publicação são feitos por código comum e APIs oficiais. O custo com IA é **R$ 0**.

## Modo vitrine (temporário, ligado por padrão)

O robô envia achadinhos ao seu **Telegram privado sem link de afiliado**:

- foto, nome e preço;
- preço anterior e % OFF, só quando verificáveis;
- avaliação, vendas, loja e plataforma;
- link original do produto, sem nenhum parâmetro de afiliado.

Os filtros de qualidade e preço e o bloqueio de repetidos continuam valendo. A comissão é ignorada. Grupos ficam bloqueados.

Para buscar no Mercado Livre basta a aplicação gratuita de desenvolvedor. A Shopee só tem busca oficial pela Open API de afiliados (AppID e Secret).

Para monetizar, desmarque **Modo vitrine** no Painel: a estrutura de afiliados continua intacta. Veja [docs/WINDOWS.md](docs/WINDOWS.md).

## Modo assistente pessoal (padrão)

O robô funciona como seu **assistente de garimpo**. Ele pesquisa, analisa e gera a publicação completa: foto, título, descrição (quando a plataforma fornece), preço e link de afiliado validado. Depois, envia **só para o seu Telegram privado**. Custo: R$ 0.

- **No Telegram**, cada oferta chega com três botões:
  - **📲 Compartilhar no WhatsApp**: link oficial `wa.me`. O WhatsApp abre e **você escolhe o grupo ou contato**.
  - **🛒 Abrir oferta**.
  - **📋 Copiar link**.
- **No painel**, a aba **📲 Compartilhar** gera a publicação de qualquer oferta qualificada, com os botões:
  - **Copiar texto**;
  - **WhatsApp**;
  - **Compartilhar com foto**: menu de compartilhamento do próprio celular, com imagem e texto;
  - **Baixar imagem**.

  Cada compartilhamento fica registrado no histórico.
- **Nunca publica em grupos:** no modo assistente, grupos e canais do Telegram e a API paga do WhatsApp ficam bloqueados (só chat privado, com ID numérico positivo). Não há automação não oficial do WhatsApp.
- **Configure o chat privado:** crie o bot no @BotFather, envie `/start` para ele e, no painel, vá em **Telegram / WhatsApp → 🔎 Detectar meu chat privado → Usar este chat**.
- **Em Configurações:**
  - categorias pesquisadas;
  - máximo de ofertas por dia;
  - preço mínimo e máximo;
  - frequência;
  - descrição sim ou não.
- O modo original, com publicação automática em grupos, continua disponível. Desmarque **Modo assistente pessoal** no Painel para usá-lo.

## 1. Instalação (no seu computador)

> **Windows:** siga o guia simples em **[docs/WINDOWS.md](docs/WINDOWS.md)**. Ele cobre instalação, Telegram, Shopee e Mercado Livre, passo a passo.

Requisito: **Python 3.10+** ([python.org](https://www.python.org/downloads/); no Windows, marque *Add to PATH*).

| | Windows | Linux / macOS |
|---|---|---|
| Instalar (uma vez) | `scripts\instalar.bat` | `./scripts/instalar.sh` |
| Iniciar (janela aberta) | `scripts\iniciar.bat` | `./scripts/iniciar.sh` |
| Iniciar em segundo plano | `scripts\iniciar-segundo-plano.bat` | `./scripts/iniciar.sh -d` |
| Parar | `scripts\parar.bat` | `./scripts/parar.sh` |

O painel abre em **http://127.0.0.1:8000**. Tudo fica salvo em `dados/` (banco SQLite e logs) e as credenciais ficam no `.env`. Você pode reiniciar à vontade sem perder nada.

> ⚠️ Rodando localmente, o robô só trabalha enquanto o computador estiver **ligado, conectado à internet e sem hibernar**, com o processo aberto.

## 2. Configuração (tudo pelo painel)

1. **Contas de Afiliados → Shopee**: crie o acesso em [affiliate.shopee.com.br/open_api](https://affiliate.shopee.com.br/open_api), cole o AppID e o Secret e clique em *Testar conexão*.
2. **Contas de Afiliados → Mercado Livre**:
   - Crie uma aplicação em [developers.mercadolivre.com.br/devcenter](https://developers.mercadolivre.com.br/devcenter) e cadastre uma Redirect URI.
   - Preencha Client ID, Secret e Redirect URI e clique em *Conectar conta ML*. Se a URI cadastrada não apontar para este PC, cole no campo indicado a URL para onde o ML te levou.
   - Para os links de afiliado, gere **um** link na Central de Afiliados, copie os valores de `matt_word` e `matt_tool`, teste em *Testar conversão de link* e marque **Formato confirmado** depois de ver o clique registrado na Central.
   - *(Opcional)* Preencha a tabela de comissões por categoria do programa. Sem ela, a comissão do ML aparece como "desconhecida".
3. **Telegram / WhatsApp**: crie o bot no @BotFather e coloque-o como **administrador** do grupo ou canal. Depois cole o token e adicione o canal com o chat_id (ex.: `-1001234567890` ou `@meucanal`). O campo *Campanha* vira subId de rastreio na Shopee.
4. **Configurações**: ajuste os filtros (comissão, desconto, avaliação, faixa de preço, pontuação mínima), a frequência e o horário de publicação.
5. Clique em **▶ Ligar robô**. No modo *Aprovação manual*, as ofertas esperam você clicar em *Publicar* na aba Produtos.

## 3. Como funciona

- **Garimpo contínuo (sem lista fixa):** cada plataforma roda em paralelo, alternando entre:
  - listas oficiais de maior comissão e mais vendidos (Shopee);
  - as 12 categorias principais (ML);
  - termos de 10 nichos;
  - **tendências do ML atualizadas a cada 6 h**;
  - seus termos extras.
- **Intervalo adaptativo:** com muitas ofertas aprovadas, o robô pesquisa com o dobro da frequência. Com nenhuma, vai espaçando as pesquisas até 3× o intervalo base.
- **Desconto real:** o robô guarda o histórico de preço de cada produto. Com 3 dias ou mais de histórico, compara o preço atual com a mediana. Se o preço "De" estiver inflado (acima de tudo o que já foi visto), a oferta é descartada como **promoção suspeita**. Sem um "De" da plataforma, mas com queda confirmada pelo histórico, a mensagem mostra "Preço médio recente".
- **Comissão:**
  - Shopee: a taxa e o valor em R$ vêm da API (`informada (API)`).
  - ML: só por tabela configurada (`estimada (tabela)`) ou `desconhecida`. Nunca é inventada.
  - Ganho real: o relatório oficial de conversões da Shopee separa **pendente (estimada)** de **concluída (aprovada)**.
- **Pontuação 0–100:**

  | Critério | Pontos |
  |---|---|
  | Desconto real | 25 |
  | Comissão em R$ (valor absoluto) | 25 |
  | Comissão em % | 10 |
  | Vendas | 15 |
  | Avaliação | 10 |
  | Reputação do vendedor | 5 |
  | Preço e frete (potencial de conversão) | 10 |

  Comissão desconhecida recebe pontuação neutra, ou é bloqueada se você configurar assim.
- **Bloqueios:** produto duplicado (mesmo ID ou título equivalente), sem estoque, inativo, usado, com oferta expirada, avaliação baixa, termo bloqueado ou fora da faixa de preço.
- **Republicação:** o mesmo produto não volta em X dias, a não ser que o preço caia Y% abaixo do último publicado.
- **Fila inteligente:**
  - prioridade = pontuação + peso da comissão em R$;
  - o intervalo entre posts se ajusta sozinho: com fila cheia, publica no intervalo mínimo; com fila curta, espaça as publicações até o fim do horário;
  - antes de publicar, preço, estoque e validade são revalidados quando os dados têm mais de 30 min.
- **Links:** cada produto recebe um link individual, por canal, que é validado e salvo. **Se o link não puder ser confirmado, a publicação é bloqueada** (aparece em Fila → *bloqueado*).
- **Falhas:**
  - retentativas com espera progressiva, respeitando o `retry_after` do Telegram;
  - checagem de saúde das integrações a cada 30 min;
  - alerta no Telegram se houver 10 ou mais erros por hora (configure o *chat de alertas*);
  - limpeza automática de dados antigos.

## 4. Limitações reais das plataformas (verificadas)

| Plataforma | Situação |
|---|---|
| Shopee | API oficial completa: `productOfferV2` (ofertas com comissão), `generateShortLink` (link individual com subIds) e `conversionReport` (comissões). Exige aprovação de acesso à Open API na sua conta de afiliado. |
| Mercado Livre — busca | API oficial com OAuth da sua aplicação (`/sites/MLB/search`, `/items`, `/trends`, `/reviews`). O ML pode restringir alguns endpoints por aplicação. Erros 403 aparecem em *Erros e Logs*. |
| Mercado Livre — links | **Não existe API pública para gerar links de afiliado.** O robô aplica sua etiqueta (`matt_word`/`matt_tool`) no link oficial de cada produto. Isso só é liberado depois que você confirma que o formato credita os cliques. Não há scraping de área logada e sua senha nunca é pedida. |
| Mercado Livre — comissões | Não há API de comissão por produto nem de relatório de vendas de afiliado. Use a tabela por categoria (estimativa) e a Central de Afiliados para os valores reais. |
| Telegram | Bot API oficial e gratuita. O bot precisa ser admin do grupo ou canal. |
| WhatsApp | A Cloud API oficial **não publica em grupos comuns**. Ela só envia **modelos aprovados** para contatos com opt-in, e a **Meta cobra por mensagem de marketing**. O módulo fica desativado até você configurar (requer sua autorização de custo). |

## 5. Custos

A aba **Custos** do painel lista os serviços em uso. Hoje, tudo é gratuito, exceto o WhatsApp (pago pela Meta, opcional e desligado por padrão). Nenhum serviço pago é ativado automaticamente.

## 6. Nuvem 24 h

O passo a passo completo, feito pelo celular, está em **[docs/IMPLANTACAO.md](docs/IMPLANTACAO.md)**. Ele compara Railway, Google Cloud, Oracle, VPS e outras opções, com custos.

| Arquivo | Para quê |
|---|---|
| `Dockerfile` | imagem com healthcheck em `/saude` |
| `railway.json` | deploy no Railway a partir do GitHub (volume em `/app/dados`) |
| `docker-compose.yml` + `deploy/Caddyfile` | VM/VPS com HTTPS automático (`--profile https`) |
| `scripts/instalar-servidor.sh` | instala tudo em Ubuntu com um comando |
| `scripts/atualizar-servidor.sh` | atualiza sem perder dados |

Fora do PC, a variável `PAINEL_SENHA` é obrigatória. Os dados ficam em `/app/dados`, que deve ser um volume persistente. Backup: `/api/backup`.

## 7. Segurança

- Credenciais ficam só no `.env` (permissão 600, fora do git) e o painel mostra apenas os últimos 4 caracteres.
- Nenhuma compra, clique ou venda é simulada. A mensagem traz sempre a identificação **#publi link de afiliado** e só usa preços confirmados.
- O robô respeita os limites das APIs, com ritmo mínimo entre chamadas e espera em 429.

## 8. Desenvolvimento

```bash
pip install -r requirements.txt pytest
python -m pytest -q tests
```

Estrutura:

- `robo/fontes/` — Shopee e Mercado Livre
- `robo/analise.py` — desconto real, pontuação e filtros
- `robo/links.py` — links de afiliado
- `robo/mensagens.py` — modelos de mensagem
- `robo/canais/` — Telegram e WhatsApp
- `robo/motor.py` — garimpo, fila, publicação e manutenção
- `robo/web.py` + `robo/web/index.html` — painel
- `robo/db.py` — SQLite
