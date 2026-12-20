"""Converte páginas JSON de leitura em CSVs por caso, sem gravar os retornos brutos."""
import argparse
import csv
import datetime as dt
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sys
import unicodedata
from collections import Counter
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

VENDAS = "pedido_id data status bruto moeda cliente_id produto taxas tipo canal".split()
MIDIA = "data canal investimento moeda impressoes cliques".split()
STATUS = {"paid": "pago", "refunded": "reembolsado", "chargedback": "chargeback"}
HOTMART = {"APPROVED": "paid", "COMPLETE": "paid", "REFUNDED": "refunded",
           "CHARGEBACK": "chargedback", "PARTIALLY_REFUNDED": None}


class Erro(Exception):
    """Erro seguro para exibir ao usuário."""


def conferir(valor, mensagem):
    if not valor:
        raise Erro(mensagem)


def argumentos(online=False):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("origem", choices=["cakto", "hotmart", "meta"])
    p.add_argument("--papel", choices=["PRODUCER", "COPRODUCER", "AFFILIATE"],
                   default="PRODUCER", help="Papel da conta Hotmart")
    if online:
        p.add_argument("--conta", help="ID numérico da conta Meta Ads")
        p.add_argument("--versao", help="Versão da Graph API, por exemplo v27.0")
    else:
        p.add_argument("--entrada", type=Path, required=True)
    p.add_argument("--inicio", type=dt.date.fromisoformat, required=True)
    p.add_argument("--fim", type=dt.date.fromisoformat, required=True)
    p.add_argument("--moeda", required=True, type=str.upper)
    p.add_argument("--fuso", help="Nome IANA do fuso do caso ou da conta de anúncios",
                   default="America/Sao_Paulo")
    p.add_argument("--saida", type=Path, required=True)
    a = p.parse_args()
    conferir(a.inicio <= a.fim, "Início posterior ao fim.")
    conferir(re.fullmatch("[A-Z]{3}", a.moeda), "Use o código da moeda.")
    if a.origem == "cakto":
        conferir(a.moeda in {"BRL", "USD"}, "Consulte BRL e USD em etapas separadas.")
    a.zona = ZoneInfo(a.fuso)
    return a


def numero(valor, inteiro=False):
    if not inteiro and valor is None:
        return ""
    x = str(valor).strip()
    conferir(re.fullmatch(r"[0-9]+" if inteiro else r"[0-9]+(?:\.[0-9]{1,2})?", x),
             "Valor ausente ou inválido. Use valores numéricos da API, sem formatação.")
    return str(int(x)) if inteiro else format(Decimal(x), ".2f")


def texto(valor):
    if not isinstance(valor, str):
        return ""
    t = " ".join(unicodedata.normalize("NFKC", valor).split())
    if (len(t) > 120 or any(unicodedata.category(c).startswith("C") for c in t)
            or re.search(r"@|://|www\.|%[0-9a-f]{2}|(?:\d[\s.()/+-]*){8}|"
                         r"\b(?:bearer|token|senha|api[_-]?key|cpf|cnpj)\b|"
                         r"(?=[a-z0-9_-]{20,})(?=[a-z0-9_-]*\d)[a-z0-9_-]{20,}", t, re.I)):
        return ""
    return "'" + t if t.startswith(("=", "+", "-", "−", "＝")) else t


def canal(valor):
    # O campo de rastreio pode carregar um contato ou identificador individual.
    nome = texto(valor).casefold().replace("_", " ").replace("-", " ")
    return nome if nome in {
        "meta", "meta ads", "facebook", "facebook ads", "fb", "instagram", "ig",
        "google", "google ads", "youtube", "whatsapp", "telegram", "tiktok", "linkedin",
        "email", "e mail", "newsletter", "organic", "orgânico", "organico", "direct",
        "direto", "hotmart", "afiliado", "parceiro", "referral", "indicação", "indicacao"
    } else ""


