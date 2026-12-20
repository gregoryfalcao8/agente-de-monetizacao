"""Fluxo ponta a ponta sem acesso a fontes de produção."""
import tempfile,subprocess,json,csv,sys
from pathlib import Path
from test_importar import pedido,metadia
scripts = Path(__file__).resolve().parents[1]/'skills/diagnostico-receita/scripts'
with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as tmp:
    pasta=Path(tmp)
    def run(script,*args):
        result=subprocess.run([sys.executable,'-B',str(scripts/script),*args,'--inicio','2025-03-01','--fim','2025-03-02','--moeda','BRL'],cwd=pasta,capture_output=True,text=True)
        assert not result.returncode, result.stderr
    dados={'cakto': {'pagination':{'total':3,'has_more':False,'page':1},
                     'results':[pedido('op1'),pedido('op2','refunded'),pedido('op3')]},
           'meta':{'data':[metadia('2025-03-01'),metadia('2025-03-02')]},
           'hotmart':{'items':[{'purchase':{'status':'APPROVED','commission_as':'PRODUCER',
                                       'price':{'currency_code':'BRL','value':53.4},
                                       'transaction':'fake','approved_date':1740834000000}}],
                       'page_info':{'total_results':1}}}
    for origem,bruto in dados.items():
        arquivo=pasta/f'{origem}.json'
        arquivo.write_text(json.dumps(bruto))
        run('importar.py',origem,'--entrada',str(arquivo),'--saida',origem+'.csv')
    for origem in ['cakto','hotmart']:
        run('metricas.py','--vendas',origem+'.csv','--midia','meta.csv','--saida','analise.json')
        resultado=json.loads((pasta/'analise.json').read_text())
        print(origem,resultado['total'],resultado['midia']['total'])
        assert resultado['qualidade']['vendas']['linhas_utilizadas']==(3 if origem=='cakto' else 1)
        assert resultado['qualidade']['midia']['linhas_utilizadas']==2
