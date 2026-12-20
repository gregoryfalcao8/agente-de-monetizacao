"""Executar com python3 -B tests/test_fluxo.py -v. Só dados fictícios."""
import sys
sys.dont_write_bytecode=True
import unittest
import json
from pathlib import Path
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
SCRIPTS=HERE.parent/'skills/diagnostico-receita/scripts'
sys.path.insert(0,str(SCRIPTS))
import caso,dossie

def escrever(path,d):
    path.write_text(json.dumps(d,ensure_ascii=False),encoding="utf-8")

def item(k,estado='medido'):
    return dict(estado=estado,resumo=f"Verificação sintética da etapa {k}, para empresa inventada de teste.",refs=['F1'])

def patch(f,**kwargs):
    return dict(caso=f["caso"],versao=f["versao"],**kwargs)

def preencher(f):
    return caso.alterar(f,patch(f,
        inicio="2026-01-01",fim="2026-02-28",moeda="BRL",fuso="America/Sao_Paulo",
        modelos=["transacional"],
        fontes={"F1":dict(origem="Extrato sintético autorizado",periodo="jan–fev de 2026",limite="Dados de teste")},
        itens={k:item(k) for k in caso.PERGUNTAS if k not in ("pipeline","retencao","revisao")}))
def revisar(f):
    return caso.alterar(f,patch(f,itens={'revisao':item("revisao","relatado")}))
def cenario():
    return dict(acao='Nova oferta hipotética',premissa='Preço e capacidade apenas para teste',
                publico=100,capacidade=15,preco=100,custo_unitario=20,custo_fixo=300,
                base_pct=5,taxas_pct=[3,10,25],refs=['F1'])
def analise(f):
    n=dossie.modelo(f)
    n.update(titulo="Diagnóstico sintético da operação",direcao="Testar somente em grupo com demanda observável.",referencias=["F1"],fontes_numeros=["F1"],cenarios=[cenario()])
    for k in n['capitulos']:
        n['capitulos'][k]=[dict(titulo=f"Análise de {k}, recorte {i}",tipo="hipotese",
          texto=f"Este bloco sintético de {k} usa a premissa {i}, a ser validada em uma amostra simulada.",refs=['F1']) for i in (1,2)]
    n['capitulos']['resumo'][0]['tipo']='decisao'
    return n
vendas=("pedido_id;data;status;bruto;moeda;cliente_id;produto;taxas;tipo\n"
        "p1;2026-01-01;pago;400;BRL;id-pseudo-1;Curso;40;inicial\n"
        "p2;2026-02-28;pago;100;BRL;id-pseudo-1;Oficina;10;recompra\n"
        "p3;2026-02-28;reembolsado;200;BRL;id-pseudo-2;Curso;0;inicial\n")
midia=("data;canal;investimento;moeda;impressoes;cliques\n"
       "2026-01-01;Meta;50;BRL;10000;100\n")