def pagina_cakto(p, idx):
    conferir(p.get("ok") is not False, "A Cakto retornou erro na consulta.")
    dados = p.get("data", p)
    info = p.get("pagination") or (dados.get("pagination") if isinstance(dados, dict) else None)
    if info:
        notas = [p.get("notes"), info.get("notes"), dados.get("notes") if isinstance(dados, dict) else None]
        conferir(not re.search(r"truncad|truncat|cortad|reduza.{0,24}limit", str(notas), re.I),
                 "A Cakto sinalizou um corte. Reduza o limite e repita a consulta.")
        itens = dados if isinstance(dados, list) else dados.get("results", dados.get("items"))
        conferir(type(info.get("page")) is int and info["page"] == idx and type(info.get("has_more")) is bool,
                 "Ordem ou metadados de páginas MCP inválidos.")
        mais = info["has_more"]
        if mais:
            conferir(info.get("next_page") == idx + 1, "Faltam páginas MCP intermediárias.")
        else:
            conferir(info.get("next_page") is None, "Página final MCP com continuação contraditória.")
        return itens, info.get("total"), mais
    conferir(isinstance(dados, dict) and "count" in dados, "Falta a contagem da Cakto.")
    return dados.get("results"), dados["count"], bool(dados.get("next"))


def item_hotmart(item, a, avisos):
    """Usa aprovação, preço e moeda da compra. Não presume que comissão seja receita."""
    compra = item.get("purchase", {})
    preco = compra.get("price") or {}
    situacao = compra.get("status")
    if compra.get("commission_as") != a.papel:
        avisos["papel_divergente_ou_ausente"] += 1
        return
    if preco.get("currency_code") != a.moeda:
        avisos["outra_moeda_ou_moeda_ausente"] += 1
        return
    if situacao == "PARTIALLY_REFUNDED":
        avisos["estorno_parcial_exige_conciliacao"] += 1
        return
    if situacao not in HOTMART:
        avisos["estado_nao_incluido"] += 1
        return
    milissegundos = compra.get("approved_date")
    if not milissegundos or preco.get("value") is None:
        avisos["sem_aprovacao_ou_valor"] += 1
        return
    conferir(re.fullmatch("[0-9]{12,13}", str(milissegundos)), "Verifique approved_date em milissegundos.")
    hora = dt.datetime.fromtimestamp(int(milissegundos) / 1000, tz=a.zona)
    if not a.inicio <= hora.date() <= a.fim:
        avisos["aprovacao_fora_da_janela"] += 1
        return
    tarifa = compra.get("hotmart_fee") or {}
    taxa = tarifa.get("total") if tarifa.get("currency_code") == a.moeda else None
    return dict(id=compra.get("transaction"), paidAt=hora.isoformat(), currency=a.moeda,
                status=HOTMART[situacao], amount=preco["value"], fees=taxa,
                customer={"id": (item.get("buyer") or {}).get("ucode")}, product=item.get("product"),
                subscription=compra.get("is_subscription") is True,
                subscription_period=compra.get("recurrency_number"),
                utm_source=(compra.get("tracking") or {}).get("source"))


