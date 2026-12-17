"""Testes do frontend que rodam no Node (node --test), sem dependência nova."""
import shutil
import subprocess
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "frontend" / "src"


@pytest.mark.skipif(shutil.which("node") is None, reason="sem Node neste computador")
def test_testes_do_frontend_no_node():
    arquivos = sorted(str(p) for p in SRC.rglob("*.test.ts"))
    assert arquivos, "nenhum teste do frontend encontrado"
    r = subprocess.run(["node", "--test", *arquivos], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
