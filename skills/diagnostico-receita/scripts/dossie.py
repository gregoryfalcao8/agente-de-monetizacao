"""Gera HTML autônomo, Markdown e memória de cálculo a partir da ficha, narrativa e dados do mesmo caso."""
from html import escape as esc
from pathlib import Path
from decimal import Decimal as D, ROUND_CEILING, ROUND_HALF_UP
import argparse, json, os, re
from caso import extratos, exigir, ler, avaliar, texto, gravar, validar_origens
from metricas import calcular

CAP = {
    'escopo':'Mandato e base de evidências','glossario':'Glossário de decisão',
    'resumo':'Resumo executivo','quantitativo':'Diagnóstico quantitativo',
    'oferta':'Cliente, proposta de valor e esteira','pesquisa':'Voz de leads e clientes',
    'oportunidades':'Oportunidades de monetização','plano':'Plano de ação e caixa',
    'experimentos':'Experimentos e critérios de decisão','conteudo':'Conteúdo e criativos',
    'medicao':'Métricas e instrumentação','retorno':'Retorno, equilíbrio e sensibilidade'
}
TIPOS={'evidencia':'Evidência','calculo':'Cálculo','relato':'Relato','hipotese':'Hipótese','decisao':'Decisão proposta','lacuna':'Limitação','metodo':'Método'}
def modelo(f):
    return dict(caso=f['caso'],versao=f['versao'],titulo="",direcao="",referencias=[],fontes_numeros=[],cenarios=[],
                capitulos={k:[dict(titulo="",tipo="evidencia",texto="",refs=[])] for k in CAP})
def refs(seq,f):
    exigir(isinstance(seq,list) and bool(seq) and set(seq)<=set(f['fontes']),"Uma referência está ausente ou aponta para outra ficha.")
def checar(n,f):
    exigir(set(n)==set(modelo(f)) and n['caso']==f['caso'] and type(n['versao']) is int and n['versao']==f['versao'],"Narrativa de outro caso, versão ou estrutura.")
    exigir(texto(n['titulo']) and texto(n['direcao']),"Título e direção precisam ser específicos.")
    refs(n['referencias'],f)
    if n['fontes_numeros']!=[]:refs(n['fontes_numeros'],f)
    exigir(set(n['capitulos'])==set(CAP),"Entregue os 12 capítulos.")
    for k,blocos in n['capitulos'].items():
        exigir(isinstance(blocos,list) and blocos,"Falta analisar "+k)
        for b in blocos:
            exigir(set(b)<={'titulo','tipo','texto','refs','tabela'} and b['tipo'] in TIPOS and texto(b['titulo']) and texto(b['texto']),"Bloco incompleto em "+k)
            refs(b['refs'],f)
            if 'tabela' in b:
                tb=b['tabela']
                exigir(len(tb)>=2 and 2<=len(tb[0])<=8 and all(isinstance(l,list) and len(l)==len(tb[0]) and all(texto(c) for c in l) for l in tb),"Tabela inválida em "+k)
    exigir(isinstance(n['cenarios'],list),"Cenários inválidos.")
    for c in n['cenarios']:refs(c['refs'],f)
def fmt(v,d=0):
    if v is None:return "n/d"
    return f'{D(str(v)).quantize(D(1).scaleb(-d),rounding=ROUND_HALF_UP):,.{d}f}'.translate(str.maketrans(',.','.,'))
def perc(v):return fmt(v,2)+'%' if v is not None else "n/d"
def dinheiro(v,m):return ("R$" if m=="BRL" else m)+" "+fmt(v,2) if v is not None else "n/d"
def num(x):
    exigir(type(x) in (int,float) and 0<=x<=10**14,"Premissa inválida ou negativa.")
    return D(str(x))
