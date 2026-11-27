import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth import fonte  # noqa: E402
from hoth.banco.importar import importar  # noqa: E402
from hoth.banco.ler import ler  # noqa: E402
from hoth.gravacao import PlanilhaEmUso  # noqa: E402
from test_banco_importar import REGRAS, _fixture  # noqa: E402


def _cfg(tmp_path, monkeypatch, **extra):
    arq = tmp_path / "hoth.json"
    arq.write_text(json.dumps({"planilha": str(tmp_path / "p.xlsx"), "pasta_bkp": str(tmp_path / "BKP"), **extra}), encoding="utf-8")
    monkeypatch.setenv("HOTH_CONFIG", str(arq))


def test_fonte_padrao_e_planilha(tmp_path, monkeypatch):
    _cfg(tmp_path, monkeypatch)
    assert isinstance(fonte.fonte(), PlanilhaEmUso)
    assert fonte.caminhos()["banco"] == tmp_path / "Hoth.db"


def test_fonte_banco_le_o_mesmo_conteudo(tmp_path, monkeypatch):
    importar(_fixture(), REGRAS, tmp_path / "Hoth.db", origem="t", hash_planilha="x")
    _cfg(tmp_path, monkeypatch, fonte="banco")
    f = fonte.fonte()
    assert fonte.e_banco(f) and f.espelho == tmp_path / "Hoth.bkp.db"
    assert fonte.ler_conteudo().lancamentos == ler(tmp_path / "Hoth.db")[0].lancamentos
    assert fonte.regras_fixas() == {"00487": "DAS"}
    fonte.salvar_regra("00999", "FORN Z", "DAS")
    assert fonte.regras_fixas_brutas()["00999"] == {"fornecedor": "FORN Z", "conta": "DAS"}
