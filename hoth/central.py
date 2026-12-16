"""Central de relatórios do fechamento.

Cada relatório do mês tem um tipo: o app lê os números que interessam, arquiva o arquivo na pasta do mês em
FECHAMENTO FINANCEIRO com nome padrão e propõe valores para a DRE Manual (que só mudam quando o usuário aplica).
O registro do que foi importado fica junto dos arquivos, em `<mês>\\.central\\registro.json` (pasta oculta).
"""
import datetime as dt
import io
import json
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from .texto import chave

MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro", "Novembro",
         "Dezembro"]
CFOPS_REVENDA = ["1102", "1403", "2102"]   # 1407 = uso e consumo: não é revenda
FICHA_COPA = 6                              # Copa e Cozinha (confirmado 02/12/2026; ajustável: central_ficha_copa)


class ErroCentral(ValueError):
    pass


@dataclass(frozen=True)
class Tipo:
    id: str
    titulo: str
    grupo: str
    subpasta: str
    nome: str
    ext: tuple
    descricao: str
    multiplo: bool = False


TIPOS = {t.id: t for t in [
    Tipo("curva_geral", "Curva ABC Geral", "Vendas e estoque", "Vendas e estoque", "Curva ABC Geral", (".xlsx", ".xls"),
         "Venda total → Faturamento; com as 3 dos setores, alimenta o Desempenho por setor"),
    Tipo("curva_acougue", "Curva ABC Açougue", "Vendas e estoque", "Vendas e estoque", "Curva ABC Açougue", (".xlsx", ".xls"),
         "Desempenho por setor"),
    Tipo("curva_hortifruti", "Curva ABC Hortifrúti", "Vendas e estoque", "Vendas e estoque", "Curva ABC Hortifrúti",
         (".xlsx", ".xls"), "Desempenho por setor"),
    Tipo("curva_padaria", "Curva ABC Padaria", "Vendas e estoque", "Vendas e estoque", "Curva ABC Padaria", (".xlsx", ".xls"),
         "Desempenho por setor"),
    Tipo("cfop", "Entrada por CFOP", "Vendas e estoque", "Vendas e estoque", "Entrada por CFOP", (".xlsx", ".xls"),
         "Notas de revenda → Custo do produto vendido"),
    Tipo("rede", "Extrato Rede", "Cartões", "Cartões", "Rede", (".xlsx",), "Taxas MDR → Tarifas de maquininhas Rede"),
    Tipo("cielo", "Extrato Cielo", "Cartões", "Cartões", "Cielo", (".xlsx",), "Taxas → Tarifas de maquininhas Cielo"),
    Tipo("fichas", "Fichas de consumo", "Consumo", "Fichas de consumo", "Ficha", (".pdf",),
         "Todas juntas; a ficha da copa → Copa e Cozinha", multiplo=True),
    Tipo("balancete", "Balancete (estoque)", "Vendas e estoque", "Vendas e estoque", "Balancete", (".xls", ".xlsx"), "Só arquiva"),
    Tipo("estoque085", "Entrada de estoque (tela 085)", "Vendas e estoque", "Vendas e estoque", "Entrada de estoque (tela 085)",
         (".xls", ".xlsx"), "Só arquiva"),
    Tipo("contas_pagas", "Contas Pagas (RET)", "Contas a pagar", "Contas a pagar", "Contas Pagas", (".xls", ".xlsx"), "Só arquiva"),
    Tipo("contas_pagar", "Contas a Pagar (RET)", "Contas a pagar", "Contas a pagar", "Contas a Pagar", (".xls", ".xlsx"), "Só arquiva"),
    Tipo("santander", "Extrato Santander", "Bancos", "Bancos", "Santander", (".xlsx",),
         "Todas as partes juntas (Santander 1, 2, 3…); confere com os lançamentos do app", multiplo=True),
    Tipo("cora", "Extrato Cora", "Bancos", "Bancos", "Cora", (".ofx", ".csv", ".pdf", ".xlsx"),
         "Só arquiva (OFX, CSV e PDF juntos)", multiplo=True),
    Tipo("loterica", "Lotérica (RET)", "Bancos", "Bancos", "Lotérica", (".xls", ".xlsx", ".pdf"), "Só arquiva"),
]}
OBRIGATORIOS = ["curva_geral", "curva_acougue", "curva_hortifruti", "curva_padaria", "cfop", "rede", "cielo", "fichas"]
CURVAS = {"curva_geral": "geral", "curva_acougue": "acougue", "curva_hortifruti": "hortifruti", "curva_padaria": "padaria"}


