"""Desempenho por setor a partir das Curvas ABC exportadas do RET (processo PROC-REL-SET-001).

Regras (manual da Curva ABC + decisões de Hugo):
- A Curva ABC **Geral** é a base financeira; Açougue, Hortifrúti e Padaria só dizem a que setor cada código pertence.
  O que não está em nenhum dos três é **Mercado**. Nunca somar a Geral com as setoriais.
- Código é texto (o RET exporta como número: 8092.0 -> "8092"). Classificação só por código exato.
- Bloqueiam o período: código repetido, código em dois setores, código setorial fora da Geral, valor setorial diferente
  da Geral, soma dos setores diferente da Geral.
- Lucro oficial = `Lucro R$` do RET; margem = soma(lucro) / soma(venda). Classe ABC = a do RET.
- Alertas objetivos (lucro negativo, CMV > venda, CMV ausente, descrição ausente) ficam como `ALERTA_PARA_REUNIAO`:
  não precisam de explicação para fechar o período (decisão de Hugo em 17/11/2026).
- Os arquivos do RET são só lidos; o Hoth guarda uma cópia e o resultado ao lado da planilha, em `Setores\\AAAA-MM`.
"""
import datetime as dt
import hashlib
import json
import os
import shutil
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import xlrd

SETORES = ["Mercado", "Açougue", "Hortifrúti", "Padaria"]
PAPEIS = {"geral": "Geral", "acougue": "Açougue", "hortifruti": "Hortifrúti", "padaria": "Padaria"}
DICAS = {"geral": ("GERAL", "MERCADO"), "acougue": ("ACOUGUE",), "hortifruti": ("HORTI",), "padaria": ("PADARIA",)}
TOL_VALOR, TOL_QTDE = 0.01, 0.001
ESTADO_ALERTA = "ALERTA_PARA_REUNIAO"


class ErroSetores(ValueError):
    pass


def _sem(s) -> str:
    return unicodedata.normalize("NFD", str(s)).encode("ascii", "ignore").decode().upper().strip()


def _num(v):
    if v in ("", None):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    return float(str(v).replace("R$", "").replace(".", "").replace(",", ".").strip())


def _codigo(celula) -> str:
    """Texto do código, sem espaços nem o ".0" que a conversão numérica do RET cria."""
    if celula.ctype == xlrd.XL_CELL_NUMBER:
        v = float(celula.value)
        return str(int(v)) if v.is_integer() else repr(v)
    return str(celula.value).replace(" ", "").replace("​", "").strip()


def papel_pelo_nome(nome: str) -> str | None:
    n = _sem(Path(nome).stem)
    achados = [p for p, dicas in DICAS.items() if any(d in n for d in dicas)]
    return achados[0] if len(achados) == 1 else None


class _Celula:
    """Célula com a mesma cara nos dois formatos (.xls pelo xlrd e .xlsx pelo openpyxl)."""
    def __init__(self, valor):
        self.value = "" if valor is None else valor
        self.ctype = xlrd.XL_CELL_NUMBER if isinstance(valor, (int, float)) and not isinstance(valor, bool) else xlrd.XL_CELL_TEXT


def _abrir(conteudo: bytes, nome: str):
    """(nome da aba, linhas de células). .xls é o formato do RET; .xlsx aparece quando o relatório foi salvo pelo Excel."""
    if conteudo[:2] == b"PK":
        import io
        import openpyxl
        try:
            wb = openpyxl.load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
        except Exception as e:  # noqa: BLE001
            raise ErroSetores(f"{nome}: não consegui abrir o .xlsx: {e}") from e
        try:
            if len(wb.sheetnames) != 1:
                raise ErroSetores(f"{nome}: tem {len(wb.sheetnames)} abas; o Curva ABC do RET tem uma só.")
            ws = wb[wb.sheetnames[0]]
            return ws.title, [[_Celula(v) for v in linha] for linha in ws.iter_rows(values_only=True)]
        finally:
            wb.close()
    try:
        wb = xlrd.open_workbook(file_contents=conteudo, encoding_override="cp1252")
    except Exception as e:  # noqa: BLE001 - qualquer falha de leitura vira mensagem ao usuário
        raise ErroSetores(f"{nome}: não consegui abrir como relatório do RET (.xls): {e}") from e
    if wb.nsheets != 1:
        raise ErroSetores(f"{nome}: tem {wb.nsheets} abas; o Curva ABC do RET tem uma só.")
    sh = wb.sheet_by_index(0)
    return sh.name, [sh.row(r) for r in range(sh.nrows)]


