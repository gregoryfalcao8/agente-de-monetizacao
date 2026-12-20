#!/usr/bin/env python3
"""Indicadores agregados de uma empresa, uma moeda e uma janela por execução."""
from __future__ import annotations

import argparse
import calendar
import csv
import datetime as dt
import json
import os
from statistics import median
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import re
import tempfile
import unicodedata

PAGOS = {"pago", "parcial", "chargeback", "reembolsado"}
ABERTOS = {"pendente", "cancelado", "recusado"}
TIPOS = {"inicial", "recompra", "renovacao", "desconhecido"}
VENDAS = {"pedido_id", "data", "status", "bruto", "moeda"}
MIDIA = {"data", "canal", "investimento", "moeda"}
EXTRAS = {"cliente_id", "produto", "taxas", "reembolso", "chargeback", "liquido", "tipo", "canal"}
MEDIDAS = ("impressoes", "cliques", "leads", "novos_clientes", "receita_atribuida")
ISO = dt.date.fromisoformat


def chave(s):
    return unicodedata.normalize("NFKD", s.strip().lower()).encode("ascii", "ignore").decode()


def dia(s):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", s):
        raise ValueError("Data deve ser AAAA-MM-DD")
    return ISO(s)


def numero(s, *, inteiro=False, negativo=False):
    """Dinheiro em centavos inteiros. Aceita 1234.56, 1234,56 e 1.234,56."""
    if not s:
        return None
    if re.fullmatch(r"-?[0-9]{1,3}(?:\.[0-9]{3})+,[0-9]{1,2}", s):
        s = s.replace(".", "")
    s = s.replace(",", ".")
    if not re.fullmatch(r"-?[0-9]{1,14}" + ("" if inteiro else r"(?:\.[0-9]{1,2})?"), s):
        raise ValueError("Número inválido")
    valor = int(Decimal(s) * (1 if inteiro else 100))
    if valor < 0 and not negativo:
        raise ValueError("Valor negativo")
    return valor


def rotulo(s, avisos):
    # Produtos e canais são as únicas dimensões textuais livres exportadas.
    if len(s) > 120 or re.search(r"@|https?://|[\n\r\t]|^[=+\-]|(?:\d[ .()+/-]*){8}", s, re.I):
        avisos["rotulos_ocultos"] += 1
        return "(oculto)"
    return s or "(não informado)"


def ler(arquivo, moeda, natureza, avisos):
    venda = natureza == "vendas"
    obrig = VENDAS if venda else MIDIA
    aceitas = obrig | (EXTRAS if venda else set(MEDIDAS))
    unicos = {}
    conflitantes = set()
    with Path(arquivo).open(encoding="utf-8-sig", newline="") as f:
        topo = f.readline()
        f.seek(0)
        sep = max(";,\t", key=topo.count)
        linhas = csv.reader(f, delimiter=sep, strict=True)
        colunas = [chave(x) for x in next(linhas, [])]
        falta = obrig.difference(colunas)
        if falta or len(colunas) != len(set(colunas)):
            raise ValueError(f"{natureza} — confira colunas duplicadas e obrigatórias: {', '.join(sorted(falta or obrig))}")
        if set(colunas) - aceitas:
            avisos["colunas_ignoradas"] = len(set(colunas) - aceitas)
        for linha in linhas:
            if not any(x.strip() for x in linha):
                continue
            avisos["linhas_lidas"] += 1
            if len(linha) != len(colunas):
                avisos["largura_invalida"] += 1
                continue
            r = {k: v.strip() for k, v in zip(colunas, linha) if k in aceitas}
            r["moeda"] = r["moeda"].upper()
            if not re.fullmatch(r"[A-Z]{3}", r["moeda"]):
                avisos["moeda_ausente_ou_invalida"] += 1
                continue
            if r["moeda"] != moeda:
                avisos["outra_moeda"] += 1
                continue
            if venda:
                r["status"] = chave(r["status"])
                r["tipo"] = chave(r.get("tipo", "")) or "desconhecido"
                key = r["pedido_id"]
            else:
                key = (r["data"], r["canal"].casefold()) if r["canal"] else ""
            if not key:
                avisos["chave_ausente"] += 1
            elif key not in unicos:
                unicos[key] = r
            elif unicos[key] != r:
                conflitantes.add(key)
            else:
                avisos["duplicatas_exatas"] += 1
    avisos["chaves_conflitantes_excluidas"] = len(conflitantes)
    for key, r in unicos.items():
        if key in conflitantes:
            continue
        if venda and r["status"] not in PAGOS:
            avisos["status_" + r["status"] if r["status"] in ABERTOS else "status_desconhecido"] += 1
            continue
        try:
            r["data"] = dia(r["data"])
        except ValueError:
            avisos["data_invalida"] += 1
            continue
        yield r