def projetar(c):
    exigir(set(c)=={'acao','premissa','publico','capacidade','preco','custo_unitario','custo_fixo','base_pct','taxas_pct','refs'} and texto(c['acao']) and texto(c['premissa']),"Revise as premissas do cenário.")
    N,C=c['publico'],c['capacidade']
    exigir(all(type(x) is int and 0<x<=10**10 for x in (N,C)),"Público e capacidade devem ser inteiros positivos.")
    p,v,g=map(num,[c['preco'],c['custo_unitario'],c['custo_fixo']])
    exigir(p>0,"Preço inválido.")
    exigir(all(x==x.quantize(D("0.01")) for x in (p,v,g)),"Use no máximo duas casas decimais nos valores monetários.")
    exigir(isinstance(c["taxas_pct"],list),"Informe as três taxas em uma lista.")
    t=[num(x) for x in c['taxas_pct']]
    base=num(c['base_pct'])
    exigir(len(t)==3 and t[0]<t[1]<t[2]<=100 and base<=100,"Informe três taxas distintas e crescentes entre 0 e 100.")
    margem=p-v
    normal=min(C,int(N*base/100))
    extra=int((g/margem).to_integral_value(rounding=ROUND_CEILING)) if margem>0 else None
    linhas=[]
    for label,taxa in zip(["Piso","Central","Agressivo"],t):
        demanda=int(N*taxa/100)
        vendas=min(C,demanda)
        inc=vendas-normal
        res=inc*margem-g
        linhas.append(dict(nome=label,taxa_pct=float(taxa),demanda=demanda,vendas=vendas,
                    bruto=float(p*vendas),incremento_bruto=float(inc*p),contribuicao_adicional=float(res),
                    roi_pct=float(res/g*100) if g else None))
    return dict(premissas=c,sem_acao=normal,adicionais_para_equilibrio=extra,
                equilibrio_possivel=extra is not None and normal+extra<=min(C,N),leituras=linhas)

def tabela(cab,linhas):
    return [cab]+list(linhas)
