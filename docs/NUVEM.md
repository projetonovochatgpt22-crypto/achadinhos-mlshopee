# Robô na nuvem (GitHub Actions) — funciona sem o seu PC, R$ 0, sem cartão

O GitHub roda **o mesmo robô** do Windows a cada 30 minutos, com as mesmas regras e o mesmo sistema de afiliados. Ele:

1. pesquisa na Shopee e no Mercado Livre;
2. aprova pelos critérios originais;
3. gera o link de afiliado validado;
4. envia **só ao seu Telegram privado**;
5. atualiza a página de achadinhos para o celular.

Tudo se configura pelo site do GitHub, inclusive pelo celular. Nenhuma credencial vai para o código.

## 1. Ligar a página (uma vez)

**Settings → Pages → Build and deployment → Source: GitHub Actions.**

## 2. Cadastrar as credenciais (uma vez)

Vá em **Settings → Secrets and variables → Actions**. Na aba **Secrets**, toque em **New repository secret** e cadastre:

| Nome do secret | O que colar | Obrigatório |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | token do @BotFather | **sim** |
| `SHOPEE_APP_ID` / `SHOPEE_APP_SECRET` | credenciais da Open API de afiliado Shopee | para a Shopee |
| `ML_CLIENT_ID` / `ML_CLIENT_SECRET` | da sua aplicação no DevCenter do ML | para o ML |
| `ML_REDIRECT_URI` | a mesma URI cadastrada no DevCenter (ex.: o endereço deste repositório) | para o ML |
| `ML_AFILIADO_MATT_WORD` / `ML_AFILIADO_MATT_TOOL` | valores do seu link da Central de Afiliados | para o ML |
| `TELEGRAM_CHAT_ID` | seu ID no Telegram | não, é detectado sozinho |
| `ESTADO_CHAVE` | uma senha longa qualquer (protege o histórico) | não, usa o token do bot |

Na aba **Variables**, depois de confirmar que os cliques do link do ML aparecem na sua Central de Afiliados, crie `ML_LINK_CONFIRMADO` com o valor `true`. Sem isso, nenhuma oferta do ML é enviada.

## 3. Avisar o seu bot

No Telegram, mande `/start` para o seu bot. Faça isso pouco antes da primeira rodada, porque o Telegram guarda o aviso só por 24 h. O robô encontra o seu chat privado sozinho e só envia para ele.

## 4. Conectar o Mercado Livre (uma vez)

1. No navegador, abra o endereço abaixo, trocando `SEU_CLIENT_ID` e `SUA_URI` pelos seus valores:
   `https://auth.mercadolivre.com.br/authorization?response_type=code&client_id=SEU_CLIENT_ID&redirect_uri=SUA_URI`
2. Autorize. O navegador vai para a sua URI com `?code=TG-...` no endereço. **Copie esse endereço inteiro.**
3. No GitHub, vá em **Actions → Robô na nuvem → Run workflow**, cole o endereço no campo e toque em **Run workflow**.

O código vale por poucos minutos e é usado uma única vez, nessa mesma rodada. Sem o seu Client Secret ele não serve para nada.

## 5. Pronto

- **Primeira rodada:** em **Actions → Robô na nuvem → Run workflow**, toque em **Run workflow**. Ou espere até 30 minutos.
- **Endereço da página:** aparece em **Settings → Pages**. Normalmente é `https://<seu-usuario>.github.io/achadinhos-mlshopee/`.
- **Regras:** valem os padrões do projeto. Para mudar, edite `config/ajustes.json` usando as mesmas chaves da aba Configurações do painel, por exemplo `{"desconto_min_pct": 20, "max_ofertas_dia": 30}`.

## Bom saber

- **Página pública:** a página fica pública para quem tiver o endereço, porque página privada exige plano pago. Ela não mostra nenhuma credencial e pede aos buscadores para não indexá-la.
- **Histórico:** fica no cache do Actions, **criptografado**. Se ficar mais de 7 dias sem rodar, o GitHub apaga esse cache e o robô recomeça do zero. Nesse caso, conecte o ML de novo pelo passo 4.
- **Pausa por inatividade:** o GitHub pausa agendamentos depois de 60 dias sem atividade no repositório. Basta reativar em **Actions**.
- **Horário:** os horários do Actions podem atrasar alguns minutos.
- **Problemas:** em **Actions**, abra a última rodada e o passo **Rodada do robô**. Ele mostra o que foi pesquisado e enviado, e os erros, sem expor segredos.
- **Busca do ML bloqueada (403):** se aparecer esse erro, é o bloqueio que o Mercado Livre aplica a algumas aplicações. Fale comigo antes de mudar algo.
