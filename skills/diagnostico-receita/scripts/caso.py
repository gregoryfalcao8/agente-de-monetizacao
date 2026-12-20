"""Ficha e roteamento de um diagnóstico. Python 3.10+, sem banco de dados global."""
from pathlib import Path
import hashlib, argparse, json, os, re, tempfile, secrets
from datetime import date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# O roteiro é flexível. Um dado pode preencher vários itens de uma só vez.
PERGUNTAS = {
    "objetivo": "Que decisão você precisa tomar e em que prazo?",
    "modelo": "O que o cliente compra, quanto paga e como recebe a entrega?",
    "janela": "Qual intervalo representa a operação? Houve alguma promoção ou mudança fora do normal?",
    "fontes": "Onde ficam os pedidos pagos, a mídia, o atendimento e a carteira? Podemos consultar ou importar um extrato?",
    "vendas": "Conseguimos os pedidos por produto e data de pagamento, com taxas, status e devoluções?",
    "base": "Como distinguir quem nunca comprou, quem continua ativo e quem já saiu? Qual o ciclo normal de uso?",
    "economia": "O que sai do valor pago até sobrar contribuição por entrega, incluindo impostos e comissões?",
    "aquisicao": "Que canal trouxe os compradores e quanto custou? Conseguimos separar clientes novos dos antigos?",
    "escuta": "Quais objeções, resultados ou próximos problemas aparecem em pesquisas e conversas? Há amostra anonimizada?",
    "capacidade": "Quantos clientes a equipe consegue absorver no prazo e quem cuida das etapas críticas?",
    "limites": "Que públicos, promessas e canais devem ficar de fora? Quais limites de verba e atendimento precisamos respeitar?",
    "meta": "Que resultado você busca, em qual métrica e janela? Pode ser uma decisão sem meta financeira.",
    "retencao": "Entre os clientes aptos a renovar, quantos renovaram, saíram ou tiveram uma falha de pagamento?",
    "recompra": "Com tempo suficiente para uma nova compra, quantos voltam? O que levam depois e em quanto tempo?",
    "pipeline": "Em que etapa a negociação trava? Há volume, datas de passagem e motivo de perda por etapa?",
    "revisao": "Qual informação mudaria essa leitura? Vou te mostrar o que os dados sustentam e o que ainda está em aberto."
}
COND = {"recorrencia":"retencao","transacional":"recompra","consultivo":"pipeline"}
ESTADOS = {"medido","relatado","hipotese","indisponivel","inaplicavel"}
RISCO = re.compile(r"""(?i)(?:[\w.+-]+@[\w.-]+\.[a-z]{2,}|bearer\s+\S+|(?:access[_-]?token|refresh[_-]?token|client[_-]?secret|api[_-]?key|password|senha)["']?\s*[:=]\s*\S+|\b\d{3}\.\d{3}\.\d{3}-\d{2}\b)""")
def exigir(ok,msg):
    if not ok: raise ValueError(msg)
def texto(x):
    return isinstance(x,str) and bool(x.strip()) and not RISCO.search(x)
def ler(path):
    return json.loads(Path(path).read_text(encoding="utf8"),parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
def gravar(path,obj):
    path=Path(path)
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf8') as f: json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False)
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)
def nova(empresa,simulacao=False):
    exigir(texto(empresa),"Informe uma empresa ou um apelido sem identificadores pessoais.")
    return dict(caso=secrets.token_hex(8),empresa=empresa,simulacao=simulacao,versao=0,
                inicio=None,fim=None,moeda=None,fuso=None,modelos=[],extratos={},fontes={},itens={},divergencias=[])
def extratos(pasta):
    marcas={}
    for nome in ("vendas.csv","midia.csv","vendas.csv.fonte.json","midia.csv.fonte.json"):
        arq=Path(pasta)/nome
        exigir(not arq.is_symlink(),"Arquivos vinculados não são aceitos.")
        if arq.exists():
            soma=hashlib.sha256()
            with arq.open("rb") as fd:
                for parte in iter(lambda:fd.read(1024*1024), b""):soma.update(parte)
            marcas[nome]=soma.hexdigest()
    return marcas
