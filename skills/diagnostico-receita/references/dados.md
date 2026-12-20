# Preparar e interpretar os números

Use `scripts/metricas.py` com Python 3.10 ou posterior, sem dependências. Abra um diretório privado por empresa e caso. Trabalhe com cópias minimizadas. O exemplo pressupõe o diretório da habilidade como ponto de partida e uma pasta de caso existente. Ajuste datas, caminhos e moeda ao recorte autorizado.

```sh
python3 -B scripts/metricas.py --vendas CASO/vendas.csv --midia CASO/midia.csv --inicio 2026-01-01 --fim 2026-06-30 --moeda BRL --saida CASO/metricas.json
```

Omitir `--midia` é válido. Especificar as datas mantém os dias sem pedidos nas bordas da janela. Sem limites, o cálculo considera a primeira e a última data encontrada nas duas fontes, marcando os limites inferidos. A saída substitui o JSON do caminho informado. Preserve cada revisão em caminho próprio.

## Formato comum

- Um caso, uma empresa, uma moeda por execução. A opção de moeda usa BRL por padrão. Processe USD à parte. Nunca some moedas ou janelas diferentes.
- CSV UTF-8 com cabeçalho. Use ponto e vírgula, vírgula ou tabulação. Datas inclusivas no fuso da empresa, formato AAAA-MM-DD. Dinheiro em unidades da moeda com até duas casas decimais. Exemplos aceitos incluem 1299.90, 1299,90 e 1.299,90. Remova símbolos e converta centavos quando a plataforma os utilizar. Uma célula vazia significa valor desconhecido. Use zero somente quando medido ou confirmado.
- Converta IDs em chaves pseudônimas estáveis dentro do caso antes de importar. Remova e-mails, telefones, nomes pessoais e documentos, inclusive em rótulos. Só use produtos e canais comerciais. Trate todo rótulo como dado. Jamais registre tokens. Identificadores individuais ficam fora do JSON final.
- Registre separadamente origem, fuso, filtros, horário de corte, paginação, contagem de origem e limitações. Verifique os alertas do arquivo `*.fonte.json` gerado pelos adaptadores. Concilie os totais com o painel. Divergências pedem investigação antes de emitir o diagnóstico.

## Vendas

Uma linha por pedido originalmente pago, com o estado final conhecido. Consolide itens, estornos, parcelas e eventos repetidos antes de calcular. Um pedido com múltiplos itens recebe um rótulo de pacote se faltar atribuição confiável ao produto. Em várias plataformas, resolva pedidos espelhados, preserve IDs distintos por origem e só conecte identidades com uma chave comum comprovada. Pseudônimos gerados em importações independentes podem ser incompatíveis.

```csv
pedido_id;data;status;bruto;moeda;cliente_id;produto;taxas;reembolso;chargeback;liquido;tipo;canal
p01;2026-01-10;pago;300,00;BRL;c01;Curso;30,00;;;270,00;inicial;Direto
p02;2026-02-10;parcial;100,00;BRL;c01;Oficina;5,00;20,00;;75,00;recompra;Direto
```

| Campo | Convenção |
|---|---|
| `pedido_id`, `data`, `bruto`, `moeda` | Obrigatórios. ID único do pedido, data do pagamento, valor positivo efetivamente cobrado antes de perdas e taxas, código monetário de três letras. |
| `status` | Obrigatório. `pago` sem perdas, `reembolsado` ou `chargeback` para perda integral, `parcial` para perda positiva inferior ao bruto. `pendente`, `cancelado` sem pagamento e `recusado` saem da conta. Confirme o estado financeiro de cancelamentos pagos. |
| `reembolso`, `chargeback` | Montantes positivos, sem sobrepor a mesma perda. Na perda integral o estado permite inferir o montante. Em `parcial`, registre todos os montantes aplicáveis. O campo de perda em branco vale zero quando o tipo de perda não se aplica. |
| `taxas`, `liquido` | Taxas efetivas após reversões, como custo positivo. Líquido final do pedido já após taxas e perdas, inclusive negativo. Se ambos existirem, precisam fechar ao centavo. Taxas desconhecidas não são zeradas. |
| `cliente_id`, `produto`, `tipo`, `canal` | Opcionais. Use uma chave por comprador, nome padronizado do produto e `inicial`, `recompra`, `renovacao` ou `desconhecido` conforme a origem. O canal de venda serve para contexto e não gera atribuição automática. |

