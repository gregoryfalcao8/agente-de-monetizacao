import csv
import datetime as dt
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills/diagnostico-receita/scripts"))
from importar import converter, Erro
from api_leitura import consultar, obter


def pedido(chave, estado='paid'):
    return {'id':chave, 'amount':'10.50', 'currency':'BRL', 'status':estado, 'paidAt':'2025-03-02T01:10:00Z',
            'customer':{'id':34915703, 'email':'naoincluir@ficticio.invalid'},
            'product':{'name':'=proibido'}, 'fees':0, 'utm_source':'meta'}


def metadia(d):
    return {'account_id':'44', 'account_currency':'BRL', 'date_start':d, 'date_stop':d, 'spend':'10.11', 'clicks':'0'}


class Teste(unittest.TestCase):
    def setUp(self):
        td = TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.saida = Path(td.name)/'t.csv'
        self.a = SimpleNamespace(origem='cakto', inicio=dt.date(2025,3,1),fim=dt.date(2025,3,2),
           moeda='BRL',fuso='America/Sao_Paulo',zona=ZoneInfo('America/Sao_Paulo'),saida=self.saida,
           conta="44", versao='v27.0')

    def ler(self):
        with self.saida.open() as f:
            return list(csv.DictReader(f, delimiter=';'))

    def test_cakto(self):
        p=[{'count':4,'next':'https://example.invalid','results':[pedido("pedido-one"),pedido("pedido-two","refunded")]},
           {'count':4,'next':None,'results':[pedido("pedido-three","chargedback"),pedido("pedido-four","refund_requested")]}]
        req=[]
        def get(url, args, token):
            self.assertEqual(url,'https://api.cakto.com.br/public_api/orders/')
            req.append(args)
            return p[args['page']-1]
        with patch.dict(os.environ, CAKTO_ACCESS_TOKEN="fake-verificacao"):
            r=converter(self.a, consultar(self.a,get),True)
        self.assertEqual(req[1]['paidAt__lt'],'2025-03-03T00:00:00-03:00')
        self.assertEqual(r['recebidos'],4)
        self.assertEqual(r['exportados'],3)
        linhas=self.ler()
        self.assertEqual([e['status'] for e in linhas], ['pago','reembolsado','chargeback'])
        self.assertEqual(linhas[0]['data'],'2025-03-01')
        self.assertEqual(linhas[0]['cliente_id'],linhas[1]['cliente_id'])
        self.assertEqual(linhas[0]['taxas'],'0.00')
        self.assertEqual(linhas[0]['produto'],"'=proibido")
        for arq in self.saida.parent.iterdir():
            for chave in ["34915703", "naoincluir", "pedido-one", "fake-verificacao"]:
                self.assertNotIn(chave,arq.read_text())
            self.assertEqual(arq.stat().st_mode&0o777,0o600)
        with self.assertRaises(Erro):
            converter(self.a,p)

    def test_mcp(self):
        p = [{'pagination':{'page':1,'has_more':True,'next_page':2,'total':2},'data':{'results':[pedido('a')]}},
             {'pagination':{'page':2,'has_more':False,'total':2},'results':[pedido('b')]}]
        self.assertEqual(converter(self.a,p)['exportados'],2)

    def test_invalid(self):
        for pages in [
            [{'results':[pedido('ab')], 'count':2}],
            [{'results':[pedido('ab'),pedido('ab')],'count':2}],
            [{'results':[pedido('ab')], 'count':1,'next':'x'}],
            [{'results':[dict(pedido('ab'),currency='USD')], 'count':1}],
            [{'results':[dict(pedido('ab'),paidAt='2025-03-01T00:00:00Z')], 'count':1}],
            [{'results':[dict(pedido('ab'),amount=None)], 'count':1}],
            [{'results':[pedido('ab')], 'count':1}, {'results':[pedido('cd')], 'count':2}]]:
            with self.assertRaises(Erro):
                converter(self.a,pages)
            self.assertFalse(self.saida.exists())

    def test_meta(self):
        self.a.origem='meta'
        p=[{'data':[metadia('2025-03-01')],'paging':{'next':'https://example.invalid/','cursors':{'after':'C1'}}},
           {'data':[metadia('2025-03-02')]}]
        req=[]
        def get(url, args, token):
            self.assertEqual(url, 'https://graph.facebook.com/v27.0/act_44/insights')
            req.append(args)
            return p[len(req)-1]
        with patch.dict(os.environ, META_ADS_ACCESS_TOKEN="fake-verificacao"):
            r=converter(self.a, consultar(self.a,get),True)
        self.assertEqual(req[1]["after"],'C1')
        self.assertEqual(r['exportados'],2)
        self.assertEqual(self.ler()[0]['cliques'],'0')
        self.assertEqual(self.ler()[0]['impressoes'],'')

    def test_meta_invalida(self):
        self.a.origem='meta'
        x = metadia('2025-03-01')
        for dados in [[x,x], [x,dict(metadia('2025-03-02'), account_id='99')], [dict(x,date_stop='2025-03-02')]]:
            with self.assertRaises(Erro):
                converter(self.a,[{'data':dados}])
        with patch.dict(os.environ, clear=True):
            with self.assertRaises(Erro):
                converter(self.a,consultar(self.a),True)
        self.assertFalse(self.saida.exists())

    def hot(self, chave, status):
        data=int(dt.datetime(2025,3,1,23,59,tzinfo=self.a.zona).timestamp()*1000)
        return {"product":{"name":"Curso teste"},"buyer":{"ucode":"teste-oculto"},
                "purchase":{"transaction":chave,"approved_date":data,"order_date":data-86400000,
                            "commission_as":"PRODUCER","status":status,"is_subscription":True,
                            "recurrency_number":2,"price":{"value":99.9,"currency_code":"BRL"},
                            "hotmart_fee":{"total":2.35,"currency_code":"USD"}}}

    def test_hotmart(self):
        self.a.origem="hotmart"
        self.a.papel="PRODUCER"
        req=[]
        def get(url,args,token):
            self.assertEqual(url,"https://developers.hotmart.com/payments/api/v1/sales/history")
            req.append(args)
            estado=args["transaction_status"]
            pag={"total_results":1}
            if estado=="APPROVED":
                pag.update(total_results=2)
                if "page_token" not in args:
                    pag.update(next_page_token="segundo")
            return {"page_info":pag, "items":[self.hot(str(len(req)),estado)]}
        with patch.dict(os.environ, HOTMART_ACCESS_TOKEN="fake-verificacao"):
            r=converter(self.a,consultar(self.a,get),True)
        self.assertEqual(req[1]["page_token"],"segundo")
        self.assertEqual(req[1]["end_date"]-req[1]["start_date"],2*86400000-1)
        self.assertEqual(r["recebidos"],6)
        self.assertEqual(r["exportados"],5)
        self.assertEqual(r["alertas"]["estorno_parcial_exige_conciliacao"],1)
        linhas=self.ler()
        self.assertEqual(linhas[0]["taxas"],"")
        self.assertEqual(linhas[0]["tipo"],"renovacao")
        self.assertEqual(linhas[0]["data"],"2025-03-01")
        self.assertEqual(linhas[0]["bruto"],"99.90")
        self.assertNotIn("teste-oculto", self.saida.read_text())

    def test_hotmart_incompleta(self):
        self.a.origem='hotmart'
        self.a.papel='PRODUCER'
        p=self.hot("x","APPROVED")
        with self.assertRaises(Erro):
            converter(self.a,[dict(items=[p],page_info={"total_results":2})])
        p["purchase"].pop("approved_date")
        r=converter(self.a,[dict(items=[p],page_info={"total_results":1})])
        self.assertEqual(r["exportados"],0)
        self.assertEqual(r["alertas"]["sem_aprovacao_ou_valor"],1)

    def test_http(self):
        from io import BytesIO
        with patch('api_leitura.build_opener') as op:
            op.return_value.open.return_value=BytesIO(b'{"data":[]}')
            self.assertEqual(obter("https://example.invalid",{"page":1},"fake-token"),dict(data=[]))
            req=op.return_value.open.call_args[0][0]
            self.assertEqual(req.get_method(),"GET")
            self.assertNotIn("fake-token",req.full_url)
            self.assertEqual(req.get_header('Authorization'),'Bearer fake-token')


if __name__=='__main__':unittest.main()
