"""Conciliação dos títulos do contas a pagar com os pagamentos já gravados na planilha oficial.

O pagamento é procurado em **todos** os bancos: a forma e o banco escritos no RET mudam na hora da baixa.
Ordem (para no primeiro que decide; cada lançamento paga no máximo um título):

0. Marcação do usuário: cancelado, aguardando fatura, pago fora, pagamento confirmado (com o lançamento escolhido).
1. Lotérica: lançamento da Caixa Loja com o mesmo código de fornecedor e o mesmo documento -> conferido
   (valor diferente = pago com diferença).
2. Lotérica sem documento: mesmo código de fornecedor e valor, perto do vencimento -> conferido.
3. Comprovante: lançamento casado com comprovante cujo favorecido é o fornecedor, mesmo valor -> conferido.
4. Malote: título digitado numa fita ainda sem retorno -> no malote.
5. Nome: lançamento com o mesmo valor, perto do vencimento, cuja descrição traz uma palavra do nome do fornecedor
   (ex.: "vigilante de rua" digitado no Caixa Loja sem o código) -> provável.
6. Só valor: qualquer banco, mesmo valor, perto do vencimento, um único candidato -> provável.
Sem prova: saiu do RET -> baixado sem prova; senão vencido ou a vencer.
"""
import bisect
import datetime as dt
import re
from collections import defaultdict

from .classificador import chave_nome
from .texto import chave
from .titulos import doc_normalizado, gemeos, titulos_em_malote

# (dias antes do vencimento, dias depois) em que o pagamento pode aparecer
JANELA_LOTERICA = (-20, 45)       # malote pode voltar semanas depois
JANELA_VALOR = (-5, 10)
JANELA_FATURA = (-10, 60)         # compra no cartão: o débito da fatura vem até ~2 meses depois
TARIFA_BOLETO = 1.65
JANELA_NOME = (-7, 15)            # com o nome (ou apelido) do fornecedor no banco a janela pode ser maior
JUROS_PCT, JUROS_MAX = 0.05, 30.0  # pago acima do título por juros/multa/tarifa: até 5% e no máximo R$ 30
# palavras do banco que não identificam ninguém (não viram apelido)
GENERICAS = {"ENVIADO", "ENVIADA", "RECEBIDO", "TRANSF", "TRANSFERENCIA", "BOLETO", "BOLETOS", "PAGAMENTO", "PGTO",
             "TITULO", "TITULOS", "FORNEC", "DEBITO", "CREDITO", "TARIFA", "AVULSA", "CONTA", "CORRENTE", "QRCODE",
             "SANTANDER", "OUTROS", "BANCOS", "AGENDADO", "COMPRA", "CARTAO"}

SITUACOES = {
    "pago_conferido": "Pago e conferido",
    "pago_diferenca": "Pago com diferença",
    "pago_provavel": "Pago provável",
    "pago_fora": "Pago fora",
    "pago_malote": "Pago pelo malote",
    "no_malote": "No malote",
    "aguardando_fatura": "Aguardando fatura",
    "baixado_sem_prova": "Baixado no RET sem prova",
    "vencido": "Em aberto — vencido",
    "a_vencer": "Em aberto — a vencer",
    "cancelado": "Cancelado",
    "substituido": "Substituído (mesmo boleto reimportado)",
}
PAGOS = {"pago_conferido", "pago_diferenca", "pago_provavel", "pago_fora", "pago_malote"}
CODIGO = re.compile(r"^(\d{3,6}) - ")


def _codigo(descricao) -> str:
    m = CODIGO.match(str(descricao or ""))
    return m.group(1) if m else ""


def _nome(texto) -> str:
    """Começo do nome do fornecedor para comparar com o favorecido do comprovante. Nomes curtos ("BRF S.A")
    ficam vazios na chave_nome; nesse caso usa as letras do nome como estão."""
    texto = re.sub(r"^\d{3,6} - ", "", str(texto or ""))
    return chave_nome(texto)[:8] or re.sub(r"[^A-Z0-9]", "", chave(texto))[:8]


