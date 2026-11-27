import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def _dados_temporarios(tmp_path, monkeypatch):
    """Nenhum teste grava na pasta Dados de verdade (último usuário, preferências…)."""
    from hoth.web import api
    monkeypatch.setattr(api, "DADOS", tmp_path / "Dados-teste")