def anexar(n,f,m,projs):
    caps=n['capitulos']
    def bloco(k,t,desc,ref,tb=None,tipo='calculo'):
        b=dict(titulo=t,texto=desc,refs=ref,tipo=tipo)
        if tb and len(tb)>1:b['tabela']=tb
        caps[k].append(b)
    moeda=f['moeda']
    br=lambda v:dinheiro(v,moeda)
    for j in projs:
        c=j['premissas']
        equi=j['adicionais_para_equilibrio']
        ponto=(f"{equi} vendas adicionais para empatar." if equi is not None else "A unidade não gera contribuição positiva.")
        if not j['equilibrio_possivel']:ponto+=" O equilíbrio não cabe nas condições propostas."
        desc=(f"{c['premissa']} Público de {fmt(c['publico'])} pessoas expostas, capacidade de {fmt(c['capacidade'])} vendas. "
          f"Preço de {br(c['preco'])}, deduções e custo variável de {br(c['custo_unitario'])} por venda e gasto adicional fixo de {br(c['custo_fixo'])}. "
          f"Sem intervenção, a referência é {perc(c['base_pct'])}, ou {fmt(j['sem_acao'])} vendas. {ponto}")
        bloco('retorno',c['acao'],desc,c['refs'],tabela(['Cenário','Taxa','Demanda','Vendas','Bruto','Bruto adicional','Contribuição adicional','ROI'],
            ([r['nome'],perc(r['taxa_pct']),fmt(r['demanda']),fmt(r['vendas']),br(r['bruto']),br(r['incremento_bruto']),br(r['contribuicao_adicional']),perc(r['roi_pct'])] for r in j['leituras'])),'hipotese')
    if projs:
        bloco('retorno','Como ler os cenários','Vendas inteiras limitadas à capacidade. Descontamos a referência sem ação e multiplicamos a diferença pela contribuição unitária. Subtraímos o custo fixo da ação. O ROI divide esse saldo pelo custo fixo adicional quando ele é positivo. São simulações independentes. Não some alternativas ou públicos sobrepostos.',n['referencias'],tipo='metodo')
    if m:
        src=n['fontes_numeros']
        refs(src,f)
        t=m['total']
        for campo,nome,rotulo in [('mensal','Receita por mês','mes'),('produtos','Receita por produto','produto')]:
            bloco('quantitativo',nome,'Pedidos pagos, incluindo os que sofreram devolução posterior. Valores em '+moeda+'.',src,
                tabela(['Período' if campo=='mensal' else 'Produto','Pagos','Bruto','Reembolso','Contestação','Taxas','Líquido'],
                    ([r[rotulo] or 'Sem rótulo',fmt(r['pedidos_pagos'])]+[fmt(r[q],2) for q in ['bruto','reembolso','chargeback','taxas','liquido']] for r in m[campo])))
        cli=m['clientes']
        bloco('quantitativo','Comportamento observado',f"Identificação em {perc(cli['cobertura_identificacao_pct'])} dos pedidos retidos. Entre {fmt(cli['n_identificados'])} compradores identificados, {fmt(cli['n_multiplos_pedidos'])} tiveram mais de um pedido. Renovações podem estar incluídas.",src,
            tabela(['Dias sem compra','Frequência','Pessoas','Pedidos','Após devoluções'],([r['recencia_dias'],str(r['frequencia']),fmt(r['compradores']),fmt(r['pedidos']),br(r['apos_devolucoes'])] for r in cli['segmentos'])))
        if cli['transicoes_produtos']:
            bloco('quantitativo','O que veio na compra seguinte','Pares de dias consecutivos de compra com um produto identificável em cada dia. Excluímos sequências ambíguas. A passagem de um produto a outro não demonstra a causa da compra.',src,
                 tabela(['De','Para','Transições','Compradores'],([r['origem'],r['destino'],fmt(r['transicoes']),fmt(r['compradores'])] for r in cli['transicoes_produtos'])))
        if cli['participacao_top10_pct'] is not None:
            bloco('quantitativo','Concentração de receita',f"Os {fmt(cli['n_top10'])} maiores compradores, que representam o décimo superior arredondado para cima, respondem por {perc(cli['participacao_top10_pct'])} do valor após devoluções e antes das taxas.",src)
        if m['coortes']:
            bloco('quantitativo','Retorno por grupo de entrada','Entrada corresponde à primeira compra observada nesta janela. A coluna de retorno conta pessoas com nova compra no mês indicado. Meses parciais merecem cautela.',src,
                tabela(['Entrada','Observação','Base','Voltaram','Retorno','Meses parciais'],([r['primeiro_mes_observado'],r['mes'],fmt(r['tamanho']),fmt(r['voltaram']),perc(r['retorno_pct']),'Sim' if r['meses_nas_bordas_incompletos'] else 'Não'] for r in m['coortes'])))
        if m.get('midia'):
            bloco('quantitativo','Eficiência da mídia','CAC considera somente novos clientes atribuídos. O retorno da mídia usa receita atribuída pela origem. Não comprova incremento.',src,
              tabela(['Canal','Investimento','Cliques','Leads','CPL','CAC de mídia','ROAS'],([q['canal'],br(q['investimento']),fmt(q['cliques']),fmt(q['leads']),br(q['cpl']),br(q['cac_midia']),fmt(q['roas'],2)] for q in m['midia']['por_canal'])))
        bloco('escopo','Regras da apuração',' '.join(m['criterios'])+' Valores indisponíveis aparecem como n/d.',src,tipo='metodo')
    limites=[(k,v) for k,v in f['itens'].items() if v['estado'] in ['hipotese','indisponivel']]
    if limites or f['divergencias']:
        bloco('escopo','Restrições da leitura',' '.join([v['resumo'] for k,v in limites]+f['divergencias']),n['referencias'],tipo='lacuna')
    bloco('escopo','Rastreabilidade','Os códigos nos capítulos remetem a estas fontes. A leitura respeita a cobertura indicada em cada linha.',list(f['fontes']),
          tabela(['Ref.','Origem','Período','Limite'],([k,v['origem'],v['periodo'],v['limite']] for k,v in f['fontes'].items())),'metodo')
def h(s):
    return esc(str(s)).replace('\n','<br>')