COMUNS = {"COMERCIO", "COMERCIAL", "LTDA", "ALIMENTOS", "DISTRIBUIDORA", "DISTRIBUICAO", "INDUSTRIA", "PRODUTOS",
          "SERVICOS", "BRASIL", "GERAL", "PAGAMENTO", "TITULO", "FORNECEDOR", "MENSALIDADE"}


def _palavras(texto) -> set[str]:
    texto = re.sub(r"^\d{3,6} - ", "", str(texto or ""))
    return {p for p in re.findall(r"[A-Z0-9]+", chave(texto)) if len(p) >= 5 and p not in COMUNS}


def tolerancia(valor: float) -> float:
    return min(abs(valor) * JUROS_PCT, JUROS_MAX)


def _acima(pago: float, valor: float) -> bool:
    """Pago acima do título dentro da tolerância de juros/multa/tarifa."""
    return 0.005 < pago - valor <= tolerancia(valor) + 0.005


def _palavras_banco(texto) -> set[str]:
    """Palavras de uma descrição bancária que identificam o favorecido ("PgtoQRCodePixAMBEV S A" -> {"AMBEV"})."""
    t = re.sub(r"(?i)(pgto|qr ?code|pix|transf|enviad[ao])", " ", str(texto or ""))
    return {p for p in re.findall(r"[A-Z0-9]+", chave(t)) if len(p) >= 4 and p not in COMUNS and p not in GENERICAS
            and not p.isdigit()}


def _dias(lanc, titulo) -> int:
    return (lanc["data"] - titulo["vencimento"]).days


