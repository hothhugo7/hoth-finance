"""Caminhos do Hoth. Valores padrão podem ser trocados em `hoth.json` na raiz do projeto."""
import json
import os
import sys
from pathlib import Path

# No pacote (PyInstaller) a raiz é a pasta do executável; no código-fonte, a pasta do projeto.
RAIZ = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent

PADRAO = {
    "planilha": str(RAIZ / "Planilha" / "Hoth - Fechamento Financeiro Exemplo 2026.xlsx"),
    "pasta_bkp": str(RAIZ / "BKP"),
    "manter_backups": 60,
    "pasta_comprovantes": r"\\servidor\financeiro\Comprovantes",
    "pasta_faturas": r"\\servidor\financeiro\faturas",
    "pasta_fechamento": r"\\servidor\financeiro",   # central de relatórios: <ano>\NN. Mês\…
}


def carregar() -> dict:
    """Padrão < `hoth.padrao.json` (vai no pacote: pasta e senha das faturas) < `hoth.json` (deste computador)."""
    cfg = dict(PADRAO)
    for arquivo in (RAIZ / "hoth.padrao.json", Path(os.environ.get("HOTH_CONFIG", RAIZ / "hoth.json"))):
        if arquivo.exists():   # HOTH_CONFIG: usado nos testes
            cfg.update(json.loads(arquivo.read_text(encoding="utf-8")))
    return cfg


def arquivo_local() -> Path:
    return Path(os.environ.get("HOTH_CONFIG", RAIZ / "hoth.json"))


def salvar(mudancas: dict) -> Path:
    """Grava `mudancas` no hoth.json deste computador, mantendo o resto do arquivo (troca segura: temporário + replace)."""
    arq = arquivo_local()
    atual = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
    atual.update(mudancas)
    tmp = arq.with_name(arq.name + ".tmp")
    try:
        tmp.write_text(json.dumps(atual, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, arq)
    finally:
        tmp.unlink(missing_ok=True)
    return arq
