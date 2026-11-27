"""Validação da migração (Plano 1): gerar o banco a partir da planilha e conferir os dois. Só LÊ a planilha."""
import json
import time
from pathlib import Path

from .. import config
from ..importacao import arquivo_regras_fixas
from ..planilha_atual import ler as ler_planilha
from . import ler as ler_banco
from .conferir import conferir
from .importar import hash_arquivo, importar


def caminho_banco() -> Path:
    return config.RAIZ / "Dados" / "validacao" / "Hoth.db"


def regras_da_planilha(planilha: Path) -> dict:
    arq = arquivo_regras_fixas(planilha)
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}


def gerar(planilha: Path, destino: Path | None = None) -> dict:
    destino = destino or caminho_banco()
    t0 = time.perf_counter()
    h = hash_arquivo(planilha)
    cont = ler_planilha(planilha)
    t_planilha = time.perf_counter() - t0
    q = importar(cont, regras_da_planilha(planilha), destino, origem=str(planilha), hash_planilha=h)
    t1 = time.perf_counter()
    ler_banco.ler(destino)
    t_banco = time.perf_counter() - t1
    meta = ler_banco.metadados(destino)
    return {"quantidades": q, "hash_planilha": h, "importado_em": meta.get("importado_em"), "caminho": str(destino),
            "segundos_leitura_planilha": round(t_planilha, 2), "segundos_leitura_banco": round(t_banco, 2)}


def conferir_arquivos(planilha: Path, banco: Path | None = None) -> dict:
    banco = banco or caminho_banco()
    if not Path(banco).exists():
        return {"ok": False, "aviso": "O banco ainda não foi gerado. Use \"Gerar banco a partir da planilha\".", "itens": []}
    meta = ler_banco.metadados(banco)
    if hash_arquivo(planilha) != meta.get("hash_planilha"):
        return {"ok": False, "aviso": "A planilha mudou depois da importação. Gere o banco de novo antes de conferir.", "itens": []}
    cont_b, regras_b = ler_banco.ler(banco)
    r = conferir(ler_planilha(planilha), regras_da_planilha(planilha), cont_b, regras_b)
    return {**r, "importado_em": meta.get("importado_em"), "hash_planilha": meta.get("hash_planilha")}
