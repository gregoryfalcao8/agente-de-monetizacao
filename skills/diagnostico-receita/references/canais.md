# Leitura local de Google Ads e HubSpot

Use somente se a pessoa autorizou o acesso à conta em questão, a execução local com Python 3.10 ou posterior está disponível e as credenciais já estão configuradas no ambiente da empresa. Confirme a conta de origem e a pasta isolada do caso. Nunca exiba valores de variáveis, cabeçalhos, tokens, respostas brutas ou credenciais. Se faltar acesso, prossiga com uma exportação ou peça totais agregados. Não abra contas, amplie permissões nem solicite segredos na conversa.

Execute a partir da pasta da habilidade, com caminhos de saída novos na pasta privada do caso. Os exemplos usam identificadores, datas e caminhos ilustrativos. O script não instala dependências e não faz alterações remotas. A gravação local começa após validar todas as páginas.

## Google Ads

Use uma conta anunciante de cada vez. As variáveis necessárias são `GOOGLE_ADS_ACCESS_TOKEN` para o token OAuth vigente e `GOOGLE_ADS_DEVELOPER_TOKEN` para o token do desenvolvedor. Para acesso por conta administradora, use também `GOOGLE_ADS_LOGIN_CUSTOMER_ID`. O identificador em `--conta` sempre representa o anunciante.

```sh
python3 scripts/canais.py google --conta 1234567890 --inicio 2026-05-01 --fim 2026-05-31 --moeda BRL --saida /pasta/do/caso/google.csv
```

A [consulta de relatórios do Google Ads](https://developers.google.com/google-ads/api/rest/examples) usa o método de busca por POST, com consulta GAQL fixa e [paginação por token](https://developers.google.com/google-ads/api/docs/reporting/paging). O período inclui as duas datas e cobre até 366 dias no fuso da conta. O script verifica a moeda, mantém os dias que a plataforma retornou e informa o fuso e a contagem de dias sem linha. Se a janela incluir hoje, indique que o dia pode estar parcial. Evite preencher ausências com zeros.

O CSV diário contém `data,canal,investimento,moeda,impressoes,cliques` para uso em `metricas.py --midia`. O gasto é convertido de milionésimos e arredondado para centavos por dia. Pode haver diferença de arredondamento na soma mensal. Antes de combinar várias contas, confira datas, moedas, fusos e sobreposições. Consolide uma única linha por canal e dia. Este relatório permite avaliar custo por clique e taxa de cliques. Leads, vendas, receita atribuída, CAC e retorno dependem de evidência adicional.

## HubSpot CRM

Use `HUBSPOT_ACCESS_TOKEN` da conta autorizada com permissão de leitura de negócios. Confirme externamente qual empresa está vinculada ao token. A [listagem de negócios](https://developers.hubspot.com/docs/api-reference/2026-03/crm/objects/deals/get-deals) usa GET, sem consultar contatos ou associações.

```sh
python3 scripts/canais.py hubspot --saida /pasta/do/caso/hubspot.json
```

Essa consulta lê a posição atual de todos os negócios não arquivados visíveis ao token. Se a pessoa autorizar só um intervalo ou pipeline, use uma exportação filtrada. O JSON registra horário UTC, total de negócios e grupos por identificadores internos de pipeline e etapa e por moeda. Cada grupo exibe volume, contagem com e sem valor informado e soma decimal dos valores conhecidos. Sem moeda ou sem valor utilizável, a soma fica nula. Identificadores ausentes permanecem nulos. Peça a legenda das etapas quando necessário. Não associe nomes, probabilidade ou significado a códigos desconhecidos.

Mantenha o resumo comercial separado das vendas pagas. O valor de uma oportunidade não comprova recebimento. A distribuição atual inclui diferentes datas de entrada e não mede conversão histórica, tempo de permanência ou perda entre etapas. Para isso, procure histórico de mudanças e grupos com janela comparável.

## Limites

As conexões usam os domínios oficiais fixos e recusam redirecionamentos. O limite é de 1.000 páginas, com até 100 negócios por página no HubSpot, 8 MB por resposta e 30 segundos por operação de rede. Cursor repetido, página inválida, acesso negado, excesso de requisições ou dados inconsistentes encerram a consulta. Descarte qualquer arquivo interrompido durante a escrita. Registre a limitação e use nova extração completa ou exportação autorizada antes de apresentar totais.
