"""Leituras HTTPS paginadas de Cakto, Hotmart e Meta Ads Insights. Nenhuma escrita remota."""
import datetime as dt
from decimal import Decimal
import http.client
import json
import os
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from importar import argumentos, conferir, converter, Erro, executar, HOTMART


class SemRedirecionamento(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def obter(url, parametros, token):
    # Nunca siga endereços da paginação nem envie credenciais na URL.
    req = Request(url + "?" + urlencode(parametros), method="GET",
                  headers={"Authorization": "Bearer " + token, "Accept": "application/json"})
    cliente = build_opener(SemRedirecionamento())
    for tentativa in range(3):
        try:
            with cliente.open(req, timeout=35) as resposta:
                conteudo = resposta.read(16_000_001)
            conferir(len(conteudo) <= 16_000_000, "Resposta grande. Divida a janela.")
            dados = json.loads(conteudo, parse_float=Decimal)
            conferir(isinstance(dados, dict) and "error" not in dados, "A API retornou erro.")
            return dados
        except HTTPError as exc:
            if exc.code in (401, 403):
                raise Erro("Sem autorização. Verifique o acesso de leitura na plataforma.") from None
            if exc.code not in (429, 500, 502, 503, 504) or tentativa == 2:
                raise Erro(f"Falha HTTP {exc.code}. Verifique a versão, filtros e limites.") from None
            espera = exc.headers.get("Retry-After", "") if exc.headers else ""
            if espera and (not espera.isdecimal() or int(espera) > 30):
                raise Erro("Limite de consultas. Aguarde a liberação do provedor.") from None
            time.sleep(max(int(espera or 0), 2 ** tentativa))
        except (URLError, TimeoutError, http.client.HTTPException):
            if tentativa == 2:
                raise Erro("A API não respondeu. A extração foi interrompida.") from None
            time.sleep(2 ** tentativa)


def consultar_hotmart(a, transporte, token):
    url = "https://developers.hotmart.com/payments/api/v1/sales/history"
    def inicio(dia):
        return int(dt.datetime.combine(dia, dt.time(), tzinfo=a.zona).timestamp()) * 1000
    for status in HOTMART:
        consultas = set()
        parametros = dict(commission_as=a.papel, transaction_status=status, max_results=50,
                          start_date=inicio(a.inicio), end_date=inicio(a.fim + dt.timedelta(days=1)) - 1)
        for _ in range(10000):
            p = transporte(url, dict(parametros), token)
            conferir(isinstance(p.get("items"), list) and
                     all(item.get("purchase", {}).get("status") == status for item in p["items"]),
                     "Hotmart retornou itens fora do filtro. Confira o histórico.")
            yield p
            prox = p.get("page_info", {}).get("next_page_token")
            if not prox:
                break
            conferir(isinstance(prox, str) and prox not in consultas, "Cursor Hotmart inválido ou repetido.")
            consultas.add(prox)
            parametros["page_token"] = prox
        else:
            raise Erro("Muitas páginas. Divida a janela de análise.")


def consultar(a, transporte=obter):
    cakto = a.origem == "cakto"
    cred = {"cakto": "CAKTO_ACCESS_TOKEN", "meta": "META_ADS_ACCESS_TOKEN",
            "hotmart": "HOTMART_ACCESS_TOKEN"}[a.origem]
    token = os.environ.get(cred, "").strip()
    conferir(token and token.isascii() and token.isprintable(), f"Configure {cred} no ambiente local ou use exportação.")
    if a.origem == "hotmart":
        yield from consultar_hotmart(a, transporte, token)
        return
    if cakto:
        url = "https://api.cakto.com.br/public_api/orders/"
        def inicio(dia):
            return dt.datetime.combine(dia, dt.time(), tzinfo=a.zona).isoformat()
        parametros = dict(currency=a.moeda, paidAt__gte=inicio(a.inicio),
                          paidAt__lt=inicio(a.fim + dt.timedelta(days=1)),
                          ordering="paidAt", page=1, limit=100)
    else:
        conferir(re.fullmatch("[0-9]+", a.conta or ""), "Use --conta com o ID numérico da Meta.")
        conferir(re.fullmatch(r"v[0-9]+\.0", a.versao or ""), "Informe a versão da Graph API em --versao.")
        url = f"https://graph.facebook.com/{a.versao}/act_{a.conta}/insights"
        periodo = json.dumps({"since": str(a.inicio), "until": str(a.fim)})
        parametros = dict(level="account", time_increment=1, time_range=periodo, limit=100,
                          fields="account_id,account_currency,date_start,date_stop,spend,impressions,clicks")
    cursores = set()
    for _ in range(10000):
        p = transporte(url, dict(parametros), token)
        yield p
        if cakto:
            if not p.get("next"):
                return
            conferir(p.get("results"), "A API sinalizou outra página sem retornar pedidos.")
            parametros["page"] += 1
        else:
            prox = p.get("paging", {})
            if not prox.get("next"):
                return
            cursor = prox.get("cursors", {}).get("after")
            conferir(isinstance(cursor, str) and cursor and cursor not in cursores, "Cursor Meta ausente ou repetido.")
            cursores.add(cursor)
            parametros["after"] = cursor
    raise Erro("Muitas páginas. Divida a janela de análise.")


def main():
    a = argumentos(online=True)
    return converter(a, consultar(a), online=True)


if __name__ == "__main__":
    executar(main)
