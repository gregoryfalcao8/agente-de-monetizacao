#!/usr/bin/env python3
"""Leitura opcional de mídia Google Ads e negócios HubSpot, sem salvar respostas brutas."""
import argparse
import csv
import datetime as dt
from decimal import Decimal, ROUND_HALF_UP
import http.client
import io
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

GOOGLE = "googleads.googleapis.com"
HUBSPOT = "api.hubapi.com"
LIMITE = 8_000_000
PAGINAS = 1000


class Erro(Exception):
    """Mensagem pública sem dados de conta."""


def exigir(condicao, mensagem="Resposta incompleta ou fora do formato esperado."):
    if not condicao:
        raise Erro(mensagem)


def segredo(nome):
    valor = os.environ.get(nome, "")
    exigir(re.fullmatch(r"[!-~]{1,8192}", valor),
           f"Verifique {nome} no ambiente local ou use uma exportação.")
    return valor


def conta(valor):
    exigir(re.fullmatch(r"[0-9]{10}|[0-9]{3}-[0-9]{3}-[0-9]{4}", valor),
           "Informe o ID de conta Google Ads com dez dígitos.")
    return valor.replace("-", "")


def requisicao(host, caminho, headers, corpo=None):
    # HTTPSConnection não segue redirecionamentos. O método depende do endpoint fixo.
    google = host == GOOGLE and re.fullmatch(r"/v26/customers/[0-9]{10}/googleAds:search", caminho)
    hub = host == HUBSPOT and caminho.startswith("/crm/objects/2026-03/0-3?")
    exigir((google and corpo is not None) or (hub and corpo is None), "Destino não permitido.")
    conexao = http.client.HTTPSConnection(host, timeout=30)
    try:
        payload = json.dumps(corpo).encode() if google else None
        conexao.request("POST" if google else "GET", caminho, body=payload, headers=headers)
        with conexao.getresponse() as resposta:
            if 300 <= resposta.status < 400:
                raise Erro("Redirecionamento recusado.")
            if resposta.status in (401, 403):
                raise Erro("Confira a conta, a validade do token e as permissões de leitura.")
            if resposta.status == 429:
                raise Erro("Limite de consultas atingido. Aguarde antes de repetir.")
            exigir(resposta.status == 200, f"Falha HTTP {resposta.status}. Consulta interrompida.")
            bruto = resposta.read(LIMITE + 1)
            exigir(len(bruto) <= LIMITE, "Página acima do limite de leitura.")
            exigir(resposta.length in (None, 0), "Resposta truncada.")
        return json.loads(bruto, parse_float=Decimal)
    finally:
        conexao.close()


def paginas(buscar, google):
    cursor = None
    vistos = set()
    for _ in range(PAGINAS):
        dados = buscar(cursor)
        exigir(isinstance(dados, dict) and "error" not in dados and not dados.get("errors")
               and dados.get("status") != "error")
        linhas = dados.get("results")
        exigir(isinstance(linhas, list) and len(linhas) <= (10000 if google else 100))
        for linha in linhas:
            exigir(isinstance(linha, dict))
            yield linha
        if google:
            cursor = dados.get("nextPageToken")
            if cursor in (None, ""):
                return
        else:
            paginacao = dados.get("paging", {})
            exigir(isinstance(paginacao, dict))
            if "next" not in paginacao:
                return
            seguinte = paginacao["next"]
            exigir(isinstance(seguinte, dict))
            cursor = seguinte.get("after")
        exigir(linhas and isinstance(cursor, str) and re.fullmatch(r"[!-~]{1,4096}", cursor)
               and cursor not in vistos, "Página vazia ou cursor inválido ou repetido.")
        vistos.add(cursor)
    raise Erro("Limite de páginas atingido. Use uma exportação para o conjunto completo.")


def natural(valor, tamanho=14):
    exigir(re.fullmatch(r"[0-9]{1," + str(tamanho) + "}", str(valor)),
           "Métrica ausente ou inválida.")
    return int(valor)


