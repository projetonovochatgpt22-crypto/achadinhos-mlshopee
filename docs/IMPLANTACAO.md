# Implantação 24 h na nuvem — passo a passo pelo celular

> Nada aqui é executado automaticamente. Antes de criar contas, informar cartão ou assinar planos, leia a seção de custos de cada opção.

## Requisitos do robô

| Item | Necessário |
|---|---|
| Processo | 1 processo sempre ligado (painel + motor juntos). **Não pode "dormir".** |
| Memória / CPU | ~100–150 MB de RAM, CPU baixíssima |
| Disco persistente | pasta `/app/dados` (banco SQLite, logs e credenciais salvas pelo painel). Algumas dezenas de MB |
| Rede | saída HTTPS para Shopee, Mercado Livre, Telegram (e Meta, se usar WhatsApp) |
| Acesso ao painel | HTTPS + senha (`PAINEL_SENHA`, obrigatória fora do PC) |
| Variáveis | só `PAINEL_SENHA`. O resto você preenche no painel e fica salvo em `dados/.env`, no volume |

## Comparação das alternativas (preços conferidos em nov/2026; confirme no site antes de assinar)

| Opção | Custo | Funciona 24 h? | Disco persistente | Facilidade pelo celular | Observação |
|---|---|---|---|---|---|
| **Railway (plano Hobby)** | ~US$ 5/mês (inclui US$ 5 de uso). Teste: crédito único de US$ 5 | ✅ | ✅ volume | ⭐⭐⭐⭐⭐ tudo por cliques | **Recomendado pela praticidade.** Permite limite de gasto |
| **Oracle Cloud Always Free** | R$ 0 (pede cartão só para verificação) | ✅ | ✅ | ⭐⭐⭐ usa terminal no navegador | Contas gratuitas podem ter VM ociosa recolhida. Às vezes falta capacidade na região |
| **Google Cloud e2-micro (Free Tier)** | R$ 0 nas regiões us-west1/us-central1/us-east1 (pede cartão) | ✅ | ✅ 30 GB | ⭐⭐⭐ botão "SSH" no navegador | 1 GB de RAM basta. Servidor nos EUA (ok para APIs) |
| VPS barata (Hetzner, Contabo, etc.) | ~€ 4–6/mês | ✅ | ✅ | ⭐⭐⭐ | mesmo script da Oracle/Google |
| Render / Koyeb / Railway gratuitos | R$ 0 | ❌ dormem sem acesso | ❌ no grátis | — | **Não servem**: o robô para e perde dados |
| Fly.io | só pago (sem plano grátis para contas novas) | ✅ | ✅ | ⭐⭐ | exige linha de comando |
| Seu PC | R$ 0 | só com PC ligado | ✅ | — | já funciona hoje |

**Recomendação:**
- Para fazer tudo pelo celular com o mínimo de esforço, use o **Railway Hobby** (~US$ 5/mês) com limite de gasto configurado.
- Para custo zero, use o **Google Cloud e2-micro** (mais simples que a Oracle pelo celular) ou a **Oracle Always Free**, com o script automático.

---

## Opção A — Railway (mais fácil, ~US$ 5/mês)

1. No navegador do celular, abra **railway.com**, toque em **Login** e escolha **GitHub**.
2. Toque em **New Project → Deploy from GitHub repo** e escolha `achadinhos-mlshopee`. Se ele não aparecer, toque em *Configure GitHub App* e libere o repositório.
3. O Railway detecta o `Dockerfile` e o `railway.json` sozinho. **Antes de usar**, configure os itens abaixo.
4. **Variables** (aba do serviço) → **New Variable**: `PAINEL_SENHA` = uma senha forte, com **no mínimo 12 caracteres** (sem ela, ou se for curta, o robô não inicia). Use só essa variável; as credenciais vão pelo painel.
5. **Volume:** no canvas do projeto, toque no serviço → **Settings** (ou o botão **+ / New Volume**). Crie um volume com **Mount path** = `/app/dados`. **Sem esse volume, todo novo deploy apaga banco, histórico e credenciais.** O volume não pode ser criado pelo `railway.json`; é preciso fazer este passo à mão. Mantenha 1 réplica, porque volumes do Railway não são compartilhados entre réplicas.
6. **Settings → Networking → Generate Domain**. Você recebe um endereço `https://xxxx.up.railway.app`.
7. **Limite de gasto:** em **Account → Usage / Billing**, defina um *usage limit* (ex.: US$ 6). Assim nunca há cobrança surpresa.
8. Aguarde o deploy ficar **Active** (verde). Abra o endereço, digite qualquer usuário e a senha do passo 4.
9. No painel, em **Contas de Afiliados**, preencha Shopee, Mercado Livre e Telegram. No Mercado Livre, use como Redirect URI: `https://xxxx.up.railway.app/api/ml/callback`. Ela também deve estar cadastrada no DevCenter do ML.
10. Toque em **▶ Ligar robô**.