def valor(r, campo, avisos, **opts):
    try:
        return numero(r.get(campo), **opts)
    except ValueError:
        avisos[campo + "_invalido"] += 1
        return None


def preparar(r, vendas, q):
    if not vendas:
        r["investimento"] = valor(r, "investimento", q)
        if r["investimento"] is None:
            q["sem_investimento_valido"] += 1
            return None
        for k in MEDIDAS:
            r[k] = valor(r, k, q, inteiro=k != "receita_atribuida")
        r["canal"] = rotulo(r["canal"], q)
        return r
    b = valor(r, "bruto", q)
    if b is None or b == 0:
        q["sem_bruto_positivo"] += 1
        return None
    est = r["status"]
    try:
        reemb = numero(r.get("reembolso"))
        cb = numero(r.get("chargeback"))
        if est == "reembolsado" and reemb is None:
            reemb = b
            q["reembolsos_por_status"] += 1
        if est == "chargeback" and cb is None:
            cb = b
            q["chargebacks_por_status"] += 1
        reemb, cb = reemb or 0, cb or 0
        perda = reemb + cb
        if not {"pago": perda == 0, "parcial": 0 < perda < b,
                "reembolsado": reemb == b and not cb, "chargeback": cb == b and not reemb}[est]:
            raise ValueError()
    except ValueError:
        q["perdas_incoerentes_excluidas"] += 1
        return None
    taxas = valor(r, "taxas", q)
    liq = valor(r, "liquido", q, negativo=True)
    saldo = b - perda
    if liq is not None and (liq > saldo or (taxas is not None and saldo - taxas != liq)):
        q["liquido_divergente"] += 1
        liq = taxas = None
    elif liq is None and not r.get("liquido") and taxas is not None:
        liq = saldo - taxas
        q["liquidos_calculados"] += 1
    if liq is None:
        q["sem_liquido"] += 1
    if r["tipo"] not in TIPOS:
        r["tipo"] = "desconhecido"
        q["tipo_invalido"] += 1
    if saldo and not r.get("cliente_id"):
        q["retidos_sem_cliente_id"] += 1
    if not r.get("produto"):
        q["sem_produto"] += 1
    r.update(bruto=b, reembolso=reemb, chargeback=cb, taxas=taxas, liquido=liq,
             apos_devolucoes=saldo, produto=rotulo(r.get("produto", ""), q))
    return r


def grupos(itens, criterio):
    g = defaultdict(list)
    for r in itens:
        g[criterio(r)].append(r)
    return dict(sorted(g.items()))