def ler_curva(conteudo: bytes, nome: str) -> dict:
    """Lê um relatório Curva ABC do RET. Recusa estrutura ambígua em vez de adivinhar."""
    aba, tabela = _abrir(conteudo, nome)
    valores = lambda r: [c.value for c in tabela[r]]
    cab = [r for r in range(min(20, len(tabela))) if {"CODIGO", "PRODUTO", "CMV R$", "LUCRO R$"} <= {_sem(x) for x in valores(r)}]
    if len(cab) != 1:
        raise ErroSetores(f"{nome}: não achei um cabeçalho único de Curva ABC (Código, Produto, CMV R$, Lucro R$).")
    titulos = [_sem(x) for x in valores(cab[0])]
    if len(titulos) < 16 or titulos[1] != "CODIGO" or titulos[2] != "PRODUTO" or titulos[9] != "CMV R$" or titulos[10] != "LUCRO R$":
        raise ErroSetores(f"{nome}: as colunas não estão na ordem do Curva ABC do RET.")
    preenchida = lambda c: c.value is not None and str(c.value).strip() != ""   # .xlsx traz None nas vazias
    linhas, sem_codigo = [], []
    for r in range(cab[0] + 1, len(tabela)):
        row = tabela[r]
        if len(row) < 13 or not any(preenchida(c) for c in row):
            continue
        codigo = _codigo(row[1])
        if not codigo or codigo.upper() in ("NAN", "NONE", "NULL"):
            if any(preenchida(c) for c in row[2:]):
                sem_codigo.append((r + 1, row))
            continue
        v = [c.value for c in row]
        try:
            venda, lucro = _num(v[5]) or 0.0, _num(v[10]) or 0.0
            linhas.append({"linha": r + 1, "codigo": codigo, "produto": str(v[2]).strip(), "un": _sem(v[3]),
                           "qtde": _num(v[4]) or 0.0, "venda": venda, "pct_venda_original": str(v[6]),
                           "pct_acumulada_original": str(v[7]), "classe": str(v[8]).strip(), "cmv": _num(v[9]),
                           "lucro": lucro, "margem_original": str(v[12]),
                           # margem do produto pela regra oficial (lucro RET ÷ venda): igual à do RET, sem depender do formato
                           "margem": round(lucro / venda, 6) if venda else None})
        except ValueError as e:
            raise ErroSetores(f"{nome}, linha {r + 1}: valor que não é número ({e}).") from e
    if not linhas:
        raise ErroSetores(f"{nome}: nenhum produto encontrado.")
    # Linhas de total no fim do relatório (sem código e sem produto; a venda é a soma das linhas): não são produtos.
    soma = sum(l["venda"] for l in linhas)

    def e_total(row) -> bool:
        if preenchida(row[2]) and _sem(row[2].value) not in ("", "VENDA", "TOTAL"):
            return False
        try:
            venda = _num(row[5].value)
        except ValueError:
            return False
        return venda is not None and abs(venda - soma) <= max(1.0, soma * 1e-6)
    sem_codigo = [n for n, row in sem_codigo if not e_total(row)]
    return {"nome": nome, "sha256": hashlib.sha256(conteudo).hexdigest(), "tamanho": len(conteudo), "aba": aba,
            "linha_cabecalho": cab[0] + 1, "linhas": linhas, "sem_codigo": sem_codigo}


