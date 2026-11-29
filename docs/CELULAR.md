# Usar pelo celular Android (versão Web) — custo R$ 0

A versão Web é **o mesmo robô** que roda no Windows: o mesmo motor, os mesmos filtros e o mesmo sistema de afiliados. Você só abre o painel pelo navegador do celular. O PC precisa estar ligado com o robô aberto.

## Em casa (mesmo Wi-Fi)

1. No PC, dê dois cliques em **`scripts\iniciar-celular.bat`**. Na primeira vez, ele pede para criar a **senha do painel**, com no mínimo 12 caracteres.
2. Se o Windows perguntar sobre o **Firewall**, marque **Redes privadas** e clique em **Permitir**.
3. A janela mostra um endereço como `No celular (mesmo Wi-Fi): http://192.168.0.10:8000`.
4. No Chrome do Android, abra esse endereço. Use qualquer usuário e a sua senha.
5. A aba **🛍️ Achadinhos** abre sozinha. Ela mostra:
   - fotos, preços e descontos;
   - status de cada produto (aprovado, na fila, enviado, descartado e o motivo);
   - histórico de preço e de envios;
   - filtros e busca;
   - botão de **ligar/desligar** o robô.
6. **Atalho na tela inicial (opcional):** menu ⋮ do Chrome → **Adicionar à tela inicial**.

> A rede Wi-Fi do PC precisa estar como **Rede privada** no Windows: Configurações → Rede e Internet → Wi-Fi → propriedades. Em rede pública, o Firewall bloqueia o celular.

## Fora de casa (Tailscale, grátis, sem cartão)

O Tailscale cria uma **rede privada criptografada** entre o PC e o celular. O painel continua sem ficar exposto na internet.

1. Crie uma conta gratuita em <https://tailscale.com> com Google ou Microsoft. O plano pessoal é gratuito e não pede cartão.
2. Instale o Tailscale no **PC (Windows)** e no **Android** (Play Store) e entre **com a mesma conta** nos dois.
3. No app do Tailscale, veja o IP do PC (começa com `100.`).
4. No celular, com o Tailscale ligado, abra `http://100.x.y.z:8000`, usando o IP do passo 3.

## Segurança

- O painel **sempre pede senha** quando aberto para a rede. Sem a senha, o robô não inicia nesse modo. Depois de 10 senhas erradas, o acesso fica bloqueado por 15 minutos.
- Em casa, a conexão é HTTP dentro da sua rede: use só no seu Wi-Fi. Pelo Tailscale, o tráfego já vai criptografado.
- O link de **oferta** exibido é sempre o **link de afiliado validado**. Sem ele, o card mostra **🔗 Gerar link de afiliado**, que valida antes de exibir. **Ver na loja** é a página original do produto, só para consulta.

## Usar só no PC (sem celular)

Continue usando `scripts\iniciar.bat`. O painel fica acessível apenas no próprio PC.