# ---------------------------------------------------------------- leitura

def _num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("R$", "").replace("\xa0", "").replace(" ", "").strip()
    if s in ("", "-"):
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _abas(conteudo: bytes, nome: str) -> dict[str, list[list]]:
    if nome.lower().endswith(".xls"):
        import xlrd
        with open(os.devnull, "w") as silencio:
            wb = xlrd.open_workbook(file_contents=conteudo, logfile=silencio)
        return {s.name: [s.row_values(i) for i in range(s.nrows)] for s in wb.sheets()}
    from openpyxl import load_workbook
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb = load_workbook(io.BytesIO(conteudo), data_only=True)   # não read_only: a Cielo não grava as dimensões
    return {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb}


def _cab(linhas, *titulos):
    """Índice da linha de cabeçalho que contém todos os títulos e o mapa título→coluna."""
    alvo = [chave(t) for t in titulos]
    for i, l in enumerate(linhas):
        cols = {chave(c): j for j, c in enumerate(l) if isinstance(c, str)}
        if all(a in cols for a in alvo):
            return i, cols
    return None, {}


def ler_cfop(conteudo, nome, cfg):
    revenda = [str(c) for c in (cfg.get("central_cfops_revenda") or CFOPS_REVENDA)]
    linhas = next(iter(_abas(conteudo, nome).values()))
    i, cols = _cab(linhas, "Emissão", "Total Nota")
    if i is None:
        raise ErroCentral(f"{nome}: não parece o relatório de Entrada de nota por CFOP (falta Emissão / Total Nota).")
    col, por, atual = cols[chave("Total Nota")], {}, None
    for l in linhas[i + 1:]:
        c0 = l[0] if l else None
        if isinstance(c0, str) and chave(c0).startswith("C.F.O.P"):
            atual = str(int(_num(l[2]))) if _num(l[2]) is not None else None
            por.setdefault(atual, 0.0)
        elif isinstance(c0, str) and chave(c0) == chave("Centro de custo"):
            break
        elif atual and isinstance(c0, (str, dt.date)) and re.match(r"\d{2}/\d{2}/\d{4}", str(c0) if isinstance(c0, str) else "00/00/0000"):
            por[atual] = round(por[atual] + (_num(l[col]) or 0.0), 2)
    if not por:
        raise ErroCentral(f"{nome}: nenhuma seção \"C.F.O.P.:\" encontrada.")
    return {"por_cfop": por, "cfops_revenda": revenda, "total": round(sum(v for k, v in por.items() if k in revenda), 2)}


def ler_rede(conteudo, nome, cfg):
    abas = {chave(k): v for k, v in _abas(conteudo, nome).items()}
    pag = abas.get(chave("pagamentos"))
    i, cols = _cab(pag or [], "valor MDR descontado")
    if i is None:
        raise ErroCentral(f"{nome}: não achei a aba \"pagamentos\" com a coluna \"valor MDR descontado\" (extrato da Rede).")
    c_mdr = cols[chave("valor MDR descontado")]
    c_bruto = next((j for k, j in cols.items() if k.startswith(chave("valor bruto da parcela"))), None)
    mdr = bruto = 0.0
    n = 0
    for l in pag[i + 1:]:
        v = _num(l[c_mdr]) if len(l) > c_mdr else None
        if v is None:
            continue
        n += 1
        mdr += v
        bruto += (_num(l[c_bruto]) or 0.0) if c_bruto is not None else 0.0
    ajustes = []
    aj = abas.get(chave("ajustes")) or []
    j, ca = _cab(aj, "motivo", "tipo do ajuste")
    if j is not None:
        c_val = next((c for k, c in ca.items() if k.startswith(chave("valor total original"))), None)
        for l in aj[j + 1:]:
            if len(l) > ca[chave("motivo")] and l[ca[chave("motivo")]]:
                ajustes.append({"motivo": str(l[ca[chave("motivo")]]), "tipo": str(l[ca[chave("tipo do ajuste")]]),
                                "valor": _num(l[c_val]) if c_val is not None else None})
    return {"tarifa": round(abs(mdr), 2), "bruto": round(bruto, 2), "lancamentos": n, "ajustes": ajustes}