def validar_origens(pasta,f,qualidade=None):
    """Confere o registro dos adaptadores quando existe. CSV manual segue permitido."""
    for rotulo,origens in (("vendas",{"cakto","hotmart"}),("midia",{"meta"})):
        csv=Path(pasta)/(rotulo+".csv")
        arq=Path(str(csv)+".fonte.json")
        exigir(not csv.is_symlink() and not arq.is_symlink(),"Arquivos vinculados não são aceitos.")
        if not arq.exists():continue
        exigir(csv.is_file(),"Metadados sem extrato correspondente. Confira "+rotulo+".")
        dados=ler(arq)
        exigir(isinstance(dados,dict) and dados.get("fonte") in origens,"Origem não reconhecida para "+rotulo+".")
        exigir("caso" not in dados or dados["caso"]==f["caso"],"Origem vinculada a outro caso.")
        for campo in ("inicio","fim","moeda","fuso"):
            exigir(f[campo] and dados.get(campo)==f[campo],"Divergência de "+campo+" na origem de "+rotulo+".")
        exigir(all(type(dados.get(k)) is int and dados[k]>=0 for k in ("recebidos","exportados","paginas"))
               and 0<dados["paginas"] and dados["exportados"]<=dados["recebidos"],"Contagens de origem inválidas.")
        if dados["fonte"]=="cakto":
            exigir(type(dados.get("total_servidor")) is int and dados["total_servidor"]==dados["recebidos"],"Total da Cakto divergente.")
        if qualidade is not None:
            exigir(dados["exportados"]==(qualidade.get(rotulo) or {}).get("linhas_lidas",0),"O total do CSV diverge da fonte de "+rotulo+".")