def processar(fontes: dict[str, dict], periodo: str) -> dict:
    """fontes = {"geral"|"acougue"|"hortifruti"|"padaria": ler_curva(...)}. Devolve o resultado com estado FINAL ou
    BLOQUEADO e a lista de bloqueios (nada é escolhido por aproximação)."""
    faltam = [PAPEIS[p] for p in PAPEIS if p not in fontes]
    if faltam:
        raise ErroSetores(f"Faltam as Curvas ABC: {', '.join(faltam)}.")
    if len({f["sha256"] for f in fontes.values()}) < 4:
        raise ErroSetores("Dois papéis receberam o mesmo arquivo. Confira qual é Geral, Açougue, Hortifrúti e Padaria.")
    bloqueios = []
    for p, f in fontes.items():
        if f["sem_codigo"]:
            bloqueios.append(f"{PAPEIS[p]}: {len(f['sem_codigo'])} linha(s) sem código (linhas {f['sem_codigo'][:5]}).")
        repetidos = [c for c, n in Counter(l["codigo"] for l in f["linhas"]).items() if n > 1]
        if repetidos:
            bloqueios.append(f"{PAPEIS[p]}: código repetido no relatório: {', '.join(repetidos[:10])}.")
    chaves = {p: {l["codigo"] for l in f["linhas"]} for p, f in fontes.items()}
    for a, b in (("acougue", "hortifruti"), ("acougue", "padaria"), ("hortifruti", "padaria")):
        comuns = sorted(chaves[a] & chaves[b])
        if comuns:
            bloqueios.append(f"Código em dois setores ({PAPEIS[a]} e {PAPEIS[b]}): {', '.join(comuns[:10])}.")
    fora = sorted((chaves["acougue"] | chaves["hortifruti"] | chaves["padaria"]) - chaves["geral"])
    if fora:
        bloqueios.append(f"Código de setor que não está na Geral: {', '.join(fora[:10])}. Confira se os 4 arquivos são do mesmo período.")

    def setor(c):
        for p in ("acougue", "hortifruti", "padaria"):
            if c in chaves[p]:
                return PAPEIS[p]
        return "Mercado"

    geral = [dict(l, setor=setor(l["codigo"])) for l in fontes["geral"]["linhas"]]
    por_codigo = {l["codigo"]: l for l in geral}
    divergencias = []
    for p in ("acougue", "hortifruti", "padaria"):
        for l in fontes[p]["linhas"]:
            g = por_codigo.get(l["codigo"])
            if not g:
                continue
            for campo, tol in (("venda", TOL_VALOR), ("cmv", TOL_VALOR), ("lucro", TOL_VALOR), ("qtde", TOL_QTDE)):
                if abs((l[campo] or 0) - (g[campo] or 0)) > tol:
                    divergencias.append({"setor": PAPEIS[p], "codigo": l["codigo"], "campo": campo, "setorial": l[campo], "geral": g[campo]})
            if l["un"] != g["un"]:
                divergencias.append({"setor": PAPEIS[p], "codigo": l["codigo"], "campo": "un", "setorial": l["un"], "geral": g["un"]})
    if divergencias:
        bloqueios.append(f"{len(divergencias)} valor(es) da Curva ABC do setor diferente(s) da Geral (ex.: código {divergencias[0]['codigo']}, {divergencias[0]['campo']}).")

    total = _somar(geral)
    indicadores = {s: _somar([l for l in geral if l["setor"] == s]) for s in SETORES}
    conciliacao = []
    for campo, tol in (("produtos", 0), ("venda", TOL_VALOR), ("cmv", TOL_VALOR), ("lucro", TOL_VALOR)):
        soma = round(sum(indicadores[s][campo] for s in SETORES), 2)
        dif = round(total[campo] - soma, 2)
        conciliacao.append({"controle": campo, "geral": total[campo], "setores": soma, "diferenca": dif, "ok": abs(dif) <= tol})
    for un, q in total["qtde"].items():
        soma = round(sum(indicadores[s]["qtde"].get(un, 0) for s in SETORES), 3)
        conciliacao.append({"controle": f"qtde {un}", "geral": q, "setores": soma, "diferenca": round(q - soma, 3), "ok": abs(q - soma) <= TOL_QTDE})
    if not all(c["ok"] for c in conciliacao):
        bloqueios.append("A soma dos 4 setores não fecha com a Geral.")

    # controles auxiliares (não mudam os valores oficiais)
    acumulado = 0.0
    for l in sorted(geral, key=lambda x: -x["venda"]):
        acumulado += l["venda"] / total["venda"] if total["venda"] else 0
        l["classe_controle"] = "A" if acumulado <= 0.5 + 1e-9 else "B" if acumulado <= 0.8 + 1e-9 else "C"
        l["lucro_controle"] = l["venda"] - (l["cmv"] or 0)

    alertas = []
    for l in geral:
        regras = []
        if l["lucro"] < 0:
            regras.append(("LUCRO_RET_NEGATIVO", "Lucro R$ do RET negativo"))
        if l["cmv"] is not None and l["cmv"] > l["venda"]:
            regras.append(("CMV_MAIOR_QUE_VENDA", "CMV maior que a venda"))
        if l["venda"] > 0 and l["cmv"] is None:
            regras.append(("CMV_AUSENTE", "Venda sem CMV"))
        if not l["produto"]:
            regras.append(("DESCRICAO_AUSENTE", "Produto sem descrição"))
        for tipo, regra in regras:
            alertas.append({"id": f"{periodo}|{l['codigo']}|{tipo}", "tipo": tipo, "regra": regra, "codigo": l["codigo"],
                            "produto": l["produto"], "setor": l["setor"], "un": l["un"], "qtde": l["qtde"], "venda": l["venda"],
                            "cmv": l["cmv"], "lucro": l["lucro"], "classe": l["classe"], "estado": ESTADO_ALERTA})
    alertas.sort(key=lambda a: (a["lucro"], a["codigo"], a["tipo"]))
    for l in geral:
        l["alertas"] = [a["tipo"] for a in alertas if a["codigo"] == l["codigo"]]

    return {"periodo": periodo, "estado": "BLOQUEADO" if bloqueios else "FINAL", "bloqueios": bloqueios,
            "processado_em": dt.datetime.now().isoformat(timespec="seconds"),
            "fontes": {p: {k: f[k] for k in ("nome", "sha256", "tamanho", "aba", "linha_cabecalho")} | {"produtos": len(f["linhas"])}
                       for p, f in fontes.items()},
            "total": total, "indicadores": indicadores, "conciliacao": conciliacao, "divergencias": divergencias[:200],
            "lucro_x_venda_menos_cmv": sum(1 for l in geral if abs(l["lucro"] - l["lucro_controle"]) > TOL_VALOR + 1e-6),
            "abc_diferente_do_controle": sum(1 for l in geral if l["classe"] != l["classe_controle"]),
            "alertas": alertas, "produtos": geral}


