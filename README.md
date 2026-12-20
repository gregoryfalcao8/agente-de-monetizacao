# Agente de Monetização

Descubra onde a sua base de clientes pode gerar mais receita. O agente conduz uma entrevista, cruza as respostas com dados de vendas e mídia e prepara um dossiê de decisão em 12 capítulos. Para cada oportunidade, ele apresenta as evidências, as premissas e um teste para medir o resultado.

## Comece pela conversa

Clone o repositório público por HTTPS. Você pode fazer isso sem login no GitHub.

```sh
git clone https://github.com/gregoryfalcao8/agente-de-monetizacao.git
cd agente-de-monetizacao
```

Abra a pasta no Codex e envie a mensagem abaixo. Se usar outro assistente com acesso a arquivos, peça que ele leia [as instruções do agente](skills/diagnostico-receita/SKILL.md) antes de começar.

> Inicie o Agente de Monetização. Quero descobrir qual oferta faz sentido para quem já comprou de mim. Faça uma pergunta por vez.

Você pode começar só com a conversa. Quando faltar uma evidência, o agente pede o dado que ajudaria a decidir. Você escolhe se quer responder, entregar um extrato ou autorizar uma consulta. Antes de fechar o dossiê, o agente apresenta a recomendação principal para você conferir.

Também há um [ZIP do plugin](https://github.com/gregoryfalcao8/agente-de-monetizacao/releases/latest/download/Agente-de-Monetizacao.zip) para ambientes que aceitam o formato Agent Plugins. O ZIP contém a habilidade, os scripts e a configuração da conexão Cakto. A conversa depende de um assistente de IA.

## Experimente com dados fictícios

Na pasta clonada, envie este pedido ao assistente.

> Faça uma simulação com os arquivos exemplos/vendas.csv e exemplos/midia.csv de janeiro e fevereiro de 2026, em reais. Mostre quanto sobrou depois de devoluções e taxas, separe recompra de renovação e explique o que falta para avaliar o retorno da mídia. Não consulte contas externas.

Para conferir as contas diretamente, use Python 3.10 ou mais recente com a base de fusos horários do sistema. Os scripts usam a biblioteca padrão.

```sh
python3 -B skills/diagnostico-receita/scripts/metricas.py \
  --vendas exemplos/vendas.csv --midia exemplos/midia.csv \
  --inicio 2026-01-01 --fim 2026-02-28 --moeda BRL \
  --saida metricas-exemplo.json
```

No exemplo, seis pedidos somam R$ 2.100. Ao descontar R$ 250 de reembolsos, R$ 200 de chargeback e R$ 170 de taxas, restam **R$ 1.480 antes da mídia**. A operação investiu R$ 170 em anúncios. Como o extrato não atribui vendas aos anúncios, o retorno sobre o investimento em mídia fica em aberto.

## Dados e conexões

| Fonte | Como usar |
| --- | --- |
| Conversa e arquivos | Relate os números ou envie [extratos de vendas e mídia](skills/diagnostico-receita/references/dados.md). |
| Cakto | Autorize sua conta em um cliente com suporte ao MCP configurado em [mcp.json](mcp.json) ou use o adaptador local. |
| Hotmart e Meta Ads | Configure o acesso local conforme o [guia de conexões](skills/diagnostico-receita/references/conexoes.md). |
| Google Ads e HubSpot | Siga o [guia de canais](skills/diagnostico-receita/references/canais.md) para consultar campanhas e negócios. |

Cada pessoa autoriza as próprias contas. O agente usa as conexões apenas para leitura. Guarde credenciais no ambiente local, fora da conversa. Mantenha arquivos reais, fichas e dossiês em uma pasta privada fora deste repositório. Os arquivos em `exemplos/` são fictícios.

## O que você recebe

O [dossiê](skills/diagnostico-receita/references/devolutiva.md) reúne o diagnóstico, as oportunidades por público, a sequência de ofertas, o plano de ação, os experimentos e os critérios para continuar ou interromper cada iniciativa. O agente identifica o que foi medido, declarado ou simulado e registra as lacunas.

Em ambientes que executam Python e gravam arquivos, a entrega inclui HTML navegável, Markdown editável e memória de cálculo em JSON. Nos demais, o assistente apresenta o conteúdo na conversa.

## Testes locais

Execute os dois comandos na raiz do repositório. Os testes usam dados fictícios e funcionam sem acesso às contas.

```sh
python3 -B -m unittest discover -s tests
python3 -B tests/fluxo.py
```
