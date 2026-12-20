# Agente de Monetização

O que oferecer a quem já comprou de você? Abra o agente no **Claude Code** ou no **Codex**. Ele faz uma pergunta por vez, confere as vendas, identifica os grupos com sinais de interesse e entrega um dossiê com a próxima oferta a testar, as contas e o plano de ação.

[**Baixar para Claude Code e Codex**](https://github.com/gregoryfalcao8/agente-de-monetizacao/releases/latest/download/Agente-de-Monetizacao-Claude-Code-Codex.zip) · [Ver um dossiê fictício de 12 capítulos](exemplos/dossie-simulado.md)

## 1. Abra a pasta no seu assistente

Use um computador com acesso ao Claude Code ou ao Codex. O download é público e dispensa conta no GitHub. O uso do assistente depende do seu próprio acesso a ele.

Extraia o ZIP e abra a pasta **agente-de-monetizacao** que contém `CLAUDE.md`, `AGENTS.md` e a pasta `skills`. Mantenha todas as subpastas, inclusive as ocultas. Se baixou o código pelo botão do GitHub, a pasta pode terminar em `-main`.

| Se você usa | Onde abrir | O que enviar na conversa |
| --- | --- | --- |
| [Claude Code](https://code.claude.com/docs/en/desktop) | No aplicativo Claude, entre na aba **Code**, escolha o ambiente local e selecione a pasta extraída. | Digite `/monetizacao` e pressione Enter. |
| [Codex](https://developers.openai.com/codex/quickstart) | Abra a pasta como projeto local no Codex e inicie uma conversa nessa pasta. | Envie **Inicie o Agente de Monetização. Faça uma pergunta por vez.** Na CLI, também pode usar `$monetizacao`. |

Se a ferramenta pedir permissão, confira a pasta e os arquivos antes de autorizar. Os atalhos são para a conversa do assistente. Se o atalho não aparecer, abra uma nova conversa na pasta certa e cole esta mensagem em qualquer um dos dois.

> Leia `skills/diagnostico-receita/SKILL.md` e siga as instruções. Inicie o Agente de Monetização. Quero descobrir o que oferecer a quem já comprou de mim. Faça uma pergunta por vez.

<details>
<summary>Prefere usar o terminal ou já clonou o projeto?</summary>

Com Git e a ferramenta escolhida instalados, execute uma única vez.

```sh
git clone https://github.com/gregoryfalcao8/agente-de-monetizacao.git
cd agente-de-monetizacao
```

Se já tiver o clone, abra a pasta dele e rode `git pull --ff-only` para obter a versão atual. Se já tiver extraído o ZIP, abra um terminal nessa pasta. Inicie **um** dos dois assistentes com `claude` ou `codex`, entre na sua conta se necessário e use o atalho correspondente dentro do chat.

Consulte os guias de [Claude Code](https://code.claude.com/docs/en/quickstart) e [Codex](https://developers.openai.com/codex/cli). Os comandos do projeto usam as [habilidades do Claude Code](https://code.claude.com/docs/en/skills) e [do Codex](https://developers.openai.com/codex/skills). Para clientes que importam Agent Plugins, existe também um [pacote separado do plugin](https://github.com/gregoryfalcao8/agente-de-monetizacao/releases/latest/download/Agente-de-Monetizacao.zip).

</details>

## 2. Conte o que vende e o que precisa decidir

Comece com uma frase, mesmo que ainda esteja sem planilhas. Um exemplo de primeira resposta seria este.

> Vendo uma formação por R$ 600. Alguns alunos pedem ajuda para aplicar o método. Quero decidir se ofereço uma oficina paga ou se esse pedido já faz parte do suporte que prometi.

O agente aproveita o que você já contou e pede o próximo dado que pode alterar a decisão. Diga o período que deseja analisar, o público, o preço, as ofertas anteriores, os custos e a capacidade de entrega conforme as perguntas surgirem. Se faltar um número, diga que ainda não sabe.

## 3. Compartilhe só o que ajuda na decisão

Guarde uma cópia sem dados pessoais em uma pasta privada, fora do projeto. Anexe a cópia ao chat, se a ferramenta permitir, ou indique o caminho completo e autorize a leitura desse arquivo. Outra opção é colar uma tabela de totais por período e produto. Nunca envie dados comerciais pelo GitHub.

| O que você quer entender | O que ajuda a responder |
| --- | --- |
| Vendas e perdas | [Vendas em CSV](exemplos/vendas.csv) com uma linha por pedido. Para o cálculo direto use `pedido_id`, `data`, `status`, `bruto` e `moeda`. Acrescente produto, taxas, reembolsos e contestações quando disponíveis. |
| Recompra e renovação | Use o mesmo código anônimo, como `C001`, para o mesmo comprador em todas as compras. Inclua `cliente_id`, `produto` e `tipo` de pedido. Informe se a renovação é automática. |
| Custo de aquisição | [Mídia em CSV](exemplos/midia.csv) com `data`, `canal`, `investimento` e `moeda`. Se houver, inclua leads, novos clientes e receita atribuída, com a regra de atribuição. |
| Próxima oferta | Resuma em texto os pedidos recorrentes, objeções, respostas de pesquisas, motivos de desistência, custos, equipe e vagas disponíveis. |

Se usar Excel ou Google Planilhas, exporte a aba desejada em CSV UTF-8. Se as colunas tiverem outros nomes, peça ao agente que confira a correspondência antes de calcular. Os [formatos e critérios](skills/diagnostico-receita/references/dados.md) detalham datas, moeda e tratamento das perdas.

**Privacidade.** Retire nomes, telefones, e-mails, documentos e dados de pagamento. Nunca cole senhas, tokens ou códigos de login. Use somente fontes que pode compartilhar com o assistente escolhido.

### Conectar uma plataforma é opcional

Cada conexão exige configuração e autorização do titular. O download por si só não conecta a sua conta. Delimite a fonte, a conta e o período. Por exemplo, “Consulte somente os pedidos e reembolsos da minha conta Cakto de janeiro a março de 2026, em reais”. O agente só faz consultas. Se não houver conexão, use o CSV ou os totais.

- [Cakto, Hotmart e Meta Ads](skills/diagnostico-receita/references/conexoes.md) contam com adaptadores de leitura local. A Cakto também oferece conexão via MCP.
- [Google Ads e HubSpot](skills/diagnostico-receita/references/canais.md) permitem analisar, respectivamente, os totais diários da conta e os negócios na etapa atual.

<details>
<summary>Como configurar o MCP da Cakto pelo terminal</summary>

Confira primeiro se a conexão já existe. Se ainda não existir, use apenas o procedimento do seu assistente. A configuração do Codex pode ficar disponível em outros projetos. Escolha acesso de leitura no provedor e confirme a conta antes de consultar dados.

**Claude Code** — na pasta do projeto, execute o comando abaixo. Abra o Claude Code, digite `/mcp` na conversa e escolha a conexão para autenticar. [Guia oficial do Claude Code](https://code.claude.com/docs/en/mcp).

```sh
claude mcp add --transport http cakto https://mcp.cakto.com.br
```

**Codex** — execute o primeiro comando. Se a autenticação ainda estiver pendente, execute o segundo e conclua no navegador. [Guia oficial do Codex](https://developers.openai.com/codex/mcp).

```sh
codex mcp add cakto --url https://mcp.cakto.com.br
codex mcp login cakto
```

Reabra a sessão e peça para conferir a conexão sem exibir dados da conta. Se o provedor não aceitar o acesso, continue com uma exportação.

</details>

## 4. Confira a recomendação e peça o dossiê

O agente apresenta a conclusão principal e a dúvida que mais pode mudar a decisão. Corrija o que for preciso. Quando estiver pronto, peça a entrega.

> Gere meu dossiê de monetização. Mostre a oportunidade prioritária, para quem fazer a oferta, quanto o teste pode custar e como saber se vale repetir. Se faltar algum dado, entregue uma prévia e diga o que falta.

O [dossiê de 12 capítulos](skills/diagnostico-receita/references/devolutiva.md) separa dados observados de estimativas. Inclui diagnóstico, segmentos, oportunidades, plano de ação, sugestões de mensagens, métricas e cenários de retorno quando houver base para calculá-los. O agente prepara a proposta e deixa a execução da campanha com você.

Com Python 3.10 ou superior, uma base de fusos horários e permissão para gravar na pasta privada, o agente entrega **dossie.html** para abrir no navegador, **dossie.md** para editar e **calculos.json** para conferir as contas. Sem execução local, a análise vem no chat. Sem vendas e base verificáveis, com divergências relevantes ou antes da sua revisão, a versão é preliminar.

## Experimente antes de fornecer seus dados

O [dossiê de exemplo](exemplos/dossie-simulado.md) mostra uma empresa fictícia com 2.640 pedidos. Para experimentar a entrevista e os cálculos, há também um exemplo menor, independente, com seis pedidos. Cole esta mensagem em uma conversa nova.

> Inicie o Agente de Monetização. Faça uma simulação curta com exemplos/vendas.csv e exemplos/midia.csv de janeiro e fevereiro de 2026 em reais. Use os scripts locais sem gravar arquivos nem consultar contas. Diga quanto sobrou depois das perdas e taxas, separe recompra de renovação e mostre o que falta para medir o retorno dos anúncios.

O exemplo menor soma R$ 2.100 em vendas e deixa **R$ 1.480 antes da mídia** depois de R$ 250 de reembolsos, R$ 200 de contestações e R$ 170 de taxas. Uma pessoa fez uma nova compra e outra renovou. Os dados de mídia registram R$ 170 de investimento, sem atribuição de vendas suficiente para medir o retorno.

## Verificação técnica

Execute os testes na raiz com Python 3.10 ou superior e a base de fusos horários disponível. Os testes usam a biblioteca padrão, dados fictícios e serviços simulados.

```sh
python3 -B -m unittest discover -s tests
python3 -B tests/fluxo.py
```

Para gerar apenas o resumo numérico do exemplo pequeno, use o comando abaixo. Ele grava ou substitui `metricas-exemplo.json`.

```sh
python3 -B skills/diagnostico-receita/scripts/metricas.py \
  --vendas exemplos/vendas.csv --midia exemplos/midia.csv \
  --inicio 2026-01-01 --fim 2026-02-28 --moeda BRL \
  --saida metricas-exemplo.json
```