def _somar(linhas) -> dict:
    qtde = defaultdict(float)
    for l in linhas:
        qtde[l["un"]] += l["qtde"]
    venda = round(sum(l["venda"] for l in linhas), 2)
    lucro = round(sum(l["lucro"] for l in linhas), 2)
    return {"produtos": len({l["codigo"] for l in linhas}), "venda": venda, "cmv": round(sum(l["cmv"] or 0 for l in linhas), 2),
            "lucro": lucro, "margem": round(lucro / venda, 6) if venda else None, "qtde": {u: round(q, 3) for u, q in sorted(qtde.items())}}


class ArquivoSetores:
    """Pasta `Setores` ao lado da planilha oficial: uma subpasta por período com as cópias dos 4 relatórios do RET e o
    `resultado.json`. Reimportar um período guarda a versão anterior em `Setores\\BKP`."""

    def __init__(self, pasta: Path):
        self.pasta = Path(pasta)

    def periodos(self) -> list[dict]:
        if not self.pasta.exists():
            return []
        saida = []
        for d in sorted(self.pasta.iterdir()):
            r = d / "resultado.json"
            if d.is_dir() and r.exists():
                j = json.loads(r.read_text(encoding="utf-8"))
                saida.append({"periodo": j["periodo"], "estado": j["estado"], "venda": j["total"]["venda"],
                              "alertas": len({a["codigo"] for a in j["alertas"]}), "processado_em": j["processado_em"]})
        return saida

    def ler(self, periodo: str) -> dict | None:
        r = self.pasta / periodo / "resultado.json"
        return json.loads(r.read_text(encoding="utf-8")) if r.exists() else None

    def gravar(self, resultado: dict, arquivos: dict[str, tuple[str, bytes]], *, substituir: bool) -> Path:
        if resultado["estado"] != "FINAL":
            raise ErroSetores("Período bloqueado: resolva os bloqueios antes de gravar.")
        destino = self.pasta / resultado["periodo"]
        if destino.exists():
            if not substituir:
                raise ErroSetores(f"{resultado['periodo']} já foi importado. Marque “substituir” para trocar (a versão atual vai para o BKP).")
            bkp = self.pasta / "BKP" / f"{resultado['periodo']} antes de {dt.datetime.now():%Y-%m-%d_%H%M%S}"
            bkp.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(destino), str(bkp))
        temp = self.pasta / f"~{resultado['periodo']}"
        if temp.exists():
            shutil.rmtree(temp)
        (temp / "Originais").mkdir(parents=True)
        for papel, (nome, conteudo) in arquivos.items():
            p = Path(nome)
            (temp / "Originais" / f"{p.stem} [{hashlib.sha256(conteudo).hexdigest()[:8]}]{p.suffix}").write_bytes(conteudo)
        (temp / "resultado.json").write_text(json.dumps(resultado, ensure_ascii=False), encoding="utf-8")
        os.replace(temp, destino)
        return destino