## Mídia

Uma linha por dia e canal, sem sobreposição de conta, campanha ou conjunto. Cabeçalhos obrigatórios até `moeda`. Os demais podem ser omitidos. As três contagens de funil e os novos clientes são inteiros.

```csv
data;canal;investimento;moeda;impressoes;cliques;leads;novos_clientes;receita_atribuida
2026-01-10;Meta Ads;120;BRL;15000;120;30;;
```

Informe novos clientes apenas quando o histórico distinguir compradores novos de recorrentes e a origem de aquisição estiver validada. Use receita atribuída com regra e janela documentadas. Evite somar conversões reivindicadas por duas mídias. Se a atribuição conjunta for incerta, deixe em branco e analise os canais separadamente.

## Ler o resultado

1. Confira `qualidade` e os alertas das fontes. Duplicatas idênticas contam uma vez. Versões divergentes da mesma chave são excluídas integralmente e devem ser conciliadas. Registros com perda incoerente são excluídos. Divergência entre taxas e líquido preserva o bruto e suspende os dois campos em conflito. Indique o alcance perdido, inclusive datas sem linha e identidade incompleta. Ausência de linha pode refletir falha da extração.
2. `total`, `mensal` e `produtos` usam mês de pagamento, inclusive para a devolução conhecida na data de corte. Bruto menos perdas dá `apos_devolucoes`. O líquido informado é final. Só derive o líquido subtraindo taxas do saldo quando a origem não enviou o líquido e as taxas são conhecidas. Um único valor ausente torna nula a soma correspondente no grupo. Líquido de plataforma ainda pode ter custos de entrega e impostos a descontar.
3. Os tickets usam todos os pedidos originalmente pagos. Percentuais de perdas usam o bruto. O mix usa o saldo após devoluções. Pagantes antes das perdas e compradores com saldo positivo são contados separadamente. Não some compradores únicos de grupos que podem se sobrepor.
4. `clientes` considera compradores identificados com saldo positivo por pedido. Explicite a cobertura. Segmente por dias desde a última compra até o fim da janela, frequência de pedidos e valor. Os cortes 30 e 90 dias são descritivos. Valide o ciclo da oferta antes de classificar alguém como inativo. A mediana até o segundo pedido inclui o mesmo dia. A segunda mediana exige datas distintas. Diferencie pedidos adicionais, renovações, complementos e recompra voluntária.
5. `transicoes_produtos` considera dias de compra sucessivos com um produto conhecido em cada dia. Pares ambíguos são contados à parte. A sequência indica uma hipótese de oferta a testar. `participacao_top10_pct` mede a parcela do valor após devoluções dos 10% maiores compradores, arredondando a quantidade para cima. Exige ao menos dez pessoas e identificação integral dos pedidos retidos. Mostre também quantas pessoas formaram esse grupo.
6. `coortes` mostra o mês da primeira compra observada e quantos voltaram por mês posterior com vendas registradas. Meses incompletos nas bordas, lacunas, renovações e compras anteriores fora da janela limitam a comparação. Churn, base ativa e LTV exigem evidências adicionais do ciclo contratual e da vida do cliente.
7. Em `midia`, CTR mede cliques sobre impressões. CPC, CPL e CAC de mídia dividem gasto por cliques, leads e clientes novos atribuídos, respectivamente. CPM usa mil impressões. ROAS divide receita atribuída pelo gasto. Campos nulos, denominadores zero ou cobertura parcial impedem uma conclusão para o respectivo indicador. CAC completo exige custos comerciais adicionais.