def razao(num, den, fator=1):
    if num is None or not den:
        return None
    return float((Decimal(num) * fator / den).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def soma(itens, campo):
    if not itens or any(r[campo] is None for r in itens):
        return None
    return sum(r[campo] for r in itens)


def dinheiro(itens, campo):
    return razao(soma(itens, campo), 100)


def resumo(rs):
    n = len(rs)
    ret = [r for r in rs if r["apos_devolucoes"] > 0]
    ids = {r["cliente_id"] for r in ret if r.get("cliente_id")}
    bruto = soma(rs, "bruto")
    return dict(pedidos_pagos=n, pedidos_retidos=len(ret), compradores_identificados=len(ids),
                pagantes_identificados_antes_das_perdas=len({r["cliente_id"] for r in rs if r.get("cliente_id")}),
                pedidos_com_reembolso=sum(r["reembolso"] > 0 for r in rs),
                pedidos_com_chargeback=sum(r["chargeback"] > 0 for r in rs),
                **{k: dinheiro(rs, k) for k in ("bruto", "reembolso", "chargeback", "apos_devolucoes", "taxas", "liquido")},
                ticket_bruto=razao(bruto, 100*n), ticket_liquido=razao(soma(rs, "liquido"), 100*n),
                reembolso_pct=razao(soma(rs, "reembolso"), bruto, 100),
                chargeback_pct=razao(soma(rs, "chargeback"), bruto, 100),
                cobertura_liquido_pct=razao(sum(r["liquido"] is not None for r in rs), n, 100))


def resumo_midia(rs):
    m = {k: soma(rs, k) for k in MEDIDAS[:-1]}
    inv = soma(rs, "investimento")
    atr = soma(rs, "receita_atribuida")
    return dict(**m, investimento=razao(inv, 100), receita_atribuida=razao(atr, 100),
                ctr_pct=razao(m["cliques"], m["impressoes"], 100),
                cpc=razao(inv, 100*(m["cliques"] or 0)), cpl=razao(inv, 100*(m["leads"] or 0)),
                cpm=razao(inv, m["impressoes"], 10), cac_midia=razao(inv, 100*(m["novos_clientes"] or 0)),
                roas=razao(atr, inv))


def mes(r):
    return r["data"].isoformat()[:7]


def quebra(rs, fn, dim, resumir):
    return [{dim: valor, **resumir(grp)} for valor, grp in grupos(rs, fn).items()]


def base(rs, inicio, fim):
    ret = [r for r in rs if r["apos_devolucoes"]]
    por_cliente = grupos([r for r in ret if r.get("cliente_id")], lambda r: r["cliente_id"])
    segmentos, coortes = defaultdict(list), defaultdict(Counter)
    multiplos = recompras = renovacoes = cruzados = sem_tipo = varios_dias = 0
    intervalo, intervalo_pedido, montantes = [], [], []
    transicoes = Counter()
    pessoas_por_par = Counter()
    incertos = 0
    for compras in por_cliente.values():
        compras.sort(key=lambda r: r["data"])
        montantes.append(soma(compras, "apos_devolucoes"))
        if len(compras) > 1:
            intervalo_pedido.append((compras[1]["data"] - compras[0]["data"]).days)
        meses = {mes(r) for r in compras}
        primeira = mes(compras[0])
        for periodo in meses:
            coortes[primeira][periodo] += 1
        dias = (fim - compras[-1]["data"]).days
        rec = "0–30" if dias <= 30 else "31–90" if dias <= 90 else "91+"
        faixa = "1" if len(compras) == 1 else "2" if len(compras) == 2 else "3+"
        segmentos[rec, faixa].append(compras)
        multiplos += len(compras) >= 2
        por_dia = grupos(compras, lambda r:r["data"])
        datas = list(por_dia)
        if len(datas) >= 2:
            varios_dias += 1
            intervalo.append((datas[1] - datas[0]).days)
            anteriores = [{r["produto"] for r in linhas} for linhas in por_dia.values()]
            pares_vistos = set()
            for de, para in zip(anteriores, anteriores[1:]):
                if len(de) != 1 or len(para) != 1 or (de | para) & {"(não informado)", "(oculto)"}:
                    incertos += 1
                elif de != para:
                    par = next(iter(de)), next(iter(para))
                    transicoes[par] += 1
                    pares_vistos.add(par)
            pessoas_por_par.update(pares_vistos)
        tipos = {r["tipo"] for r in compras}
        recompras += "recompra" in tipos
        renovacoes += "renovacao" in tipos
        sem_tipo += "desconhecido" in tipos
        cruzados += len({r["produto"] for r in compras if r["produto"] not in {"(não informado)", "(oculto)"}}) > 1
    n = len(por_cliente)
    top = (n + 9) // 10 if n >= 10 and all(r.get("cliente_id") for r in ret) else None
    participacao = razao(sum(sorted(montantes, reverse=True)[:top]), sum(montantes), 100) if top else None
    cli = dict(n_identificados=n, cobertura_identificacao_pct=razao(sum(bool(r.get("cliente_id")) for r in ret),len(ret),100),
               n_multiplos_pedidos=multiplos, multiplos_pct=razao(multiplos,n,100),
               n_com_compras_em_dias_distintos=varios_dias,
               mediana_dias_ate_segundo_dia_de_compra=median(intervalo) if intervalo else None,
               mediana_dias_ate_segundo_pedido=median(intervalo_pedido) if intervalo_pedido else None,
               participacao_top10_pct=participacao, n_top10=top,
               pares_de_dias_ambiguos=incertos,
               transicoes_produtos=[dict(origem=k[0], destino=k[1], transicoes=v,
                                         compradores=pessoas_por_par[k]) for k,v in transicoes.most_common()],
               n_com_recompra_declarada=recompras, n_com_renovacao_declarada=renovacoes,
               n_com_tipo_incompleto=sem_tipo, n_com_varios_produtos=cruzados,
               segmentos=[])
    for (rec, faixa), clientes in segmentos.items():
        pedidos = [r for compras in clientes for r in compras]
        cli["segmentos"].append(dict(recencia_dias=rec, frequencia=faixa, compradores=len(clientes),
                                      pedidos=len(pedidos), apos_devolucoes=dinheiro(pedidos, "apos_devolucoes"),
                                      liquido_retidos=dinheiro(pedidos,"liquido")))
    hist = []
    meses_com_venda = sorted(set(mes(r) for r in rs))
    for orig, cont in sorted(coortes.items()):
        for periodo in meses_com_venda:
            if periodo <= orig:
                continue
            a, m = map(int, periodo.split("-"))
            hist.append(dict(primeiro_mes_observado=orig, mes=periodo, tamanho=cont[orig],
                             voltaram=cont[periodo], retorno_pct=razao(cont[periodo],cont[orig],100),
                             meses_nas_bordas_incompletos=(orig==inicio.isoformat()[:7] and inicio.day>1)
                                or (periodo==fim.isoformat()[:7] and fim.day<calendar.monthrange(a,m)[1])))
    return cli, hist


def calcular(vendas, midia=None, inicio=None, fim=None, moeda="BRL"):
    moeda = moeda.upper()
    if not re.fullmatch("[A-Z]{3}", moeda):
        raise ValueError("Moeda deve ter três letras")
    qv, qm = Counter(), Counter()
    vs = list(ler(vendas, moeda, "vendas", qv))
    ms = list(ler(midia, moeda, "midia", qm)) if midia else []
    datas = [r["data"] for lote in (vs, ms) for r in lote]
    ini = dia(inicio) if inicio else min(datas, default=None)
    final = dia(fim) if fim else max(datas, default=None)
    if ini and final and ini > final:
        if inicio and fim:
            raise ValueError("Início posterior ao fim")
        ini, final = (ini, None) if inicio else (None, final)
    def filtrar(lote, venda, q):
        validos = []
        for r in lote:
            if (ini is not None and r["data"] < ini) or (final is not None and r["data"] > final):
                q["fora_da_janela"] += 1
                continue
            item = preparar(r, venda, q)
            if item:
                validos.append(item)
        q["linhas_utilizadas"] = len(validos)
        return validos
    vs = filtrar(vs, True, qv)
    ms = filtrar(ms, False, qm)
    clientes, coortes = base(vs, ini, final)
    receita_base = soma(vs, "apos_devolucoes")
    produtos = [dict(produto=k, **resumo(g),
                     mix_apos_devolucoes_pct=razao(soma(g, "apos_devolucoes"), receita_base, 100))
                for k,g in grupos(vs, lambda r:r["produto"]).items()]
    if midia and ini is not None and final is not None:
        qm["dias_sem_linha"] = (final - ini).days + 1 - len({r["data"] for r in ms})
    if ini is not None and final is not None:
        qv["meses_sem_pedido_pago"] = 12 * (final.year - ini.year) + final.month - ini.month + 1 - len({mes(r) for r in vs})
    return {
        "moeda": moeda, "inicio": ini.isoformat() if ini else None, "fim": final.isoformat() if final else None,
        "limites_inferidos": [x for x,y in (("inicio",inicio),("fim",fim)) if y is None],
        "total": resumo(vs), "mensal": quebra(vs, mes, "mes", resumo),
        "produtos": produtos,
        "clientes": clientes, "coortes": coortes,
        "midia": {"total": resumo_midia(ms), "por_canal": quebra(ms,lambda r:r["canal"],"canal",resumo_midia),
                  "mensal": quebra(ms,mes,"mes",resumo_midia)} if midia else None,
        "qualidade": {"vendas":dict(qv), "midia":dict(qm) if midia else None},
        "criterios": [
            "Janela inclusiva de pagamento. Cada pedido aparece uma vez com seu estado final conhecido. Devoluções voltam ao mês da venda.",
            "Tickets dividem pelo número de pedidos originalmente pagos. Percentuais de perdas usam o valor bruto pago.",
            "Compradores identificados, segmentos e coortes consideram pedidos com saldo positivo após devoluções e identificador disponível. Coorte de primeira compra observada na janela.",
            "Múltiplos pedidos podem incluir renovações. Recompra e renovação declaradas dependem da classificação da origem.",
            "Transições entre produtos diferentes em dias consecutivos de compra com um produto conhecido por dia. Concentração sobre valor após devoluções, 10% arredondados para cima, ao menos 10 compradores e identificação integral.",
            "Sem dados, totais monetários e taxas ausentes ficam nulos. Contagens refletem somente registros válidos, não o universo da empresa.",
            "CAC de mídia e ROAS exigem atribuição explícita. Não há inferência de LTV, lucro, retenção contratual ou atribuição entre plataformas."
        ]
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--vendas", required=True, type=Path)
    p.add_argument("--saida", required=True, type=Path)
    p.add_argument("--midia", type=Path)
    p.add_argument("--inicio")
    p.add_argument("--fim")
    p.add_argument("--moeda", default="BRL")
    a = p.parse_args()
    if a.saida.resolve() in {path.resolve() for path in (a.vendas, a.midia) if path}:
        p.error("Preserve os arquivos de origem usando saída separada")
    try:
        dados = calcular(a.vendas, a.midia, a.inicio, a.fim, a.moeda)
        tmp = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=a.saida.parent, delete=False) as f:
                tmp = Path(f.name)
                json.dump(dados, f, ensure_ascii=False, indent=2, allow_nan=False)
                f.write("\n")
            os.replace(tmp, a.saida)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
    except (ValueError, OSError, csv.Error) as erro:
        p.error(str(erro))


if __name__ == "__main__":
    main()