def validar(f):
    exigir(isinstance(f,dict) and set(f)==set(nova("x")),"Estrutura inesperada na ficha.")
    exigir(texto(f["empresa"]) and re.fullmatch("[0-9a-f]{16}",f["caso"]) and type(f["simulacao"]) is bool,"Identidade inválida.")
    exigir(type(f["versao"]) is int and f["versao"]>=0,"Versão inválida.")
    exigir(not RISCO.search(json.dumps(f,ensure_ascii=False)),"Retire credenciais e identificadores pessoais antes de salvar.")
    if f["inicio"] is not None or f["fim"] is not None:
        exigir(all(isinstance(f[k],str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",f[k]) for k in ("inicio","fim"))
               and date.fromisoformat(f["inicio"])<=date.fromisoformat(f["fim"]),"Use datas válidas AAAA-MM-DD em ordem cronológica.")
    if f["fuso"] is not None:
        exigir(texto(f["fuso"]),"Informe o fuso horário IANA.")
        try:ZoneInfo(f["fuso"])
        except (ValueError,ZoneInfoNotFoundError):raise ValueError("Use fuso IANA válido, como America/Sao_Paulo.") from None
    if f["moeda"] is not None: exigir(re.fullmatch("[A-Z]{3}",f["moeda"]),"Use um código de moeda de três letras.")
    exigir(isinstance(f["modelos"],list) and set(f["modelos"])<=set(COND),"Modelos inválidos.")
    exigir(isinstance(f["divergencias"],list) and all(texto(v) for v in f["divergencias"]),"Registre cada conflito em texto.")
    for k,src in f["fontes"].items():
        exigir(re.fullmatch("F[1-9][0-9]*",k) and set(src)=={"origem","periodo","limite"} and all(texto(v) for v in src.values()),"Fonte inválida. Use F1, F2 etc. com origem, periodo e limite.")
    for k,v in f["itens"].items():
        exigir(k in PERGUNTAS and set(v)=={"estado","resumo","refs"} and v["estado"] in ESTADOS and texto(v["resumo"]),f"Item inválido em {k}.")
        exigir(isinstance(v["refs"],list) and set(v["refs"])<=set(f["fontes"]),f"Fonte desconhecida em {k}.")
        if v["estado"] in ("medido","relatado","hipotese"): exigir(v["refs"],f"Identifique a origem de {k}.")
    return f
def alterar(f,p):
    validar(f)
    exigir(p.get("caso")==f["caso"] and type(p.get("versao")) is int and p["versao"]==f["versao"],"Outro caso ou revisão antiga. Releia a ficha.")
    exigir(set(p)<=set(f)-{"empresa","simulacao","extratos"},"Campo inesperado ou protegido.")
    if any(k in p and f[k] and p[k]!=f[k] for k in ("inicio","fim","moeda","fuso")):
        raise ValueError("A janela ou a moeda mudou. Abra uma ficha separada para não misturar períodos.")
    if "revisao" in p.get("itens",{}):
        exigir(set(p)=={"caso","versao","itens"} and set(p["itens"])=={"revisao"} and f["itens"] and not f["divergencias"],"Registre a revisão em uma rodada própria após resolver divergências.")
    for idfonte,v in p.get("fontes",{}).items():
        exigir(idfonte not in f["fontes"] or v==f["fontes"][idfonte],"Identidade de fonte já usada. Registre a atualização com um novo código.")
    out={**f,**p,"versao":f["versao"]+1}
    for k in ["fontes","itens"]:out[k]={**f[k],**p.get(k,{})}
    if "revisao" not in p.get("itens",{}): out["itens"].pop("revisao",None)
    return validar(out)
def avaliar(f):
    validar(f)
    itens=f["itens"]
    campos=[k for k in PERGUNTAS if k not in COND.values() and k!="revisao"]
    campos.extend(COND[x] for x in dict.fromkeys(f["modelos"]))
    campos.append("revisao")
    pendentes=[k for k in campos if k not in itens]
    for k,key in [("modelo","modelos"),("janela","inicio"),("janela","fuso"),("janela","moeda")]:
        if not f[key] and k not in pendentes: pendentes.append(k)
    pendentes.sort(key=campos.index)
    proximas=[PERGUNTAS[x] for x in pendentes]
    if f["divergencias"]:proximas.insert(0,"Antes de seguir, vamos resolver esta diferença. "+f["divergencias"][0])
    limites=[k for k in campos if itens.get(k,{}).get("estado") in ("hipotese","indisponivel")]
    bloqueios=[]
    for k in ["objetivo","modelo","janela","fontes","capacidade","limites","revisao"]:
        if itens.get(k,{}).get("estado") not in ("medido","relatado"): bloqueios.append(k)
    for k in ["vendas","base"]:
        if itens.get(k,{}).get("estado")!="medido":bloqueios.append(k)
    if f["divergencias"]:bloqueios.append("divergencias")
    if bloqueios and not proximas:
        proximas.append("Posso entregar a versão preliminar com as lacunas marcadas. Para concluir, falta uma evidência sobre "+bloqueios[0]+".")
    return dict(caso=f["caso"],versao=f["versao"],pendentes=pendentes,limitacoes=limites,
                bloqueios=bloqueios,proxima=proximas[0] if proximas else None,
                entrega="preliminar" if pendentes or bloqueios else "completa")
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('acao',choices=['iniciar','atualizar','status'])
    p.add_argument('pasta',type=Path)
    p.add_argument('--empresa');p.add_argument('--simulacao',action='store_true');p.add_argument('--entrada',type=Path)
    a=p.parse_args()
    os.umask(0o077)
    path=a.pasta/'ficha.json'
    if a.acao=='iniciar':
        f=nova(a.empresa,a.simulacao)
        a.pasta.mkdir(mode=0o700,parents=True,exist_ok=False)
        gravar(path,f)
    else:
        f=ler(path)
        if a.acao=='atualizar':
            exigir(a.entrada is not None,"Falta --entrada.")
            lock=path.with_suffix('.lock')
            with lock.open('x'):
                try:
                    f=alterar(ler(path),ler(a.entrada))
                    if "revisao" in f["itens"]:
                        validar_origens(a.pasta,f)
                        f["extratos"]=extratos(a.pasta)
                    gravar(path,f)
                finally:lock.unlink()
    print(json.dumps(avaliar(f),ensure_ascii=False,indent=2))
if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as e:raise SystemExit(f"Não foi possível processar a ficha. {e}")