Para atualizar, basta fazer merge na `main` do GitHub: o Railway reimplanta sozinho e o volume mantém os dados.

---

## Opção B — Google Cloud e2-micro (gratuito)

1. Abra **console.cloud.google.com** e crie a conta. O cartão é pedido só para verificação; **não ative** o upgrade de faturamento pago.
2. Vá em **Compute Engine → Instâncias de VM → Criar instância** e preencha:
   - **Região:** `us-central1` (ou us-west1/us-east1). Só essas são gratuitas.
   - **Tipo de máquina:** `e2-micro`.
   - **Disco de inicialização:** Ubuntu 24.04 LTS, *Disco permanente padrão*, 30 GB.
   - **Firewall:** marque *Permitir tráfego HTTP* e *Permitir tráfego HTTPS*.
3. Toque em **Criar**. Depois toque no botão **SSH** da VM: abre um terminal no próprio navegador.
4. Cole e execute:
   ```bash
   curl -fsSL https://raw.githubusercontent.com/projetonovochatgpt22-crypto/achadinhos-mlshopee/main/scripts/instalar-servidor.sh | bash
   ```
5. No fim, aparecem **o endereço `https://<IP>.sslip.io` e a senha**. Anote os dois.
6. Abra o endereço no celular e configure como no passo 9 da opção A. A Redirect URI do ML fica `https://<IP>.sslip.io/api/ml/callback`.

> ⚠️ Confira na página *Free Tier* do Google se o **IP externo** da VM está coberto na sua conta. O Google passou a cobrar endereços IPv4 externos, e a regra pode mudar. Se o painel de faturamento mostrar custo previsto, me avise antes de continuar. Para o endereço `sslip.io` não mudar, o IP precisa ser fixo (*Reservar IP estático*), o que também pode ter custo.

---

## Opção C — Oracle Cloud Always Free (gratuito)

1. Crie a conta em **oracle.com/cloud/free**. Escolha a região **Brazil East (São Paulo)** ou **Vinhedo**. Ela não pode ser trocada depois.
2. Abra o **Cloud Shell** (ícone `>_` no topo) e gere sua chave:
   ```bash
   ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519 && cat ~/.ssh/id_ed25519.pub
   ```
   Copie a linha exibida.
3. Vá em **Compute → Instances → Create instance** e preencha:
   - **Image:** Ubuntu 24.04.
   - **Shape:** *Ampere VM.Standard.A1.Flex* com 1 OCPU e 6 GB. Se der "out of capacity", use *VM.Standard.E2.1.Micro*.
   - **Networking:** marque *Assign a public IPv4 address*.
   - **SSH keys:** *Paste public keys* e cole a linha do passo 2.
4. Libere as portas 80 e 443: **Networking → Virtual Cloud Networks → sua VCN → Security Lists → Default → Add Ingress Rules**. Use Source `0.0.0.0/0`, TCP, porta `80`; repita para a porta `443`.
5. No Cloud Shell, conecte com `ssh ubuntu@<IP-PÚBLICO>` e rode o mesmo comando `curl ... | bash` da opção B.
6. Anote o endereço e a senha exibidos e configure o painel.

> ⚠️ A Oracle pode **recolher VMs gratuitas "ociosas"** (uso muito baixo por 7 dias), e o robô usa pouca CPU. A conversão da conta para *Pay As You Go* evita isso e continua sem custo dentro dos limites gratuitos. Porém, ela habilita cobrança se algo passar do limite, então **só faça com sua decisão**.

---

## Atualizar, backup e migração

- **Atualizar** (Google/Oracle/VPS): `bash ~/achadinhos-mlshopee/scripts/atualizar-servidor.sh`. No Railway a atualização é automática a cada merge na `main`.
- **Backup:** com o painel aberto, acesse `https://SEU-ENDERECO/api/backup` para baixar uma cópia do banco.
- **Levar os dados do PC para a nuvem:** copie a pasta `dados/` do PC para a pasta `dados/` do servidor antes de iniciar. Isso não se aplica ao Railway; nele, recomece do zero e configure pelo painel.
- **Credenciais:** ficam em `dados/.env`, dentro do volume, e não vão para o GitHub. O repositório é **público**: nunca coloque tokens em arquivos do projeto.
- Se você definir uma credencial como variável da plataforma (Railway Variables), ela **tem prioridade** sobre o que for salvo no painel. Prefira escolher um único lugar: o painel.
