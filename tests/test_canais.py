import unittest, sys, os, datetime as dt, json, tempfile
from unittest.mock import patch, Mock
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/diagnostico-receita/scripts'))
import canais as c
import metricas


def dia(d="01", valor="12345000"):
    return dict(customer=dict(id="1234567890", currencyCode="BRL", timeZone="America/Sao_Paulo"),
                segments=dict(date="2026-03-"+d),
                metrics=dict(costMicros=valor, impressions="120", clicks="2"))


def negocio(i="1", moeda="BRL", valor="10.00"):
    return dict(id=i, archived=False, properties=dict(pipeline="default", dealstage="won",
        amount=valor, deal_currency_code=moeda, dealname="TEST_NAME", email="TEST_EMAIL"))


@patch.dict(os.environ, {"GOOGLE_ADS_ACCESS_TOKEN":"T", "GOOGLE_ADS_DEVELOPER_TOKEN":"D",
                         "HUBSPOT_ACCESS_TOKEN":"H", "GOOGLE_ADS_LOGIN_CUSTOMER_ID":"987-654-3210"},clear=True)
class Teste(unittest.TestCase):
    def setUp(self):
        self.a = SimpleNamespace(conta="1234567890", inicio=dt.date(2026,3,1),
                                 fim=dt.date(2026,3,3),moeda='BRL')
    def test_anuncios(self):
        ler = Mock(side_effect=[dict(results=[dia('03','0')],nextPageToken='b'),dict(results=[dia()])])
        texto, dados = c.google_ads(self.a,ler)
        self.assertEqual(dados['dias_sem_linha'],1)
        self.assertIn('2026-03-01,Google Ads,12.35,BRL,120,2',texto)
        self.assertEqual(ler.call_args.args[-1]['pageToken'],'b')
        self.assertNotIn('pageSize',ler.call_args.args[-1])
        self.assertEqual(ler.call_args.args[2]['login-customer-id'],'9876543210')
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as p:
            mid,v = Path(p)/'m.csv',Path(p)/'v.csv'
            mid.write_text(texto)
            v.write_text("pedido_id,data,status,bruto,moeda\n")
            res=metricas.calcular(v,mid)['midia']['total']
            self.assertEqual(res['investimento'],12.35)
            self.assertEqual(res['cliques'],4)
            self.assertIsNone(res['cac_midia'])
            self.assertIsNone(res['leads'])
    def test_erros_ads(self):
        for rows in ([dia(),dia()], [dia('05')], [dia(valor='-1')], []):
            with self.assertRaises(c.Erro):c.google_ads(self.a,Mock(return_value=dict(results=rows)))
        self.a.moeda='USD'
        with self.assertRaises(c.Erro): c.google_ads(self.a,Mock(return_value=dict(results=[dia()])))
        with self.assertRaises(c.Erro): c.conta('100/../0123456789')
    def test_crm(self):
        ler = Mock(side_effect=[dict(results=[negocio(),negocio("2",valor=None)],
            paging=dict(next=dict(link="https://invalid.example",after="a&b"))),
            dict(results=[negocio("3","USD"),negocio("4", None)])])
        texto,dados=c.hubspot(ler)
        self.assertNotIn('TEST_',texto)
        self.assertNotIn('invalid.example',ler.call_args.args[1])
        self.assertIn('after=a%26b',ler.call_args.args[1])
        grupos={g['moeda']:g for g in json.loads(texto)['grupos']}
        self.assertIsNone(grupos[None]['soma_valores_informados'])
        self.assertEqual(grupos['BRL']['soma_valores_informados'],'10.00')
        self.assertEqual(grupos['BRL']['sem_valor'],1)
        self.assertEqual(dados['negocios'],4)
    def test_crm_duplicado(self):
        with self.assertRaises(c.Erro): c.hubspot(Mock(return_value=dict(results=[negocio(),negocio()])))
    def test_paginas(self):
        for limite in (1,4):
            with patch.object(c,'PAGINAS',limite), self.assertRaises(c.Erro):
                list(c.paginas(Mock(return_value=dict(results=[{}],nextPageToken='a')),True))
    def test_sem_credenciais(self):
        with patch.dict(os.environ,{},clear=True), self.assertRaises(c.Erro):c.hubspot(Mock())
    def test_redirect(self):
        with patch.object(c.http.client,'HTTPSConnection') as origin:
            client=origin.return_value
            client.getresponse.return_value.__enter__.return_value.status=302
            with self.assertRaises(c.Erro):c.hubspot()
            self.assertEqual(client.request.call_count,1)
            self.assertEqual(client.request.call_args.args[0],"GET")
            with self.assertRaises(c.Erro):c.google_ads(self.a)
            self.assertEqual(client.request.call_args.args[0],"POST")
            self.assertIn("googleAds:search",client.request.call_args.args[1])
            with self.assertRaises(c.Erro):c.requisicao("evil.invalid","/",{})
            self.assertEqual(origin.call_count,2)

if __name__ == "__main__":unittest.main()
