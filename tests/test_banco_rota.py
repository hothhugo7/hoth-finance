import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.banco import validacao  # noqa: E402
from hoth.banco.importar import importar  # noqa: E402
from test_banco_importar import REGRAS, _fixture  # noqa: E402


def test_conferencia_avisa_planilha_mudada(tmp_path, monkeypatch):
    planilha = tmp_path / "planilha.xlsx"
    planilha.write_bytes(b"versao nova")                 # o hash não bate com o guardado na importação
    importar(_fixture(), REGRAS, tmp_path / "h.db", origem=str(planilha), hash_planilha="hash-antigo")
    chamou = []
    monkeypatch.setattr(validacao, "conferir", lambda *a: chamou.append(1))
    r = validacao.conferir_arquivos(planilha, tmp_path / "h.db")
    assert r["ok"] is False and "mudou" in r["aviso"] and not chamou
