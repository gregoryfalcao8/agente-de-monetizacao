import json
from pathlib import Path
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parent/'skills/diagnostico-receita/scripts'))
from metricas import calcular


class TestesMetricas(unittest.TestCase):
    def calc(self, vendas="", midia=None, **kw):
        with tempfile.TemporaryDirectory(dir=BASE) as temp:
            f=Path(temp)/"v.csv"
            f.write_text("pedido_id;data;status;bruto;moeda;cliente_id;produto;taxas;reembolso;chargeback;liquido;tipo\n" + vendas,encoding="utf-8-sig")
            m=None
            if midia:
                m=Path(temp)/"m.csv"
                m.write_text("data,canal,investimento,moeda,impressoes,cliques,leads,novos_clientes,receita_atribuida\n"+midia)
            return calcular(f,m,**kw)

    def test_exemplo(self):
        d=calcular(BASE.parent/'exemplos/vendas.csv',BASE.parent/'exemplos/midia.csv','2026-01-01','2026-02-28')
        t=d['total']
        self.assertEqual((t['pedidos_pagos'],t['pedidos_retidos'],t['compradores_identificados']),(6,4,2))
        self.assertEqual((t['bruto'],t['reembolso'],t['chargeback'],t['taxas'],t['liquido']),(2100,250,200,170,1480))
        self.assertEqual(d["coortes"][0]["retorno_pct"],100)
        self.assertEqual(d["clientes"]["mediana_dias_ate_segundo_pedido"],30)
        self.assertEqual(d["clientes"]["transicoes_produtos"],[dict(origem='Formação',destino='Mentoria',transicoes=1,compradores=1)])
        self.assertEqual(d["clientes"]["n_com_renovacao_declarada"],1)
        self.assertEqual(d["clientes"]["n_com_recompra_declarada"],1)
        self.assertIsNone(d["midia"]["total"]["roas"])
        self.assertIsNone(d["midia"]["total"]["cac_midia"])
        self.assertEqual(d["midia"]["total"]["cpl"],2.21)

    def test_duplicatas(self):
        a="123;2026-02-13;pago;10;BRL;x;curso;0;;;;\n"
        b="124;2026-02-13;pago;20;BRL;y;curso;0;;;;\n"
        d=self.calc(a+a+b+b.replace('pago','reembolsado'))
        self.assertEqual(d['total']['bruto'],10)
        self.assertEqual(d['qualidade']['vendas']['duplicatas_exatas'],1)
        self.assertEqual(d['qualidade']['vendas']['chaves_conflitantes_excluidas'],1)

    def test_intervalo_moeda(self):
        s="1;2026-02-13;pago;90;BRL;A;curso;0;;;;\n2;2026-02-13;pago;8;USD;B;backup;0;;;;\n3;2026-02-14;pago;80;BRL;C;livro;0;;;;\n"
        self.assertEqual(self.calc(s, inicio='2026-02-13',fim='2026-02-13')['total']['liquido'],90)
        self.assertEqual(self.calc(s, moeda='usd')['total']['liquido'],8)
        self.assertIsNone(self.calc(s,inicio="2026-02-15")['total']['bruto'])
        with self.assertRaises(ValueError): self.calc(s, inicio='2026-02-13',fim='2026-02-12')

    def test_reembolsos(self):
        d=self.calc("1;2026-01-02;reembolsado;10;BRL;x;p;2;;;;\n2;2026-01-02;chargeback;100;BRL;y;p;1;;100;-1;\n3;2026-01-02;parcial;100;BRL;z;p;3;30;;67;\n")
        self.assertEqual(d['total']['liquido'],64)
        self.assertEqual(d['total']['apos_devolucoes'],70)
        self.assertEqual(d['clientes']['n_identificados'],1)
        self.assertEqual(d['qualidade']['vendas']['reembolsos_por_status'],1)
        self.assertEqual(d['produtos'][0]['mix_apos_devolucoes_pct'],100)

    def test_incoerencia(self):
        d=self.calc("1;2026-01-02;parcial;10;BRL;x;p;2;10;10;;\n2;2026-01-02;pago;100;BRL;y;p;1;;;95;\n3;2026-01-02;pago;100;BRL;z;p;3;;;;\n")
        self.assertEqual(d["total"]["bruto"],200)
        self.assertIsNone(d["total"]["liquido"])
        self.assertEqual(d["total"]["cobertura_liquido_pct"],50)
        self.assertEqual(d["qualidade"]["vendas"]["liquido_divergente"],1)
        self.assertEqual(d["qualidade"]["vendas"]["perdas_incoerentes_excluidas"],1)

    def test_ausentes_e_privacidade(self):
        d=self.calc("p-secreto;2026-02-13;pago;90;BRL;cliente-secreto;dado@example.org;;;;;\np-outro;2026-02-13;pago;8;BRL;;(11) 91999-9999;;;;;\n")
        self.assertIsNone(d['total']['liquido'])
        self.assertEqual(d['clientes']['cobertura_identificacao_pct'],50)
        for t in ['secreto','example.org','91999','pedido_id','cliente-secreto']:
            self.assertNotIn(t,json.dumps(d))

    def test_dias_e_produtos(self):
        seq=[("01","A"),("01","B"),("02","C"),("03","D"),("04","C"),("05","D")]
        s=''.join(f"{i};2026-01-{dia};pago;10;BRL;x;{p};0;;;;\n" for i,(dia,p) in enumerate(seq))
        c=self.calc(s)['clientes']
        self.assertEqual(c["mediana_dias_ate_segundo_pedido"],0)
        self.assertEqual(c["mediana_dias_ate_segundo_dia_de_compra"],1)
        self.assertEqual(c["pares_de_dias_ambiguos"],1)
        self.assertEqual(c["transicoes_produtos"][0],dict(origem="C",destino="D",transicoes=2,compradores=1))
        self.assertIsNone(c['participacao_top10_pct'])

    def test_concentracao(self):
        s=''.join(f"{i};2026-01-02;pago;{90 if i==0 else 10};BRL;anon{i};p;0;;;;\n" for i in range(10))
        self.assertEqual(self.calc(s)['clientes']['participacao_top10_pct'],50)
        self.assertIsNone(self.calc(s.replace("anon3",""))['clientes']['participacao_top10_pct'])

    def test_midia(self):
        a="2026-01-01,Meta,100,BRL,2000,100,10,2,800\n"
        m=self.calc(midia=a+a)['midia']['total']
        self.assertEqual((m['cac_midia'],m["roas"],m["cpc"],m["cpl"],m["cpm"],m["ctr_pct"]),(50,8,1,10,50,5))
        m=self.calc(midia=a+a.replace(",800",",810"))['midia']['total']
        self.assertIsNone(m['investimento'])
        m=self.calc(midia="2026-01-02,Meta,0,BRL,0,0,0,0,0")['midia']['total']
        self.assertIsNone(m['ctr_pct'])
        self.assertIsNone(m['roas'])

    def test_vazio(self):
        d=self.calc()
        self.assertIsNone(d["total"]["bruto"])
        self.assertEqual(d["total"]["pedidos_pagos"],0)
        self.assertIsNone(d["total"]["reembolso_pct"])
        self.assertEqual(d["coortes"],[])
        self.assertEqual(d["produtos"],[])

if __name__=='__main__':
    unittest.main()