def ler_cielo(conteudo, nome, cfg):
    linhas = max(_abas(conteudo, nome).values(), key=len)
    i, cols = _cab(linhas, "Data de pagamento", "Tipo de lançamento", "Taxa/tarifa")
    if i is None:
        raise ErroCentral(f"{nome}: não achei a tabela de lançamentos da Cielo (Data de pagamento, Tipo de lançamento, "
                          "Taxa/tarifa). O arquivo pode ter vindo vazio — baixe de novo pelo portal.")
    c_tipo, c_tx = cols[chave("Tipo de lançamento")], cols[chave("Taxa/tarifa")]
    c_bruto = cols.get(chave("Valor bruto"))
    por, bruto, n, aluguel = {}, 0.0, 0, 0.0
    for l in linhas[i + 1:]:
        if not l or not l[0]:
            continue
        tipo = str(l[c_tipo] or "").strip()
        tx = abs(_num(l[c_tx]) or 0.0)
        n += 1
        if chave(tipo).startswith(chave("Aluguel")):
            aluguel += abs((_num(l[c_bruto]) or 0.0) if c_bruto is not None else 0.0)   # vem no bruto, negativo
            continue
        por[tipo] = round(por.get(tipo, 0.0) + tx, 2)
        bruto += (_num(l[c_bruto]) or 0.0) if c_bruto is not None else 0.0
    tarifa = round(sum(por.values()), 2)
    saida = {"tarifa": tarifa, "bruto": round(bruto, 2), "lancamentos": n, "por_tipo": por, "aluguel": round(aluguel, 2)}
    t, ct = _cab(linhas[:i], "Valor bruto", "Taxa/tarifa")
    if t is not None and t + 1 < i:
        tot = _num(linhas[t + 1][ct[chave("Taxa/tarifa")]])
        if tot is not None and abs(abs(tot) - tarifa) > 0.01:
            saida["alerta"] = f"A soma das taxas ({tarifa:.2f}) não bate com o Totalizador do arquivo ({abs(tot):.2f})."
    return saida


def ler_ficha_texto(texto: str) -> dict:
    m = re.search(r"Fichas:\s*(\d+)\s*a\s*(\d+)", texto)
    if not m:
        raise ErroCentral("não parece uma Ficha de consumo do RET (falta \"Fichas: nnnn a nnnn\").")
    if m.group(1) != m.group(2):
        raise ErroCentral(f"o relatório traz as fichas {int(m.group(1))} a {int(m.group(2))} juntas; tire uma ficha por arquivo.")
    secoes = {"nao_baixadas": 0.0, "baixadas": 0.0}
    atual = None
    for linha in texto.splitlines():
        s = chave(linha)
        if re.match(r"^\d\)", linha.strip()):
            atual = "nao_baixadas" if "NAO BAIXADAS" in s else "baixadas" if "BAIXADAS" in s else None
        t = re.search(r"registro\(s\) listado\(s\)\s+[\d.,]+\s+([\d.,]+)", linha)
        if t and atual:
            secoes[atual] = round(_num(t.group(1)), 2)
    return {"ficha": int(m.group(1)), **{k: secoes[k] for k in ("baixadas", "nao_baixadas")}}


def ler_ficha(conteudo, nome, cfg):
    from pypdf import PdfReader
    try:
        texto = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(conteudo)).pages)
    except Exception as e:  # noqa: BLE001 — PDF corrompido ou protegido
        raise ErroCentral(f"{nome}: não consegui ler o PDF ({e}).") from e
    try:
        return ler_ficha_texto(texto)
    except ErroCentral as e:
        raise ErroCentral(f"{nome}: {e}") from e


def ler_curva(conteudo, nome, cfg):
    from . import setores
    try:
        c = setores.ler_curva(conteudo, nome)
    except setores.ErroSetores as e:
        raise ErroCentral(str(e)) from e
    return {"venda": round(sum(l["venda"] for l in c["linhas"]), 2), "cmv": round(sum(l["cmv"] or 0 for l in c["linhas"]), 2),
            "produtos": len(c["linhas"])}


