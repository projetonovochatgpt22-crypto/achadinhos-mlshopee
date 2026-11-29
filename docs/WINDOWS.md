# Instalação no Windows — passo a passo (custo R$ 0)

Tudo aqui é gratuito. Não é preciso cartão nem plano pago.

## 1. Instalar (uma vez só)

1. Instale o **Python 3.10 ou mais novo** em <https://www.python.org/downloads/>. Na primeira tela do instalador, marque **"Add python.exe to PATH"**.
2. Baixe o projeto em <https://github.com/projetonovochatgpt22-crypto/achadinhos-mlshopee>: botão verde **Code → Download ZIP**. Extraia, por exemplo, em `C:\RoboAchadinhos`.
3. Abra a pasta `scripts` e dê **dois cliques em `instalar.bat`**. Ele cria o ambiente, instala as dependências gratuitas e gera um arquivo `.env` vazio.

## 2. Abrir o robô

- Dê **dois cliques em `scripts\iniciar.bat`**. O painel abre em <http://127.0.0.1:8000>. Deixe a janela preta aberta.
- Sem janela: `scripts\iniciar-segundo-plano.bat`. Para encerrar, use `scripts\parar.bat`.
- O robô começa **desligado** e no **modo assistente pessoal**: ele só envia para o seu Telegram privado e nunca publica em grupos.

## Começar rápido: MODO VITRINE (sem afiliados, ligado por padrão)

O robô envia **achadinhos ao seu Telegram privado sem link de afiliado**. A mensagem traz:

- foto;
- nome;
- preço;
- preço anterior e % OFF, só quando verificáveis;
- avaliação e vendas;
- loja;
- plataforma;
- link original do produto.

Ele nunca publica em grupos.

| Para buscar em | Você precisa | Precisa de afiliado? |
|---|---|---|
| Telegram (receber) | token do @BotFather (passo 3) | não |
| Mercado Livre | só o passo **5a** (aplicação gratuita de desenvolvedor) | **não**, pule o 5b |
| Shopee | AppID/Secret da Open API (passo 4) | a Shopee só oferece busca pela Open API **de afiliados**. Sem ela, a Shopee fica desativada (não usamos scraping) |

Para começar só com o Mercado Livre, faça os passos 3 e 5a, desmarque **Shopee ativa** no Painel e ligue o robô.

Quando quiser monetizar, desmarque **Modo vitrine** no Painel. Toda a parte de afiliados volta a funcionar, sem reinstalar nada.

## 3. Conectar o Telegram (obrigatório, ~3 min)

1. No Telegram, abra **@BotFather**, envie `/newbot`, escolha um nome e copie o **token**.
2. Abra o seu bot novo (link que o BotFather mostra) e envie **`/start`**.
3. No painel, vá em **Telegram / WhatsApp**. Cole o token, toque em **Salvar** e depois em **Testar bot**.
4. Toque em **🔎 Detectar meu chat privado** e depois em **Usar este chat**.

## 4. Conectar a Shopee (~5 min, mais a aprovação da Shopee)

1. Entre em <https://affiliate.shopee.com.br> com sua conta de afiliado. No menu, abra **Open API** e solicite o acesso. A aprovação é feita pela Shopee.
2. Com o acesso liberado, copie o **AppID** e o **Secret**.
3. No painel, vá em **Contas de Afiliados → Shopee**. Cole os dois, toque em **Salvar** e depois em **Testar conexão**.
4. Para conferir, cole o link de um produto em **Testar conversão de link**. Deve aparecer um link `s.shopee.com.br/...`.

## 5. Conectar o Mercado Livre (~10 min)

**a) Busca de produtos (API oficial)**

1. Entre em <https://developers.mercadolivre.com.br/devcenter> e toque em **Criar aplicação**.
2. Preencha os dados. Em **URI de redirect**, coloque uma página **sua** com https, por exemplo `https://github.com/projetonovochatgpt22-crypto/achadinhos-mlshopee`.
3. Copie o **Client ID** e o **Client Secret**.
4. No painel, vá em **Contas de Afiliados → Mercado Livre**. Preencha Client ID, Secret e Redirect URI (a mesma do passo 2) e toque em **Salvar**.
5. Toque em **🔗 Conectar conta ML** e autorize. O navegador vai para a página do passo 2 com `?code=TG-...` no endereço.
6. Copie esse endereço inteiro, cole no campo **"Enviar código"** do painel e envie. Deve aparecer **● conectado**. O código vale por poucos minutos e só funciona junto com o seu Secret.

**b) Links de afiliado (o ML não tem API para isso)**

1. Na **Central de Afiliados** do ML, gere um link de qualquer produto e abra-o.
2. No endereço final, copie os valores de `matt_word` e `matt_tool` e cole no painel.
3. Em **Testar conversão de link**, gere um link e abra-o. Confira na Central de Afiliados se o clique apareceu.
4. Só então marque **"Formato confirmado"**. Sem isso, as ofertas do ML ficam bloqueadas.

## 6. Ligar

1. Em **Configurações**, ajuste:
   - categorias;
   - preço mínimo e máximo;
   - máximo de ofertas por dia;
   - horário.
2. No **Painel**, confira que **Modo assistente pessoal** está marcado e toque em **▶ Ligar robô**.

As ofertas chegam no seu Telegram com botões:

- **📲 Compartilhar no WhatsApp**: você escolhe o grupo ou contato;
- **🛒 Abrir oferta**;
- **📋 Copiar link**.

## Dicas para funcionar o dia todo

- O PC precisa ficar **ligado, com internet e sem suspender**: **Configurações → Sistema → Energia → Suspender: Nunca** (na tomada).
- **Iniciar junto com o Windows** (opcional):
  1. Pressione **Win+R**, digite `shell:startup` e dê Enter.
  2. Crie nessa pasta um atalho para `scripts\iniciar-segundo-plano.bat`.
- **Dados e histórico** ficam em `dados\`. Credenciais ficam no `.env`. Nunca envie esses arquivos para ninguém.
- **Problemas:** veja a aba **Erros e Logs** do painel.