class Comum(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(tmp.cleanup)
        self.p=Path(tmp.name)
        self.f=revisar(preencher(caso.nova("Empresa fictícia",True)))
        self.n=analise(self.f)
        self.gravar()
        self.f['extratos']=caso.extratos(self.p)
        escrever(self.p/'ficha.json',self.f)
    def gravar(self):
        escrever(self.p/'ficha.json',self.f)
        escrever(self.p/'analise.json',self.n)
        (self.p/'vendas.csv').write_text(vendas)
        (self.p/'midia.csv').write_text(midia)
    def final(self):
        return dossie.produzir(self.p,"teste",True)
    def cli(self,prog,*args,ok=True):
        r=subprocess.run([sys.executable,'-B',str(SCRIPTS/prog),*map(str,args)],text=True,capture_output=True)
        self.assertEqual(r.returncode==0,ok,r.stderr+r.stdout)
        return r.stdout

class Fluxo(Comum):
    def test_cli_completo(self):
        p=self.p/'conversa'
        self.cli('caso.py','iniciar',p,'--empresa','Exemplo','--simulacao')
        f=caso.ler(p/'ficha.json')
        self.assertEqual(caso.avaliar(f)['pendentes'][0],'objetivo')
        preenchida=preencher(f)
        reg={k:v for k,v in preenchida.items() if k not in ('caso','versao','empresa','simulacao','extratos')}
        escrever(self.p/'patch.json',patch(f,**reg))
        self.cli('caso.py','atualizar',p,'--entrada',self.p/'patch.json')
        self.cli('caso.py','atualizar',p,'--entrada',self.p/'patch.json',ok=False)
        etapa=json.loads(self.cli('caso.py','status',p))
        self.assertEqual(etapa['pendentes'],['revisao'])
        (p/'vendas.csv').write_text(vendas)
        (p/'midia.csv').write_text(midia)
        escrever(self.p/'revisao.json',patch(preenchida,itens={'revisao':item('revisao','relatado')}))
        self.cli('caso.py','atualizar',p,'--entrada',self.p/'revisao.json')
        f=caso.ler(p/'ficha.json')
        modelo=json.loads(self.cli('dossie.py',p,'--modelo'))
        self.assertEqual(modelo['caso'],f['caso'])
        escrever(p/'analise.json',analise(f))
        self.cli('dossie.py',p,'--final')
        self.cli('dossie.py',p,'--final',ok=False)
        relatorio=p/'entrega'
        for ext in ['md','html']:
            doc=(relatorio/('dossie.'+ext)).read_text()
            self.assertIn("SIMULAÇÃO",doc)
            if ext == "html":
                self.assertIn("AGENTE DE MONETIZAÇÃO",doc)
            self.assertNotIn('id-pseudo',doc)
            self.assertIn('700,00',doc)
            self.assertIn('450,00',doc)
            for cap in dossie.CAP.values():self.assertIn(cap,doc)
        cal=caso.ler(relatorio/'calculos.json')
        self.assertEqual(cal['caso'],f['caso'])
        self.assertTrue(cal['simulacao'])
        self.assertIsNone(cal['metricas']['midia']['total']['cac_midia'])
        self.assertEqual(cal['metricas']['total']['reembolso'],200)
        self.assertEqual(cal['metricas']['clientes']['transicoes_produtos'][0]['destino'],'Oficina')
    def test_numeros_e_capacidade(self):
        c=cenario()
        q=dossie.projetar(c)
        self.assertEqual(q['sem_acao'],5)
        self.assertEqual(q['adicionais_para_equilibrio'],4)
        self.assertTrue(q['equilibrio_possivel'])
        self.assertEqual([r['vendas'] for r in q['leituras']],[3,10,15])
        self.assertEqual([r['contribuicao_adicional'] for r in q['leituras']],[-460,100,500])
        self.assertAlmostEqual(q['leituras'][1]['roi_pct'],33.33333333)
        c['custo_fixo']=0
        self.assertIsNone(dossie.projetar(c)['leituras'][0]['roi_pct'])
        c['custo_unitario']=120
        self.assertFalse(dossie.projetar(c)['equilibrio_possivel'])
        c['preco']=-1
        with self.assertRaises(ValueError):dossie.projetar(c)
    def test_modelos(self):
        f=preencher(caso.nova('Fictícia'))
        f=caso.alterar(f,patch(f,modelos=['recorrencia','consultivo','transacional']))
        self.assertEqual(caso.avaliar(f)['pendentes'],['retencao','pipeline','revisao'])
    def test_conflito(self):
        novo=caso.alterar(self.f,patch(self.f,divergencias=['Divergência no custo X.']))
        self.assertIn('custo X',caso.avaliar(novo)['proxima'])
        self.assertNotIn('revisao',novo['itens'])
        self.assertEqual(caso.avaliar(novo)['entrega'],'preliminar')
    def test_troca_de_caso(self):
        self.n['caso']=caso.nova('Outra')['caso']
        self.gravar()
        with self.assertRaises(ValueError):self.final()
        with self.assertRaises(ValueError):caso.alterar(self.f,dict(caso=self.n['caso'],versao=self.f['versao']))
    def test_revisao_antiga(self):
        self.n['versao']-=1
        self.gravar()
        with self.assertRaises(ValueError):self.final()
    def test_fonte_inexistente(self):
        self.n['capitulos']['resumo'][0]['refs']=['F2']
        self.gravar()
        with self.assertRaises(ValueError):self.final()
    def registrar(self):
        self.f["extratos"]=caso.extratos(self.p)
        escrever(self.p/'ficha.json',self.f)
    def test_bloqueio_com_pergunta(self):
        for k in ['vendas','base','revisao']:
            f=self.f.copy()
            f['itens']={**self.f['itens'],k:item(k,'hipotese')}
            self.assertTrue(caso.avaliar(f)['proxima'])
            self.assertEqual(caso.avaliar(f)['entrega'],'preliminar')
    def test_bloqueio_apos_troca_csv(self):
        (self.p/'vendas.csv').write_text(vendas.replace('Curso','Outro'))
        with self.assertRaises(ValueError):self.final()
    def test_revisao_isolada(self):
        with self.assertRaises(ValueError):
            caso.alterar(self.f,patch(self.f,itens=dict(vendas=item('novas vendas'),revisao=item('revisao'))))
    def test_fonte_nao_sobrescrevivel(self):
        with self.assertRaises(ValueError):
            caso.alterar(self.f,patch(self.f,fontes={'F1':dict(origem='Outra',periodo='outro',limite='outro')}))
    def test_vazio_e_moeda(self):
        for csv in [vendas.splitlines()[0]+'\n',vendas.replace('BRL','USD'),vendas.replace('2026','2024')]:
            (self.p/'vendas.csv').write_text(csv)
            self.registrar()
            with self.assertRaises(ValueError):self.final()
    def test_validacao_analise(self):
        for nome in ['blocos','cenarios','decisao']:
            n=analise(self.f)
            if nome=='blocos':n['capitulos']['oferta'][1]=n['capitulos']['oferta'][0]
            if nome=='cenarios':n['cenarios']=[]
            if nome=='decisao':n['capitulos']['resumo'][0]['tipo']='hipotese'
            escrever(self.p/'analise.json',n)
            with self.assertRaises(ValueError):self.final()
    def test_duplicata_conflitante(self):
        (self.p/'vendas.csv').write_text(vendas+'p1;2026-01-01;pago;850;BRL;id-pseudo-1;Curso;40;inicial\n')
        self.registrar()
        with self.assertRaises(ValueError):self.final()
    def test_identidade_protegida(self):
        for alteracao in [dict(simulacao=False),dict(empresa="Outra"),dict(fim='2026-12-31'),dict(moeda='USD')]:
            with self.assertRaises(ValueError):caso.alterar(self.f,patch(self.f,**alteracao))
    def test_escapar_marcacao(self):
        self.n['capitulos']['medicao'][0]['texto'] = 'Exemplo de rótulo <strong>sem efeito</strong>.'
        self.gravar()
        saida=self.final()
        html=(saida/'dossie.html').read_text()
        self.assertNotIn('<strong>sem efeito</strong>',html)
        self.assertIn('&lt;strong&gt;sem efeito&lt;/strong&gt;',html)
    def test_retorno_sem_premissas(self):
        self.n['capitulos']['retorno'][0]['tipo']='lacuna'
        self.n['capitulos']['retorno'][0]['texto']='Sem estimativa de capacidade por região, a rentabilidade desta oportunidade permanece indeterminada.'
        self.n['cenarios']=[]
        self.gravar()
        saida=self.final()
        self.assertEqual(caso.ler(saida/'calculos.json')['cenarios'],[])
    def test_indicadores_nao_inventados(self):
        dados=vendas.replace(';40;inicial',';;inicial')
        (self.p/'vendas.csv').write_text(dados)
        self.registrar()
        saida=self.final()
        m=caso.ler(saida/'calculos.json')['metricas']
        self.assertIsNone(m['total']['liquido'])
        self.assertIsNone(m['midia']['total']['roas'])
        self.assertIn('n/d',(saida/'dossie.md').read_text())
    def test_contato_e_segredo(self):
        for s in ['pessoa@example.org','password=exemplo_apenas','Bearer exemplo_apenas']:
            with self.assertRaises(ValueError):caso.alterar(self.f,patch(self.f,itens={'modelo':item(s)}))
    def test_troca_de_anexo(self):
        escrever(self.p/'vendas.csv.fonte.json',dict(inicio=self.f['inicio'],fim=self.f['fim'],moeda='USD',fuso='UTC'))
        with self.assertRaises(ValueError):self.final()
    def test_arquivo_vinculado(self):
        (self.p/'vendas.csv').rename(self.p/'dados_originais.csv')
        (self.p/'vendas.csv').symlink_to(self.p/'dados_originais.csv')
        with self.assertRaises(ValueError):caso.extratos(self.p)
    def identidade_origem(self,fonte):
        d={k:self.f[k] for k in ("inicio","fim","moeda","fuso")}
        n=1 if fonte=="meta" else 3
        d.update(fonte=fonte,via="páginas JSON",paginas=1,recebidos=n,exportados=n,alertas={})
        if fonte=="cakto":d.update(total_servidor=n)
        return d
    def test_origens_validas(self):
        escrever(self.p/'midia.csv.fonte.json',self.identidade_origem("meta"))
        escrever(self.p/'vendas.csv.fonte.json',self.identidade_origem("cakto"))
        self.registrar()
        self.assertTrue((self.final()/'calculos.json').is_file())
    def test_origem_hotmart_valida(self):
        escrever(self.p/'vendas.csv.fonte.json',self.identidade_origem("hotmart"))
        self.registrar()
        self.assertTrue((self.final()/'dossie.md').is_file())
    def test_bloqueia_origem_divergente(self):
        padrao=self.identidade_origem("cakto")
        for k,v in (("inicio","2020-01-01"),("fim","2020-01-02"),("caso","outro"),("fonte","meta"),("total_servidor",4),("fuso","UTC"),("moeda","USD"),("exportados",1)):
            escrever(self.p/'vendas.csv.fonte.json',{**padrao,k:v})
            self.registrar()
            with self.subTest(campo=k):
                with self.assertRaises(ValueError):self.final()
    def test_sem_csv_normalizado(self):
        (self.p/'vendas.csv').unlink()
        (self.p/'midia.csv').unlink()
        self.registrar()
        self.n['fontes_numeros']=['F987']
        escrever(self.p/'analise.json',self.n)
        with self.assertRaises(ValueError):self.final()
        self.n['fontes_numeros']=[]
        escrever(self.p/'analise.json',self.n)
        self.assertIsNone(caso.ler(self.final()/'calculos.json')['metricas'])
    def test_reforco_de_campos(self):
        for k,v in (("versao",True),("fuso","Local/Inexistente"),("fuso",""),("inicio","20260101")):
            with self.assertRaises(ValueError):caso.validar({**self.f,k:v})
        for k,v in (("taxas_pct",[2,2,2]),("taxas_pct",[1,4,2]),("preco",0.001),("custo_unitario",10.001)):
            with self.assertRaises(ValueError):dossie.projetar({**cenario(),k:v})
        for dado in ('{"password":"exemplo_apenas"}','{"api_key": "EXEMPLO"}','{"refresh_token":"FICTICIO"}'):
            with self.assertRaises(ValueError):caso.alterar(self.f,patch(self.f,itens={'meta':item(dado)}))
        ini=caso.nova('Teste')
        ini=caso.alterar(ini,patch(ini,moeda="BRL"))
        with self.assertRaises(ValueError):caso.alterar(ini,patch(ini,moeda="USD"))
        with self.assertRaises(ValueError):caso.alterar(ini,dict(caso=ini['caso'],versao=True))
    def test_ausencia_de_dados(self):
        self.f['itens']['vendas']=item('vendas','indisponivel')
        self.gravar()
        (self.p/'vendas.csv').unlink()
        (self.p/'midia.csv').unlink()
        with self.assertRaises(ValueError):self.final()
        saida=dossie.produzir(self.p,'previa',False)
        self.assertIn('PRELIMINAR',(saida/'dossie.html').read_text())
        self.assertIsNone(caso.ler(saida/'calculos.json')['metricas'])

if __name__=='__main__':unittest.main()