def converter(a, paginas, online=False):
    cakto = a.origem == "cakto"
    hotmart = a.origem == "hotmart"
    venda = cakto or hotmart
    campos = VENDAS if venda else MIDIA
    destino = a.saida
    registro = Path(str(destino) + ".fonte.json")
    conferir(not destino.exists() and not registro.exists(), "Escolha uma saída nova por consulta.")
    chave = secrets.token_bytes(32)
    def codigo(prefixo, valor):
        if valor in (None, ""):
            return ""
        conferir(isinstance(valor, (str, int)) and str(valor).strip(), "Identificador inválido.")
        return hmac.new(chave, f"{prefixo}/{valor}".encode(), hashlib.sha256).hexdigest()[:32]

    def data(valor):
        if venda:
            hora = dt.datetime.fromisoformat(valor.replace("Z", "+00:00"))
            conferir(hora.tzinfo is not None, "O pagamento precisa de fuso explícito.")
            dia = hora.astimezone(a.zona).date()
        else:
            dia = dt.date.fromisoformat(valor)
        conferir(a.inicio <= dia <= a.fim, "Há datas fora do período autorizado.")
        return dia.isoformat()

    vistos, totais, avisos = set(), Counter(), Counter()
    mais, total, n, conta = True, None, 0, None
    origem = {"fonte": a.origem, "via": "API GET" if online else "páginas JSON",
              "inicio": str(a.inicio), "fim": str(a.fim), "moeda": a.moeda, "fuso": a.fuso}
    if hotmart:
        origem.update(papel=a.papel, estados_solicitados=list(HOTMART) if online else None)
        if not online:
            avisos["cobertura_de_estados_a_conferir"] = 1
        grupo = 0
    elif not venda and online:
        origem["versao_graph"] = a.versao
    criados = []
    def abrir(arq):
        fd = os.open(arq, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        criados.append(arq)
        return os.fdopen(fd, "w", encoding="utf-8", newline="")

    try:
        with abrir(destino) as arquivo:
            csvout = csv.DictWriter(arquivo, fieldnames=campos, delimiter=";")
            csvout.writeheader()
            for n, pagina in enumerate(paginas, 1):
                conferir(mais or hotmart, "Há páginas após o término informado.")
                conferir(isinstance(pagina, dict) and "error" not in pagina, "Página inválida.")
                if cakto:
                    itens, contagem, mais = pagina_cakto(pagina, n)
                    if n == 1:
                        total = contagem
                    conferir(type(contagem) is int and contagem == total and total >= 0,
                             "Total da Cakto ausente ou variou durante a consulta.")
                elif hotmart:
                    itens = pagina.get("items")
                    info = pagina.get("page_info")
                    conferir(isinstance(itens, list) and isinstance(info, dict), "Falta a paginação da Hotmart.")
                    if n == 1 or not mais:
                        conferir(not info.get("prev_page_token"), "Falta a página inicial da Hotmart.")
                        total = info.get("total_results")
                        conferir(total is None or (type(total) is int and total >= 0), "Total da Hotmart inválido.")
                        grupo = 0
                    conferir(info.get("total_results") == total, "Total da Hotmart mudou na consulta.")
                    grupo += len(itens)
                    mais = bool(info.get("next_page_token"))
                    conferir(total is None or not mais or grupo < total,
                             "Paginação da Hotmart contradiz o total de transações.")
                    if not mais:
                        if total is None:
                            avisos["sem_total_servidor"] += 1
                        else:
                            conferir(grupo == total, "Faltam transações em um grupo da Hotmart.")
                else:
                    itens = pagina.get("data")
                    mais = bool(pagina.get("paging", {}).get("next"))
                    if n == 1:
                        conferir(not pagina.get("paging", {}).get("previous"), "Falta a página inicial da Meta.")
                conferir(isinstance(itens, list), "Página sem coleção de itens.")
                if cakto:
                    lidos = totais["recebidos"] + len(itens)
                    conferir((mais and itens and lidos < total) or (not mais and lidos == total),
                             "Série da Cakto incompleta ou truncada. Confira limite e próxima página.")
                for r in itens:
                    conferir(isinstance(r, dict), "Item inesperado.")
                    totais["recebidos"] += 1
                    if hotmart:
                        r = item_hotmart(r, a, avisos)
                        if r is None:
                            continue
                    moeda = r.get("currency" if venda else "account_currency")
                    conferir(moeda == a.moeda, "Moeda ausente ou divergente.")
                    if venda:
                        pedido = codigo("pedido", r.get("id"))
                        conferir(pedido and pedido not in vistos, "Pedido ausente ou repetido. Refaça a consulta.")
                        vistos.add(pedido)
                        status = r.get("status")
                        if status not in STATUS:
                            avisos["estado_fora_de_paid_refunded_chargedback"] += 1
                            continue
                        dia = data(r.get("paidAt"))
                        bruto = numero(r.get("amount"))
                        conferir(bruto, "Falta o valor de um pedido pago.")
                        cliente = codigo("cliente", (r.get("customer") or {}).get("id"))
                        taxas = numero(r.get("fees")) if status == "paid" else ""
                        produto = texto((r.get("product") or {}).get("name"))
                        parcela = r.get("smart_installment") or {}
                        plano = bool(parcela) or r.get("paymentMethod") == "smart_installment"
                        if plano:
                            avisos["parcelamento_inteligente"] += 1
                            if parcela.get("installment") != 1:
                                # Mantém a cobrança nos totais e evita falsa recompra.
                                cliente = ""
                                avisos["parcela_sem_nova_decisao_confirmada"] += 1
                        if not cliente:
                            avisos["sem_cliente_id"] += 1
                        if not taxas:
                            avisos["sem_taxas"] += 1
                        if not produto:
                            avisos["sem_produto"] += 1
                        if status != "paid":
                            avisos["perda_integral_presumida"] += 1
                        if r.get("offer_type") in {"upsell", "downsell", "orderbump"}:
                            avisos["oferta_complementar"] += 1
                        periodo = r.get("subscription_period")
                        ciclo = not plano or parcela.get("installment") == 1
                        tipo = "renovacao" if ciclo and r.get("subscription") and isinstance(periodo, int) and periodo > 1 else "desconhecido"
                        csvout.writerow(dict(pedido_id=pedido, data=dia, status=STATUS[status], bruto=bruto,
                                             moeda=moeda, cliente_id=cliente, produto=produto, taxas=taxas,
                                             tipo=tipo, canal=canal(r.get("utm_source"))))
                    else:
                        cid = str(r.get("account_id", ""))
                        if conta is None:
                            conta = a.conta if online else cid
                        conferir(cid == conta and re.fullmatch("[0-9]+", cid), "Conta Meta ausente ou divergente.")
                        dia = data(r.get("date_start"))
                        conferir(dia == r.get("date_stop") and dia not in vistos,
                                 "Use apenas um total diário por conta, sem desdobramentos.")
                        conferir(not any(k in r for k in ("campaign_id", "adset_id", "ad_id")),
                                 "Use totais da conta Meta e evite misturar níveis.")
                        vistos.add(dia)
                        gasto = numero(r.get("spend"))
                        conferir(gasto, "Há dia sem investimento informado.")
                        csvout.writerow(dict(data=dia, canal="Meta Ads", investimento=gasto, moeda=moeda,
                                             impressoes=numero(r["impressions"], True) if r.get("impressions") is not None else "",
                                             cliques=numero(r["clicks"], True) if r.get("clicks") is not None else ""))
                    totais["exportados"] += 1
        conferir(n and not mais, "Extração incompleta. Há página pendente.")
        if cakto:
            conferir(totais["recebidos"] == total, "Extração truncada. Reduza o limite ou confira a paginação.")
            origem["total_servidor"] = total
        elif not venda:
            falta = (a.fim - a.inicio).days + 1 - len(vistos)
            if falta:
                avisos["dias_sem_linha"] = falta
        if not totais["exportados"]:
            avisos["sem_registros_utilizaveis"] = 1
        origem.update(paginas=n, recebidos=totais["recebidos"], exportados=totais["exportados"],
                      alertas=dict(avisos), gerado_utc=dt.datetime.now(dt.timezone.utc).isoformat())
        with abrir(registro) as f:
            json.dump(origem, f, ensure_ascii=False, indent=2)
        return origem
    except BaseException:
        for arq in criados:
            arq.unlink(missing_ok=True)
        raise


def executar(func):
    try:
        resultado = func()
    except Erro as exc:
        sys.exit(str(exc))
    except (OSError, ValueError, KeyError, TypeError, InvalidOperation, OverflowError,
            AttributeError, csv.Error, ZoneInfoNotFoundError):
        sys.exit("Falha ao validar entrada, permissões, datas ou resposta. Confira a referência de conexões.")
    print(json.dumps(resultado, ensure_ascii=False))


def local():
    a = argumentos()
    paginas = json.loads(a.entrada.read_text(encoding="utf-8-sig"), parse_float=Decimal)
    return converter(a, paginas if isinstance(paginas, list) else [paginas])


if __name__ == "__main__":
    executar(local)