def google_ads(a, ler=requisicao):
    cliente = conta(a.conta)
    exigir(0 <= (a.fim - a.inicio).days < 366, "Use um intervalo de 1 a 366 dias.")
    exigir(re.fullmatch("[A-Z]{3}", a.moeda), "Informe a moeda da conta.")
    headers = {"Authorization": "Bearer " + segredo("GOOGLE_ADS_ACCESS_TOKEN"),
               "developer-token": segredo("GOOGLE_ADS_DEVELOPER_TOKEN"),
               "Content-Type": "application/json"}
    if os.environ.get("GOOGLE_ADS_LOGIN_CUSTOMER_ID"):
        headers["login-customer-id"] = conta(os.environ["GOOGLE_ADS_LOGIN_CUSTOMER_ID"])
    caminho = f"/v26/customers/{cliente}/googleAds:search"
    consulta = ("SELECT customer.id, customer.currency_code, customer.time_zone, segments.date, "
                "metrics.cost_micros, metrics.impressions, metrics.clicks FROM customer "
                f"WHERE segments.date BETWEEN '{a.inicio}' AND '{a.fim}' ORDER BY segments.date")
    def buscar(cursor):
        corpo = {"query": consulta}
        if cursor:
            corpo["pageToken"] = cursor
        return ler(GOOGLE, caminho, headers, corpo)

    dias = {}
    fuso = None
    for linha in paginas(buscar, True):
        c, s, m = (linha.get(k) for k in ("customer", "segments", "metrics"))
        exigir(all(isinstance(x, dict) for x in (c, s, m)))
        exigir(str(c.get("id")) == cliente and c.get("currencyCode") == a.moeda,
               "Conta ou moeda diferente da solicitada.")
        zona = c.get("timeZone")
        exigir(isinstance(zona, str) and re.fullmatch(r"[A-Za-z0-9_+./-]{1,80}", zona)
               and fuso in (None, zona), "Fuso da conta ausente ou inconsistente.")
        fuso = zona
        dia = dt.date.fromisoformat(s["date"])
        exigir(a.inicio <= dia <= a.fim and dia not in dias,
               "Dia repetido ou fora da janela do relatório.")
        gasto = (Decimal(natural(m.get("costMicros"), 19)) / 1_000_000).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP)
        dias[dia] = [dia, "Google Ads", gasto, a.moeda, natural(m.get("impressions")),
                     natural(m.get("clicks"))]
    exigir(dias, "Nenhum dia retornado. Verifique a cobertura antes de estimar investimento.")
    saida = io.StringIO()
    gravar = csv.writer(saida)
    gravar.writerow("data canal investimento moeda impressoes cliques".split())
    gravar.writerows(dias[d] for d in sorted(dias))
    return saida.getvalue(), {"dias_retornados": len(dias), "fuso": fuso,
                              "dias_sem_linha": (a.fim - a.inicio).days + 1 - len(dias)}


def codigo(x):
    if x in ("", None):
        return ""
    exigir(isinstance(x, str) and re.fullmatch("[a-zA-Z0-9_][a-zA-Z0-9_-]{0,99}", x),
           "Identificador de pipeline ou etapa incompatível.")
    return x


def hubspot(ler=requisicao):
    headers = {"Authorization": "Bearer " + segredo("HUBSPOT_ACCESS_TOKEN"),
               "Accept": "application/json"}
    def buscar(cursor):
        query = dict(limit=100, archived="false",
                     properties="pipeline,dealstage,amount,deal_currency_code")
        if cursor:
            query["after"] = cursor
        return ler(HUBSPOT, "/crm/objects/2026-03/0-3?" + urlencode(query), headers)

    vistos, grupos = set(), {}
    for linha in paginas(buscar, False):
        identificador = natural(linha.get("id"), 30)
        exigir(identificador not in vistos and linha.get("archived") is False,
               "Negócio repetido ou arquivado. Refaça a consulta.")
        vistos.add(identificador)
        props = linha.get("properties")
        exigir(isinstance(props, dict))
        moeda = props.get("deal_currency_code") or ""
        exigir(isinstance(moeda, str) and (not moeda or re.fullmatch("[A-Z]{3}", moeda)))
        chave = (codigo(props.get("pipeline")), codigo(props.get("dealstage")), moeda)
        grupo = grupos.setdefault(chave, [0, 0, Decimal(0)])
        grupo[0] += 1
        valor = props.get("amount")
        if valor not in ("", None):
            exigir(re.fullmatch(r"-?[0-9]{1,16}(?:\.[0-9]{1,6})?", str(valor)),
                   "Valor comercial em formato inesperado.")
            grupo[1] += 1
            if moeda:
                grupo[2] += Decimal(str(valor))
    resumo = []
    for (pipeline, etapa, moeda), (total, com_valor, montante) in sorted(grupos.items()):
        resumo.append(dict(pipeline=pipeline or None, etapa=etapa or None, moeda=moeda or None,
                           negocios=total, com_valor=com_valor, sem_valor=total-com_valor,
                           soma_valores_informados=format(montante, "f") if moeda and com_valor else None))
    dados = dict(fonte="HubSpot", consultado_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                 recorte="Posição atual dos negócios não arquivados. Valores comerciais declarados.",
                 negocios=len(vistos), grupos=resumo)
    return json.dumps(dados, ensure_ascii=False, indent=2) + "\n", {"negocios": len(vistos)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="origem", required=True)
    g = sub.add_parser("google")
    for k in ("inicio", "fim"):
        g.add_argument("--" + k, required=True, type=dt.date.fromisoformat)
    g.add_argument("--conta", required=True)
    g.add_argument("--moeda", required=True, type=str.upper)
    for parser in (g, sub.add_parser("hubspot")):
        parser.add_argument("--saida", type=Path, required=True)
    a = p.parse_args()
    exigir(not a.saida.exists() and a.saida.parent.is_dir(),
           "Use uma pasta existente e um nome de arquivo novo.")
    conteudo, resumo = google_ads(a) if a.origem == "google" else hubspot()
    fd = os.open(a.saida, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
        f.write(conteudo)
    print(json.dumps(resumo, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Erro as exc:
        sys.exit(str(exc))
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError,
            http.client.HTTPException):
        sys.exit("Verifique a conexão, formato dos dados e pasta de saída. Descarte saídas parciais.")
