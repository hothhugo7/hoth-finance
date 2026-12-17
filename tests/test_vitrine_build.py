"""O modo demonstração (build `vitrine`) existe só no build dele: a versão instalada não leva nada da demonstração."""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
FRONT = RAIZ / "frontend"
MARCADOR = "somente leitura — no app instalado"
NPM = shutil.which("npm")

pytestmark = pytest.mark.skipif(NPM is None or not (FRONT / "node_modules").exists(),
                                reason="sem Node/npm ou sem node_modules")


def _npm(script: str, **env: str) -> None:
    r = subprocess.run([NPM, "run", script], cwd=FRONT, capture_output=True, text=True, encoding="utf-8",
                       env={**os.environ, **env})
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]


def _js(pasta: Path) -> list[str]:
    arquivos = sorted((pasta / "assets").glob("*.js"))
    assert arquivos, f"sem .js em {pasta}"
    return [a.read_text(encoding="utf-8") for a in arquivos]


def test_build_de_producao_sem_vitrine():
    _npm("build")
    estatico = RAIZ / "hoth" / "web" / "static"
    assert not any(MARCADOR in js for js in _js(estatico))
    assert "/api/preferencias" in (estatico / "index.html").read_text(encoding="utf-8")   # o tema vem do servidor


def test_build_vitrine_relativo_e_com_regras(tmp_path):
    saida = tmp_path / "app"
    _npm("build:vitrine", HOTH_VITRINE_SAIDA=str(saida))
    html = (saida / "index.html").read_text(encoding="utf-8")
    assert re.findall(r'(?:src|href)="/', html) == []
    assert "/api/" not in html                                  # o tema vem do navegador, não do servidor
    assert any(MARCADOR in js for js in _js(saida))