def comparar(atual: dict, anterior: dict | None) -> dict:
    """Variações contra o período anterior (full outer join por código). Sem base anterior: None, nunca infinito."""
    var = lambda a, b: None if not b else round(a / b - 1, 6)
    if not anterior:
        return {"periodo_anterior": None, "setores": {}, "produtos": {}}
    ant = {l["codigo"]: l for l in anterior["produtos"]}
    setores = {s: {"venda_anterior": anterior["indicadores"][s]["venda"], "lucro_anterior": anterior["indicadores"][s]["lucro"], "cmv_anterior": anterior["indicadores"][s]["cmv"],
                   "margem_anterior": anterior["indicadores"][s]["margem"],
                   "variacao_venda": var(atual["indicadores"][s]["venda"], anterior["indicadores"][s]["venda"])} for s in SETORES}
    produtos = {}
    for l in atual["produtos"]:
        a = ant.get(l["codigo"])
        produtos[l["codigo"]] = {"venda_anterior": a["venda"] if a else None, "qtde_anterior": a["qtde"] if a else None,
                                 "setor_anterior": a["setor"] if a else None, "margem_anterior": (a["lucro"] / a["venda"]) if a and a["venda"] else None}
    so_anterior = [{"codigo": c, "produto": l["produto"], "setor": l["setor"], "venda_anterior": l["venda"]}
                   for c, l in ant.items() if c not in produtos]
    return {"periodo_anterior": anterior["periodo"], "setores": setores, "produtos": produtos, "so_no_anterior": so_anterior}


def historico_produto(arquivo: "ArquivoSetores", codigo: str) -> list[dict]:
    """Um item por mês importado em que o produto aparece: números do RET, posição no setor (pela venda) e
    participação na venda do setor e da loja. Nada é recalculado: os valores vêm do resultado.json do mês."""
    saida = []
    for p in arquivo.periodos():
        r = arquivo.ler(p["periodo"])
        if not r:
            continue
        prod = next((x for x in r["produtos"] if str(x["codigo"]) == str(codigo)), None)
        if not prod:
            continue
        do_setor = sorted((x for x in r["produtos"] if x["setor"] == prod["setor"]), key=lambda x: -x["venda"])
        venda_setor = r["indicadores"].get(prod["setor"], {}).get("venda") or 0
        saida.append({**{k: prod.get(k) for k in ("produto", "un", "setor", "qtde", "venda", "cmv", "lucro", "margem", "classe", "alertas")},
                      "periodo": r["periodo"],
                      "posicao_setor": next(i for i, x in enumerate(do_setor, 1) if x["codigo"] == prod["codigo"]),
                      "produtos_setor": len(do_setor),
                      "part_setor": prod["venda"] / venda_setor if venda_setor else None,
                      "part_loja": prod["venda"] / r["total"]["venda"] if r["total"]["venda"] else None,
                      "regras": [a["regra"] for a in r["alertas"] if str(a["codigo"]) == str(codigo)]})
    return saida