def _natural(nome: str):
    return [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", nome)]


def ler_santander(arquivos: list[tuple[str, bytes]]) -> dict:
    """Partes do extrato do Internet Banking (máx. 500 linhas cada), na ordem do nome (Santander 1, 2, …).
    Junta tudo antes de gerar os IDs (iguais aos do Importar extrato) e tira linhas repetidas na emenda entre partes
    (mesma data, histórico, documento, valor e saldo). Os arquivos não são alterados."""
    from .leitores import _com_ids, _data_br
    from .texto import limpar
    partes = []
    for nome, conteudo in sorted(arquivos, key=lambda a: _natural(a[0])):
        linhas = next(iter(_abas(conteudo, nome).values()))
        i, cols = _cab(linhas, "Data", "Histórico")
        if i is None:
            raise ErroCentral(f"{nome}: não parece um extrato do Santander (falta o cabeçalho Data | Histórico).")
        conta = next((f"Ag {l[1]} Cc {l[3]}" for l in linhas[:i] if l and chave(l[0]) == "AGENCIA"), "")
        lin = []
        for l in linhas[i + 1:]:
            if not l or l[0] in (None, "") or not isinstance(l[3], (int, float)):
                continue
            lin.append({"banco": "Santander", "data": _data_br(l[0]), "descricao": limpar(l[1]), "documento": limpar(l[2]),
                        "valor": round(float(l[3]), 2), "saldo": _num(l[4]) if len(l) > 4 else None})
        partes.append({"nome": nome, "conta": conta, "linhas": lin})
    contas = {p["conta"] for p in partes if p["conta"]}
    if len(contas) > 1:
        raise ErroCentral(f"As partes são de contas diferentes: {', '.join(sorted(contas))}.")
    assinatura = lambda l: (l["data"], l["descricao"], l["documento"], l["valor"], l["saldo"])
    todas, sobrepostas = [], 0
    for p in partes:
        lin = p["linhas"]
        k = min(len(todas), len(lin))
        while k and [assinatura(x) for x in todas[-k:]] != [assinatura(x) for x in lin[:k]]:
            k -= 1
        sobrepostas += k
        todas += lin[k:]
    _com_ids("Santander", todas)
    datas = [l["data"] for l in todas]
    return {"conta": next(iter(contas), ""), "sobrepostas": sobrepostas, "quantidade": len(todas),
            "total": round(sum(l["valor"] for l in todas), 2),
            "de": min(datas).isoformat() if datas else None, "ate": max(datas).isoformat() if datas else None,
            "partes": [{"nome": p["nome"], "linhas": len(p["linhas"])} for p in partes],
            "_linhas": [{"id": l["id"], "data": l["data"].isoformat(), "descricao": l["descricao"], "valor": l["valor"]}
                        for l in todas]}


def conciliar_santander(linhas_extrato: list[dict], lancamentos: list[dict], ano: int, mes: int) -> dict:
    """Extrato do mês × lançamentos do Santander no app, pelo ID. Mostra o que falta de cada lado."""
    pref = f"{ano}-{mes:02d}"
    ext = [l for l in linhas_extrato if l["data"].startswith(pref)]
    app = [l for l in lancamentos if l.get("banco") == "Santander" and isinstance(l.get("data"), dt.date)
           and (l["data"].year, l["data"].month) == (ano, mes)]
    ids_ext, ids_app = {l["id"] for l in ext}, {l["id"] for l in app}
    falta = [l for l in ext if l["id"] not in ids_app]
    sobra = [{"id": l["id"], "data": l["data"].isoformat(), "descricao": l.get("descricao", ""), "valor": l["valor"],
              "origem": str(l.get("origem") or "")} for l in app if l["id"] not in ids_ext]
    # O débito da fatura do cartão vira, no app, os itens da fatura (mesma data, mesma soma).
    from .fatura import DEBITO
    faturas = []
    for f in [x for x in falta if DEBITO.search(x["descricao"])]:
        mesmo_dia = [s for s in sobra if s["data"] == f["data"]]
        itens = [s for s in mesmo_dia if s["origem"].startswith("Fatura do cart")] or mesmo_dia
        if itens and abs(sum(s["valor"] for s in itens) - f["valor"]) <= 0.05:
            faturas.append({"data": f["data"], "valor": f["valor"], "itens": len(itens)})
            falta.remove(f)
            ids = {s["id"] for s in itens}
            sobra = [s for s in sobra if s["id"] not in ids]
    lado = lambda ls: {"quantidade": len(ls), "total": round(sum(l["valor"] for l in ls), 2)}
    return {"extrato": lado(ext), "app": lado(app), "faltam_no_app": falta, "so_no_app": sobra, "faturas": faturas,
            "bate": not falta and not sobra}


def ler(tipo: str, arquivos: list[tuple[str, bytes]], cfg: dict) -> dict:
    t = TIPOS.get(tipo)
    if not t:
        raise ErroCentral("Relatório desconhecido.")
    if not arquivos:
        raise ErroCentral("Escolha o arquivo.")
    if len(arquivos) > 1 and not t.multiplo:
        raise ErroCentral(f"{t.titulo}: envie um arquivo só.")
    for nome, _ in arquivos:
        if Path(nome).suffix.lower() not in t.ext:
            raise ErroCentral(f"{nome}: {t.titulo} aceita {', '.join(t.ext)}.")
    if tipo == "santander":
        try:
            return ler_santander(arquivos)
        except ErroCentral:
            raise
        except Exception as e:  # noqa: BLE001
            raise ErroCentral(f"Não consegui ler o extrato do Santander ({e}).") from e
    if tipo == "fichas":
        fichas = [ler_ficha(c, n, cfg) for n, c in arquivos]
        nums = [f["ficha"] for f in fichas]
        if len(set(nums)) != len(nums):
            raise ErroCentral("Há duas fichas com o mesmo número.")
        return {"fichas": fichas}
    nome, conteudo = arquivos[0]
    try:
        if tipo in CURVAS:
            return ler_curva(conteudo, nome, cfg)
        leitor = {"cfop": ler_cfop, "rede": ler_rede, "cielo": ler_cielo}.get(tipo)
        return leitor(conteudo, nome, cfg) if leitor else {"arquivos": len(arquivos)}
    except ErroCentral:
        raise
    except Exception as e:  # noqa: BLE001 — arquivo que não é planilha, aba ausente…
        raise ErroCentral(f"{nome}: não consegui ler como {t.titulo} ({e}).") from e


# ---------------------------------------------------------------- arquivamento

def pasta_mes(raiz: Path, ano: int, mes: int, *, criar: bool = True) -> Path:
    """A pasta do mês que já existe (`NN. qualquer nome`) ou `NN. Mês` nova."""
    base = Path(raiz) / str(ano)
    if base.exists():
        for d in sorted(base.iterdir()):
            if d.is_dir() and re.match(rf"^{mes:02d}\.", d.name):
                return d
    p = base / f"{mes:02d}. {MESES[mes - 1]}"
    if criar:
        p.mkdir(parents=True, exist_ok=True)
    return p


def _arq_registro(pasta: Path) -> Path:
    return pasta / ".central" / "registro.json"


def registro(raiz: Path, ano: int, mes: int) -> dict:
    p = _arq_registro(pasta_mes(raiz, ano, mes, criar=False))
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _nomes(tipo: Tipo, arquivos, resumo, ano, mes) -> list[str]:
    sufixo = f"{MESES[mes - 1]} {ano}"
    if tipo.id == "fichas":
        return [f"Ficha {f['ficha']:02d} - {sufixo}.pdf" for f in resumo["fichas"]]
    if tipo.id == "santander":   # partes na ordem do nome original; o conteúdo é gravado sem mudança
        ordem = sorted(range(len(arquivos)), key=lambda i: _natural(arquivos[i][0]))
        nomes = [""] * len(arquivos)
        for n, i in enumerate(ordem, 1):
            nomes[i] = f"{tipo.nome} {n} - {sufixo}{Path(arquivos[i][0]).suffix.lower()}"
        return nomes
    if tipo.multiplo:   # Cora: OFX, CSV e PDF — um de cada extensão (repetidos ganham número)
        vistos, saida = {}, []
        for n, _ in arquivos:
            ext = Path(n).suffix.lower()
            vistos[ext] = vistos.get(ext, 0) + 1
            saida.append(f"{tipo.nome} - {sufixo}{'' if vistos[ext] == 1 else f' ({vistos[ext]})'}{ext}")
        return saida
    return [f"{tipo.nome} - {sufixo}{Path(arquivos[0][0]).suffix.lower()}"]


def arquivar(raiz: Path, ano: int, mes: int, tipo_id: str, arquivos: list[tuple[str, bytes]], resumo: dict, *,
             usuario: str) -> list[str]:
    """Grava os arquivos com o nome padrão. O que já estava lá para este relatório vai para `.anteriores` (nada é apagado)."""
    tipo = TIPOS[tipo_id]
    pasta = pasta_mes(raiz, ano, mes)
    destino = pasta / tipo.subpasta
    destino.mkdir(parents=True, exist_ok=True)
    reg = registro(raiz, ano, mes)
    agora = dt.datetime.now()
    antigos = [Path(p) for p in (reg.get(tipo_id) or {}).get("arquivos", [])]
    nomes = _nomes(tipo, arquivos, resumo, ano, mes)
    antigos += [destino / n for n in nomes]
    anteriores = pasta / ".anteriores"
    for a in dict.fromkeys(antigos):
        if a.exists():
            anteriores.mkdir(exist_ok=True)
            shutil.move(str(a), str(anteriores / f"{a.stem} ({agora:%Y-%m-%d %H%M%S}){a.suffix}"))
    gravados = []
    for n, (_, conteudo) in zip(nomes, arquivos):
        tmp = destino / f"~{n}"
        tmp.write_bytes(conteudo)
        os.replace(tmp, destino / n)
        gravados.append(str(destino / n))
    reg[tipo_id] = {"arquivos": gravados, "importado_em": agora.isoformat(timespec="seconds"), "usuario": usuario,
                    "originais": [n for n, _ in arquivos], "resumo": resumo}
    arq = _arq_registro(pasta)
    arq.parent.mkdir(exist_ok=True)
    tmp = arq.with_suffix(".tmp")
    tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, arq)
    return gravados