def conciliar(titulos: list[dict], lancamentos: list[dict], favorecidos: dict | None = None,
              carteira_malotes=None, hoje: dt.date | None = None,
              itens_cartao: list | None = None) -> dict:
    """Devolve {id do título: resultado}. Não altera os títulos.

    `lancamentos`: da planilha oficial (id, banco, data, descricao, documento, valor).
    `favorecidos`: {id do lançamento: favorecido do comprovante} (Santander).
    `carteira_malotes`: Carteira (para saber os títulos que estão em malote).
    `itens_cartao`: compras das faturas do cartão (lidas do PDF, abertas ou não): {vencimento, valor, data_compra, descricao}.
    """
    hoje = hoje or dt.date.today()
    favorecidos = favorecidos or {}
    gem = gemeos(titulos)       # registro antigo do mesmo boleto (texto cortado pelo RET) -> o atual
    em_malote = titulos_em_malote(carteira_malotes) if carteira_malotes else {}
    em_malote = {gem.get(t, t): m for t, m in em_malote.items()}
    itens_fatura = carteira_malotes.itens_de_fatura() if carteira_malotes else set()
    saidas = [l for l in lancamentos if l.get("data") and (l.get("valor") or 0) < 0]
    por_id = {l["id"]: l for l in saidas}
    por_codigo = defaultdict(list)
    por_valor = defaultdict(list)
    for l in saidas:
        if l["banco"] == "Caixa Loja" and _codigo(l["descricao"]):
            por_codigo[_codigo(l["descricao"])].append(l)
        por_valor[round(-l["valor"], 2)].append(l)
    # índice por valor pago (para achar "mesmo valor" ou "valor + juros" sem varrer todos os lançamentos)
    ordenadas = sorted(saidas, key=lambda l: -l["valor"])
    chaves_valor = [-l["valor"] for l in ordenadas]

    def faixa(vmin: float, vmax: float):
        return ordenadas[bisect.bisect_left(chaves_valor, vmin - 1e-9):bisect.bisect_right(chaves_valor, vmax + 1e-9)]
    _pal: dict[str, set] = {}

    def palavras_lanc(l):
        p = _pal.get(l["id"])
        if p is None:
            p = _pal[l["id"]] = _palavras(l["descricao"]) | _palavras_banco(l["descricao"])
        return p
    usados: set[str] = set()
    res: dict[str, dict] = {}
    validos = [t for t in titulos if isinstance(t.get("vencimento"), dt.date)]
    pendentes = sorted(validos, key=lambda t: (t["vencimento"], t["id"]))

    def pago(t, situacao, lanc, prova, **extra):
        usados.add(lanc["id"])
        res[t["id"]] = {"situacao": situacao, "prova": prova, "id_lancamento": lanc["id"], "data_pagamento": lanc["data"],
                        "valor_pago": round(-lanc["valor"], 2), "banco_pagamento": lanc["banco"],
                        "descricao_pagamento": lanc["descricao"], **extra}

    # 0. marcações do usuário
    for t in pendentes:
        marca = t.get("marca") or ""
        if marca == "substituido" or t["id"] in gem:
            res[t["id"]] = {"situacao": "substituido", "prova": f"Mesmo boleto que {gem.get(t['id'], 'o registro atual')} (o RET mudou o texto)"}
        elif marca == "cancelado":
            res[t["id"]] = {"situacao": "cancelado", "prova": "Marcado como cancelado"}
        elif marca == "aguardando_fatura":
            # Compra da fatura do cartão (já aberta) com o mesmo valor, até 60 dias depois do vencimento do boleto.
            item = next((l for l in por_valor.get(round(float(t["valor"] or 0), 2), []) if l["id"] in itens_fatura
                         and l["id"] not in usados and JANELA_FATURA[0] <= _dias(l, t) <= JANELA_FATURA[1]), None)
            if item:
                pago(t, "pago_conferido", item, f"Fatura do cartão: {item['descricao']}")
            else:
                res[t["id"]] = {"situacao": "aguardando_fatura", "prova": "Cartão de crédito: baixa com a fatura"}
        elif marca == "pago_fora":
            res[t["id"]] = {"situacao": "pago_fora", "prova": t.get("observacao") or "Baixa manual"}
        elif marca == "confirmado" and t.get("lancamento_confirmado") in por_id:
            pago(t, "pago_conferido", por_id[t["lancamento_confirmado"]], "Confirmado por você")
    abertos = lambda: [t for t in pendentes if t["id"] not in res]

    # 0b. compra no cartão: o título do RET vence no dia da fatura, com o valor e a data da compra do item da fatura.
    #     Fatura já aberta (itens viraram lançamentos) -> conferido; ainda não aberta -> aguardando a fatura.
    livres_cartao = list(itens_cartao or [])
    for t in abertos():
        compra = t.get("compra") if isinstance(t.get("compra"), dt.date) else None
        # parcelado: o cartão põe o arredondamento numa parcela e o RET divide de outro jeito (1.286,68 x 1.286,67)
        perto = lambda x: abs(x["valor"] - float(t["valor"])) < (0.105 if "PARC" in chave(x["descricao"]) else 0.005)
        cands = [x for x in livres_cartao if x["vencimento"] == t["vencimento"] and perto(x)
                 and ((compra and abs((x["data_compra"] - compra).days) <= 5) or _palavras(t["fornecedor"]) & _palavras(x["descricao"]))]
        if not cands:
            continue
        x = min(cands, key=lambda x: abs((x["data_compra"] - compra).days) if compra else 0)
        livres_cartao.remove(x)
        lanc_item = next((l for l in por_valor.get(round(float(t["valor"]), 2), []) if l["id"] in itens_fatura
                          and l["id"] not in usados and JANELA_FATURA[0] <= _dias(l, t) <= JANELA_FATURA[1]), None)
        if lanc_item:
            pago(t, "pago_conferido", lanc_item, f"Fatura do cartão: {lanc_item['descricao']}")
        else:
            res[t["id"]] = {"situacao": "aguardando_fatura",
                            "prova": f"Na fatura do cartão de {x['vencimento']:%d/%m}: {x['descricao']} (compra {x['data_compra']:%d/%m})"}

    # 0c. fornecedor pago no cartão (aprendido): já teve título marcado como cartão ou achado numa fatura; os títulos
    #     dele que vencem no dia da fatura entram como "aguardando fatura" antes de o PDF chegar.
    #     Aprende com a marcação do usuário (qualquer data) ou com uma fatura ANTERIOR à do título (nunca com a mesma,
    #     senão quem ficou fora da fatura do mês seria marcado também).
    marcado_cartao = {t["codigo"] for t in pendentes if t.get("marca") == "aguardando_fatura"}
    achado_cartao = {}
    for t in pendentes:
        r_ = res.get(t["id"], {})
        if r_.get("situacao") == "aguardando_fatura" or str(r_.get("prova", "")).startswith("Fatura do cartão"):
            achado_cartao[t["codigo"]] = min(achado_cartao.get(t["codigo"], t["vencimento"]), t["vencimento"])
    dias_fatura = {x["vencimento"].day for x in (itens_cartao or [])} or {10}
    for t in abertos():
        aprendido = t["codigo"] in marcado_cartao or (t["codigo"] in achado_cartao and achado_cartao[t["codigo"]] < t["vencimento"])
        if aprendido and t["vencimento"].day in dias_fatura and t["vencimento"] >= hoje - dt.timedelta(days=45):
            res[t["id"]] = {"situacao": "aguardando_fatura",
                            "prova": "Fornecedor pago no cartão (aprendido) · vence no dia da fatura — confirma quando a fatura chegar"}

    # 1-2. lotérica / Caixa Loja com o código do fornecedor
    for t in abertos():
        cands = [l for l in por_codigo.get(t["codigo"], []) if l["id"] not in usados
                 and JANELA_LOTERICA[0] <= _dias(l, t) <= JANELA_LOTERICA[1]]
        doc = doc_normalizado(t.get("documento"))
        com_doc = [l for l in cands if doc and doc_normalizado(l.get("documento")) == doc]
        if com_doc:
            l = min(com_doc, key=lambda l: abs(-l["valor"] - t["valor"]))
            igual = abs(-l["valor"] - t["valor"]) < 0.005
            pago(t, "pago_conferido" if igual else "pago_diferenca", l,
                 f"Lotérica/Caixa Loja: fornecedor e documento {t['documento']}")
            continue
        mesmo_valor = [l for l in cands if abs(-l["valor"] - t["valor"]) < 0.005]
        if mesmo_valor:
            l = min(mesmo_valor, key=lambda l: abs(_dias(l, t)))
            pago(t, "pago_conferido", l, "Lotérica/Caixa Loja: fornecedor e valor")

    # 3. comprovante do Santander com o favorecido = fornecedor
    for t in abertos():
        nome = _nome(t["fornecedor"])
        if not nome:
            continue
        cands = [l for v in (t["valor"], round(t["valor"] + TARIFA_BOLETO, 2)) for l in por_valor.get(v, [])
                 if l["id"] not in usados and l["id"] in favorecidos
                 and _nome(favorecidos[l["id"]]) == nome and JANELA_VALOR[0] <= _dias(l, t) <= JANELA_VALOR[1]]
        if cands:
            l = min(cands, key=lambda l: abs(_dias(l, t)))
            pago(t, "pago_conferido", l, f"Comprovante: {favorecidos[l['id']]}")
            continue
        com_juros = [l for l in faixa(t["valor"], t["valor"] + tolerancia(t["valor"]) + 0.005)
                     if l["id"] not in usados and l["id"] in favorecidos
                     and _nome(favorecidos[l["id"]]) == nome and _acima(-l["valor"], t["valor"])
                     and JANELA_NOME[0] <= _dias(l, t) <= JANELA_NOME[1]]
        if com_juros:
            l = min(com_juros, key=lambda l: abs(_dias(l, t)))
            pago(t, "pago_diferenca", l, f"Comprovante: {favorecidos[l['id']]} (juros/tarifa)")

    # 4. malote: voltou quando o boleto recebeu baixa no RET depois do envio, com o valor do título (ou com juros
    #    dentro da tolerância). O lançamento da lotérica, quando importado, continua sendo a prova (regra 1).
    envio_malote = {m["id"]: m.get("envio") for m in (carteira_malotes.malotes if carteira_malotes else [])}
    for t in abertos():
        if t["id"] not in em_malote:
            continue
        mid = em_malote[t["id"]]
        env, baixa = envio_malote.get(mid), t.get("baixa_ret")
        pago_ret = float(t.get("pago_ret") or t["valor"] or 0)
        if isinstance(env, dt.date) and isinstance(baixa, dt.date) and baixa >= env - dt.timedelta(days=1)                 and (abs(pago_ret - t["valor"]) < 0.005 or _acima(pago_ret, t["valor"])):
            res[t["id"]] = {"situacao": "pago_malote", "malote": mid, "data_pagamento": baixa, "valor_pago": round(pago_ret, 2),
                            "banco_pagamento": "Lotérica (malote)",
                            "prova": f"Malote {mid} enviado {env:%d/%m} · baixa no RET em {baixa:%d/%m}"}
        else:
            res[t["id"]] = {"situacao": "no_malote", "prova": f"Malote {mid}", "malote": mid}

    # Apelidos: como cada fornecedor aparece no banco, aprendido com os pagamentos já confirmados/conferidos.
    apelidos = defaultdict(set)
    for t in pendentes:
        r_ = res.get(t["id"], {})
        l = por_id.get(r_.get("id_lancamento", ""))
        if l and r_.get("situacao") in ("pago_conferido", "pago_diferenca") and l["banco"] != "Caixa Loja":
            apelidos[t["codigo"]] |= _palavras_banco(l["descricao"])

    def nomes(t):
        return (_palavras(t["fornecedor"]), apelidos.get(t["codigo"], set()))

    def casa_nome(t, l):
        proprio, apelido = nomes(t)
        desc = palavras_lanc(l)
        if proprio & desc:
            return "nome"
        if apelido & desc:
            return "apelido"
        return ""

    # 5. nome (ou apelido) do fornecedor na descrição + valor exato -> conferido; com juros na tolerância -> diferença
    for t in abertos():
        cands = [(l, casa_nome(t, l)) for l in faixa(t["valor"] - 0.005, t["valor"] + tolerancia(t["valor"]) + 0.005)
                 if l["id"] not in usados
                 and JANELA_NOME[0] <= _dias(l, t) <= JANELA_NOME[1]
                 and (abs(-l["valor"] - t["valor"]) < 0.005 or _acima(-l["valor"], t["valor"]))]
        cands = [(l, k) for l, k in cands if k]
        if not cands:
            continue
        exatos = [(l, k) for l, k in cands if abs(-l["valor"] - t["valor"]) < 0.005]
        l, k = min(exatos or cands, key=lambda x: abs(_dias(x[0], t)))
        quem = "Apelido aprendido" if k == "apelido" else "Nome do fornecedor"
        if exatos:
            pago(t, "pago_conferido", l, f"{quem} em {l['banco']}: {l['descricao']}")
        else:
            pago(t, "pago_diferenca", l, f"{quem} em {l['banco']}: {l['descricao']} (juros/tarifa)")

    # 5b. vários títulos do mesmo fornecedor pagos num lançamento só
    grupos = defaultdict(list)
    for t in abertos():
        base = t.get("baixa_ret") if isinstance(t.get("baixa_ret"), dt.date) else t["vencimento"]
        grupos[(t["codigo"], base)].append(t)
    for (cod, base), ts in grupos.items():
        if len(ts) < 2:
            continue
        soma = round(sum(float(t["valor"]) for t in ts), 2)
        cands = [l for l in faixa(soma - 0.05, soma + 0.05) if l["id"] not in usados
                 and JANELA_NOME[0] <= (l["data"] - base).days <= JANELA_NOME[1] and casa_nome(ts[0], l)]
        if cands:
            l = min(cands, key=lambda l: abs((l["data"] - base).days))
            for t in ts:
                pago(t, "pago_conferido", l, f"Pago junto ({len(ts)} títulos, R$ {soma:.2f}) em {l['banco']}: {l['descricao']}")
                usados.add(l["id"])

    # 5c. valor exato no dia da baixa do RET (±1 dia), um único candidato
    for t in abertos():
        b = t.get("baixa_ret")
        if not isinstance(b, dt.date):
            continue
        cands = [l for l in por_valor.get(t["valor"], []) if l["id"] not in usados and abs((l["data"] - b).days) <= 1]
        if len(cands) == 1:
            pago(t, "pago_conferido", cands[0], f"Mesmo valor no dia da baixa do RET em {cands[0]['banco']}: {cands[0]['descricao']}")

    # 5d. boleto pago no dia do vencimento (agendado): débito de título com o valor exato no próprio vencimento,
    #     único candidato no dia
    boleto = re.compile(r"PAGAMENTO DE (TITULO|BOLETO)|PGTO FORNEC TIT|PAG(TO)? BOLETO")
    for t in abertos():
        cands = [l for l in por_valor.get(t["valor"], []) if l["id"] not in usados and l["data"] == t["vencimento"]
                 and boleto.search(chave(l["descricao"]))]
        if len(cands) == 1:
            pago(t, "pago_conferido", cands[0], f"Boleto pago no vencimento em {cands[0]['banco']}: {cands[0]['descricao']}")

    # 6. só pelo valor, em qualquer banco (um único candidato)
    for t in abertos():
        cands = [l for l in por_valor.get(t["valor"], []) if l["id"] not in usados
                 and JANELA_VALOR[0] <= _dias(l, t) <= JANELA_VALOR[1]]
        if len(cands) == 1:
            pago(t, "pago_provavel", cands[0], f"Mesmo valor em {cands[0]['banco']} — confirme")
        elif 1 < len(cands) <= 3:
            res[t["id"]] = {"situacao": "", "candidatos": [c["id"] for c in cands],
                            "prova": f"{len(cands)} pagamentos com o mesmo valor — escolha qual"}
        elif cands:   # valor comum (ex.: 100,00): listar todos só atrapalha
            res[t["id"]] = {"situacao": "", "prova": f"{len(cands)} pagamentos com esse valor perto do vencimento — nenhum com o nome do fornecedor"}

    # sem prova
    for t in pendentes:
        r = res.setdefault(t["id"], {"situacao": "", "prova": ""})
        if not r["situacao"]:
            if t.get("no_ret") == "Não":
                r["situacao"] = "baixado_sem_prova"
                if not r["prova"] and isinstance(t.get("baixa_ret"), dt.date):
                    r["prova"] = f"Baixado no RET em {t['baixa_ret']:%d/%m/%Y}; falta extrato, comprovante ou lotérica"
            else:
                r["situacao"] = "vencido" if t["vencimento"] < hoje else "a_vencer"
    for t in pendentes:  # o malote fica como informação mesmo depois de pago
        res[t["id"]]["malote"] = em_malote.get(t["id"], "")
    return res


def aplicar_resultado(titulos: list[dict], resultado: dict):
    """Copia o resultado da conciliação para os títulos (colunas gravadas para o Power BI)."""
    for t in titulos:
        r = resultado.get(t["id"], {})
        t["situacao"] = SITUACOES.get(r.get("situacao", ""), "")
        t["prova"] = r.get("prova", "")
        t["id_lancamento"] = r.get("id_lancamento", "")
        t["data_pagamento"] = r.get("data_pagamento", "")
        t["valor_pago"] = r.get("valor_pago", "")
        t["malote"] = r.get("malote", "")
