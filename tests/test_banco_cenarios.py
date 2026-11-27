import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.banco.cenarios import comparar  # noqa: E402
from hoth.banco.gravar import BancoEmUso  # noqa: E402
from hoth.banco.importar import importar  # noqa: E402
from test_banco_importar import REGRAS, _fixture  # noqa: E402


def _par(tmp_path):
    for n in ("a", "b"):
        importar(_fixture(), REGRAS, tmp_path / f"{n}.db", origem="t", hash_planilha="x")
    return BancoEmUso(tmp_path / "a.db"), BancoEmUso(tmp_path / "b.db")


def test_mesma_operacao_dos_dois_lados_da_ok(tmp_path):
    a, b = _par(tmp_path)
    for f in (a, b):
        f.reclassificar(["L0"], "", "x")
    assert comparar(a, b, (1, 1))["ok"]


def test_cenario_falha_e_relatada(tmp_path):
    a, b = _par(tmp_path)
    a.reclassificar(["L0"], "", "x")
    b.reclassificar(["L1"], "", "x")          # o "outro lado" fez diferente
    r = comparar(a, b, (1, 1))
    assert not r["ok"] and any("L0" in d or "L1" in d or "linha" in d for d in r["diferencas"])


def test_conferir_historico_de_um_cenario(tmp_path):
    from hoth.banco.cenarios import conferir_historico, ultimo_historico
    a, _ = _par(tmp_path)
    ini = ultimo_historico(a.caminho)
    a.reclassificar(["L0"], "", "x")
    assert conferir_historico(a.caminho, ini, ("lancamento",)) == []
    assert conferir_historico(a.caminho, ini, ("orcamento",))                     # tabela errada ⇒ diferença
    assert conferir_historico(a.caminho, ultimo_historico(a.caminho), ("lancamento",))   # nada novo ⇒ diferença


def test_historico_protegido(tmp_path):
    from hoth.banco.cenarios import historico_protegido
    a, _ = _par(tmp_path)
    a.reclassificar(["L0"], "", "x")
    assert historico_protegido(a.caminho) == []


def test_consulta_bloqueada_num_banco(tmp_path, monkeypatch):
    from hoth.banco.cenarios import consulta_bloqueada
    importar(_fixture(), REGRAS, tmp_path / "Hoth.db", origem="t", hash_planilha="x")
    difs = consulta_bloqueada(tmp_path / "Hoth.db", tmp_path / "p.xlsx")
    assert difs == []
