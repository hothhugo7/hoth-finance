"""Checklist do Painel: rotina diária e fechamento mensal, por prioridade.

O que o app consegue verificar sozinho vem marcado (automático); o resto o usuário marca, e a marcação fica guardada
por dia (diário) ou por mês (fechamento). Contas a Pagar fica fora por enquanto (vai ganhar alertas próprios).
"""
import calendar
import datetime as dt

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro",
         "dezembro"]


def dia_esperado(hoje: dt.date) -> dt.date:
    """Até que dia os lançamentos deveriam estar. Dia útil anterior; na terça, o de sábado e o de segunda ainda não
    entraram (o extrato de segunda mistura o sábado), então o esperado é a sexta."""
    d = hoje - dt.timedelta(days=1)
    while d.weekday() >= 5:
        d -= dt.timedelta(days=1)
    if hoje.weekday() == 1:          # terça
        d = hoje - dt.timedelta(days=4)
    return d


def _ultimo(lanc, banco):
    datas = [l["data"] for l in lanc if l.get("banco") == banco and isinstance(l.get("data"), dt.date)]
    return max(datas) if datas else None


def _br(d):
    return d.strftime("%d/%m") if d else "nenhum"


def _item(id_, titulo, detalhe, feito, automatico, destino):
    return {"id": id_, "titulo": titulo, "detalhe": detalhe, "feito": bool(feito), "automatico": automatico, "destino": destino}


NOMES_ALERTA = {"vence_hoje": ("vence hoje", "vencem hoje"), "vencido": ("vencido", "vencidos"),
                "em_cima": ("novo em cima da hora", "novos em cima da hora"),
                "duplicado": ("possível duplicado", "possíveis duplicados"),
                "diferenca": ("pago com diferença", "pagos com diferença"),
                "malote": ("malote sem retorno", "malotes sem retorno"), "sem_prova": ("baixado sem prova", "baixados sem prova")}


def _itens_contas_pagar(cp: dict) -> list[dict]:
    """Contas a pagar do dia (só com o RET): importado hoje? quanto vence hoje e quanto está em atraso."""
    ult = cp.get("ultima_importacao")
    if not cp.get("importado_hoje"):
        quando = f"última importação {str(ult)[8:10]}/{str(ult)[5:7]}" if ult else "nunca importado"
        return [_item("contas_pagar", "Importar o contas a pagar do RET e ver os boletos do dia", quando, False, True, "pagar")]
    partes = [f"{len(cp['faltam'])} em aberto hoje (R$ {cp['valor_faltam']:,.2f})".replace(",", "X").replace(".", ",").replace("X", ".")
              if cp.get("faltam") else "nada em aberto hoje"]
    if cp.get("atrasados"):
        partes.append(f"{len(cp['atrasados'])} em atraso")
    return [_item("contas_pagar", "Importar o contas a pagar do RET e ver os boletos do dia", " · ".join(partes), True, True, "pagar")]


def montar(lancamentos, *, meses_fechados: int, ano: int, hoje: dt.date, pendencias_mes: list, marcados: dict,
          relatorios_faltando: list | None = None, contas_pagar: dict | None = None) -> dict:
    """`relatorios_faltando`: relatórios obrigatórios ainda não importados na central (None = pasta indisponível)."""
    marc_dia = set((marcados.get("dia") or {}).get(hoje.isoformat(), []))
    esperado = dia_esperado(hoje)
    santander, caixa = _ultimo(lancamentos, "Santander"), _ultimo(lancamentos, "Caixa Loja")
    sem = sum(1 for l in lancamentos if not l.get("conta"))
    diario = [
        _item("santander", "Importar o extrato do Santander",
              f"último lançamento {_br(santander)} · esperado até {_br(esperado)} (sábado entra na terça)",
              santander and santander >= esperado, True, "importar"),
        _item("caixa", "Colar o Caixa Loja", f"último lançamento {_br(caixa)} · esperado até {_br(esperado)}",
              caixa and caixa >= esperado, True, "caixa"),
        _item("classificar", "Classificar os lançamentos sem conta",
              "nenhum pendente" if not sem else f"{sem} lançamento{'s' if sem > 1 else ''} sem conta", sem == 0, True, "lancamentos"),
        _item("comprovantes", "Conferir comprovantes e anotações do dia", "marque quando conferir",
              "comprovantes" in marc_dia, False, "lancamentos"),
    ]
    if contas_pagar is not None:
        diario += _itens_contas_pagar(contas_pagar)
    saida = {"dia": hoje.isoformat(), "diario": {"titulo": "Checklist diário", "itens": diario},
             "parcial": bool(contas_pagar and contas_pagar.get("carregando"))}
    saida["diario"]["feitos"] = sum(i["feito"] for i in diario)
    saida["diario"]["total"] = len(diario)

    mes = meses_fechados + 1
    if mes > 12:
        saida["mensal"] = None
        return saida
    chave_mes = f"{ano}-{mes:02d}"
    marc_mes = set((marcados.get("mes") or {}).get(chave_mes, []))
    fim = dt.date(ano, mes, calendar.monthrange(ano, mes)[1])
    cora = _ultimo(lancamentos, "Cora")
    tipos = {p.get("tipo"): p for p in pendencias_mes}
    manual = tipos.get("manual_vazia")
    sem_cls = tipos.get("sem_classificacao")

    def m(id_, titulo, detalhe, destino):
        return _item(id_, titulo, detalhe, id_ in marc_mes, False, destino)
    mensal = [
        _item("santander_mes", "Extrato completo do Santander", f"último lançamento {_br(santander)} · mês vai até {_br(fim)}",
              santander and santander >= fim, True, "importar"),
        _item("cora_mes", "Extrato do Cora (OFX, CSV e PDF)", f"último lançamento {_br(cora)} · mês vai até {_br(fim)}",
              cora and cora >= fim, True, "importar"),
        m("loterica_mes", "Lotérica do mês completa", "relatório do RET do mês inteiro", "importar"),
        _item("relatorios", "Relatórios do mês na central",
              "pasta do fechamento indisponível" if relatorios_faltando is None else
              "todos os obrigatórios importados" if not relatorios_faltando else "faltam: " + ", ".join(relatorios_faltando),
              relatorios_faltando == [], True, "central"),
        _item("classificados", "Todos os lançamentos do mês classificados",
              sem_cls["texto"] if sem_cls else "nenhum sem conta no mês", not sem_cls, True, "lancamentos"),
        _item("dre_manual", "DRE Manual preenchida", manual["texto"] if manual else "todas as contas manuais com valor",
              not manual, True, "projecoes"),
        m("impressos", "DRE e DFC impressas e arquivadas", "Imprimir / PDF em DRE Gerencial e DFC", "dre"),
        m("fechar", f"Fechar {MESES[mes - 1]}", "pelo bloco de fechamento no Painel", "painel"),
    ]
    saida["mensal"] = {"mes": chave_mes, "titulo": f"Fechamento de {MESES[mes - 1]}", "itens": mensal,
                       "feitos": sum(i["feito"] for i in mensal), "total": len(mensal)}
    return saida