def md(s):
    return esc(str(s)).replace('\\','\\\\').replace('|','\\|').replace('[','\\[').replace(']','\\]').replace('\n',' ')
def render(n,f,m,etapa):
    css=(Path(__file__).resolve().parent.parent/'assets'/'relatorio.css').read_text(encoding='utf8')
    trilha=("SIMULAÇÃO  /  " if f['simulacao'] else '')+('DIAGNÓSTICO PRELIMINAR' if etapa=='preliminar' else 'DEVOLUTIVA')
    janela=' a '.join(datebr(f[x]) for x in ('inicio','fim'))+' · '+(f['moeda'] or 'Moeda a confirmar')+' · '+(f['fuso'] or 'Fuso a confirmar')
    links=[]; sections=[]
    marca=trilha+' · '+f['empresa']
    linhas=['# '+md(marca),'',md(janela),'','## '+md(n['titulo']),'',md(n['direcao'])+' · '+', '.join(n['referencias']),'']
    cards=''
    if m:
        t=m['total']
        for k,v in [('Pedidos pagos',fmt(t['pedidos_pagos'])),('Receita bruta',dinheiro(t['bruto'],f['moeda'])),('Líquido do extrato',dinheiro(t['liquido'],f['moeda'])),('Reembolsos / bruto',perc(t['reembolso_pct']))]:
            cards+=f'<div>{h(k)}<strong>{h(v)}</strong></div>'
            linhas.append(f'- {k} · {v}')
    for i,(k,label) in enumerate(CAP.items()):
        idx=str(i).zfill(2)
        links.append(f'<a href="#{k}"><span>{idx}</span> {label}</a>')
        area=[f'<section id="{k}"><small>Monetização &nbsp; / &nbsp; {idx}</small><h2>{label}</h2>']
        linhas+=['',f'## {idx} · {label}','']
        for b in n['capitulos'][k]:
            titulo=h(b['titulo']); tipo=TIPOS[b['tipo']]
            area.append(f'<article class="{b["tipo"]}"><div class="lead"><div class="tag">{tipo} &nbsp; · &nbsp; {", ".join(b["refs"])}</div><h3>{titulo}</h3></div><p>{h(b["texto"])}</p>')
            linhas+=['### '+md(b['titulo']),'',f'*{tipo} · {", ".join(b["refs"])}*','',md(b['texto']),'']
            if 'tabela' in b:
                header,*rows=b['tabela']
                area.append('<div class="scroll" role="region" tabindex="0" aria-label="'+titulo+'"><table><thead><tr>'+''.join('<th scope="col">'+h(c)+'</th>' for c in header)+'</tr></thead><tbody>')
                linhas+=['| '+' | '.join(map(md,header))+' |','| '+' | '.join(['---']*len(header))+' |']
                for row in rows:
                    area.append('<tr>'+''.join('<td>'+h(c)+'</td>' for c in row)+'</tr>')
                    linhas.append('| '+' | '.join(map(md,row))+' |')
                area.append('</tbody></table></div>');linhas.append('')
            area.append('</article>')
        area.append('<a class="top" href="#sumario">Voltar ao índice ↑</a></section>')
        sections+=area
    pagina=f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><title>{h(marca)}</title><style>{css}</style></head><body><header><div class="shell"><div class="kicker"><strong>AGENTE DE MONETIZAÇÃO</strong><small>{h(trilha)}</small></div><p class="client">{h(f['empresa'])}</p><h1>{h(n['titulo'])}</h1><p class="intro">{h(n['direcao'])} <b>{', '.join(n['referencias'])}</b></p><p class="meta">{h(janela)}</p><div class="cards">{cards}</div></div></header><div class="shell layout"><nav id="sumario" aria-label="Índice"><small>Índice da devolutiva</small>{''.join(links)}</nav><main>{''.join(sections)}<footer>{h(marca)} · Uso reservado</footer></main></div></body></html>"""
    return pagina,'\n'.join(linhas)
def datebr(s):return '/'.join(reversed(s.split('-'))) if s else 'a definir'
def produzir(pasta,nome,final=False):
    f=ler(pasta/'ficha.json')
    status=avaliar(f)
    n=ler(pasta/'analise.json')
    checar(n,f)
    exigir(re.fullmatch('[a-z0-9_-]{1,60}',nome),'Use um nome simples para a saída.')
    m=None
    v=pasta/'vendas.csv'; a=pasta/'midia.csv'
    validar_origens(pasta,f)
    if v.exists():
        exigir(all(f[k] for k in ['inicio','fim','moeda','fuso']),"Defina período, moeda e fuso.")
        m=calcular(v,a if a.exists() else None,f['inicio'],f['fim'],f['moeda'])
        validar_origens(pasta,f,m['qualidade'])
    elif a.exists():raise ValueError("Registre a mídia isolada como fonte da análise, sem usar o nome reservado midia.csv.")
    if final:
        exigir(f["extratos"]==extratos(pasta),"Os arquivos mudaram. Reconcilie e refaça a revisão.")
        blocos=[b for cap in n['capitulos'].values() for b in cap]
        exigir(len({b['texto'].strip().casefold() for b in blocos})==len(blocos),"Elimine blocos de texto duplicados.")
        exigir(any(b['tipo']=='decisao' for b in n['capitulos']['resumo']),"Inclua a decisão principal no resumo.")
        exigir(n['cenarios'] or any(b['tipo']=='lacuna' for b in n['capitulos']['retorno']),"Calcule os cenários ou declare o impedimento no capítulo de retorno.")
        exigir(status['entrega']=='completa',"Ficha incompleta. Resolva os bloqueios ou emita uma prévia.")
        exigir(all(len(n['capitulos'][k])>=2 for k in CAP if k not in ('escopo','glossario')),"Aprofunde cada capítulo analítico com ao menos dois blocos.")
        if m:
            exigir(m["qualidade"]["vendas"].get("linhas_utilizadas",0)>0,"Nenhuma venda válida na janela. Confira as datas e a moeda.")
            if m.get("midia"): exigir(m["qualidade"]["midia"].get("linhas_utilizadas",0)>0,"Arquivo de mídia sem dados válidos no recorte.")
            for q in m['qualidade'].values():
                if q:
                    criticas={'largura_invalida','chave_ausente','data_invalida','chaves_conflitantes_excluidas','moeda_ausente_ou_invalida','perdas_incoerentes_excluidas','sem_bruto_positivo','liquido_divergente','sem_investimento_valido','status_desconhecido'}
                    problemas=[k for k,v in q.items() if v and (k in criticas or k.endswith('_invalido'))]
                    exigir(not problemas, "Revise as linhas antes da versão final. "+', '.join(problemas))
    if n['cenarios']:exigir(f['moeda'] and f['inicio'],"Cenários exigem moeda e intervalo.")
    projs=[projetar(x) for x in n['cenarios']]
    anexar(n,f,m,projs)
    checar(n,f)
    html,markdown=render(n,f,m,'completa' if final else 'preliminar')
    destino=pasta/nome
    destino.mkdir(mode=0o700,exist_ok=False)
    (destino/'dossie.html').write_text(html,encoding='utf8')
    (destino/'dossie.md').write_text(markdown,encoding='utf8')
    gravar(destino/'calculos.json',dict(caso=f['caso'],versao=f['versao'],simulacao=f['simulacao'],metricas=m,cenarios=projs))
    return destino
if __name__=='__main__':
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('pasta',type=Path);p.add_argument('--nome',default='entrega')
    g=p.add_mutually_exclusive_group()
    g.add_argument('--modelo',action='store_true');g.add_argument('--final',action='store_true')
    a=p.parse_args()
    try:
        if a.modelo: print(json.dumps(modelo(ler(a.pasta/'ficha.json')),ensure_ascii=False,indent=2))
        else:print(produzir(a.pasta,a.nome,a.final))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,ArithmeticError) as e:raise SystemExit(f"Revise a entrega. {e}")
