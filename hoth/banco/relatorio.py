"""Relatório de validação da migração (critério de aprovação da troca).

Roda, numa pasta de trabalho própria e só com cópias: a importação + conferência planilha × banco (dados, regras e
indicadores dos 12 meses) e os cenários comparados. A planilha só é lida; o hash dela é tirado antes e depois e tem de
ser igual. O resultado fica arquivado em `validacao AAAA-MM-DD HHMM.json` (um por execução).
"""
import datetime as dt
import json
import re
from pathlib import Path

from .importar import hash_arquivo


def _agora() -> str:
    return dt.datetime.now().replace(microsecond=0).isoformat()


def _conferir_padrao(planilha: Path, trabalho: Path) -> dict:
    from .validacao import conferir_arquivos, gerar
    banco = trabalho / "conferencia" / "Hoth.db"
    gerar(planilha, banco)
    return conferir_arquivos(planilha, banco)


def _cenarios_padrao(planilha: Path, trabalho: Path) -> list:
    from .cenarios import rodar
    return rodar(planilha, trabalho / "cenarios", progresso=lambda m: None)


def gerar_relatorio(planilha, pasta_trabalho, pasta_relatorios, *, conferir=_conferir_padrao,
                    cenarios=_cenarios_padrao) -> dict:
    planilha, trabalho, pasta = Path(planilha), Path(pasta_trabalho), Path(pasta_relatorios)
    trabalho.mkdir(parents=True, exist_ok=True)
    quando = _agora()
    h0 = hash_arquivo(planilha)
    conf = conferir(planilha, trabalho)
    cen = cenarios(planilha, trabalho)
    h1 = hash_arquivo(planilha)
    itens = conf.get("itens") or []
    ok_conf = bool(itens) and all(i["ok"] for i in itens) and not conf.get("aviso")
    ok_cen = bool(cen) and all(c["ok"] for c in cen)
    r = {"quando": quando, "planilha": str(planilha), "hash_planilha": h0, "hash_igual_depois": h0 == h1,
         "conferencia": {"itens": itens, "aviso": conf.get("aviso")}, "cenarios": cen,
         "ok": ok_conf and ok_cen and h0 == h1}
    pasta.mkdir(parents=True, exist_ok=True)
    nome = f"validacao {quando[:10]} {quando[11:13]}{quando[14:16]}{quando[17:19]}.json"
    (pasta / nome).write_text(json.dumps(r, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return {**r, "arquivo": nome}


def _seguro(nome: str) -> str:
    if not re.fullmatch(r"validacao [0-9 -]+\.json", nome or ""):
        raise ValueError("Relatório inválido.")
    return nome


def listar_relatorios(pasta) -> list[dict]:
    pasta = Path(pasta)
    saida = []
    for f in pasta.glob("validacao *.json") if pasta.exists() else []:
        try:
            r = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        itens, cen = r["conferencia"]["itens"], r["cenarios"]
        saida.append({"arquivo": f.name, "quando": r["quando"], "ok": r["ok"], "planilha": r["planilha"],
                      "hash_planilha": r["hash_planilha"],
                      "conferencia": f"{sum(i['ok'] for i in itens)}/{len(itens)}",
                      "cenarios": f"{sum(c['ok'] for c in cen)}/{len(cen)}"})
    return sorted(saida, key=lambda x: x["quando"], reverse=True)


def ler_relatorio(pasta, nome: str) -> dict:
    f = Path(pasta) / _seguro(nome)
    return {**json.loads(f.read_text(encoding="utf-8")), "arquivo": f.name}