def anotar(raiz: Path, ano: int, mes: int, chave_: str, valor) -> None:
    """Guarda uma anotação no registro do mês (ex.: "_setores": resultado do Desempenho por setor)."""
    pasta = pasta_mes(raiz, ano, mes)
    reg = registro(raiz, ano, mes)
    reg[chave_] = valor
    arq = _arq_registro(pasta)
    arq.parent.mkdir(exist_ok=True)
    tmp = arq.with_suffix(".tmp")
    tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, arq)


# ---------------------------------------------------------------- propostas

def propostas(reg: dict, cfg: dict) -> list[dict]:
    """Valores propostos para a DRE Manual (sinal da DRE: receita +, custo/despesa −)."""
    saida = []

    def p(conta, valor, origem):
        saida.append({"conta": conta, "valor": round(valor, 2), "origem": origem})
    r = lambda t: (reg.get(t) or {}).get("resumo") or {}
    if "venda" in r("curva_geral"):
        p("FATURAMENTO - VENDAS REALIZADAS", r("curva_geral")["venda"], "Curva ABC Geral — venda total")
    if "total" in r("cfop"):
        p("CUSTO DO PRODUTO VENDIDO (FORNECEDOR)", -r("cfop")["total"],
          f"Entrada por CFOP — {', '.join(r('cfop').get('cfops_revenda', CFOPS_REVENDA))}")
    if "tarifa" in r("rede"):
        p("TARIFAS DE MÁQUININHAS REDE", -r("rede")["tarifa"], "Extrato Rede — MDR descontado")
    if "tarifa" in r("cielo"):
        p("TARIFAS DE MÁQUININHAS CIELO", -r("cielo")["tarifa"], "Extrato Cielo — Taxa/tarifa")
    n = int(cfg.get("central_ficha_copa") or FICHA_COPA)
    ficha = next((f for f in r("fichas").get("fichas", []) if f["ficha"] == n), None)
    if ficha:
        p("COPA E COZINHA", -ficha["baixadas"], f"Ficha {n:02d} — baixadas")
    return saida


def faltando(reg: dict) -> list[str]:
    return [t for t in OBRIGATORIOS if t not in reg]
