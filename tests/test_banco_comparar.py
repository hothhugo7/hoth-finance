import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.banco.cenarios import comparar_historico, comparar_importado  # noqa: E402

H = ["2026-11-27 10:00", "Importação", "extrato", 3, "a.ofx", "bkp"]


def test_historico_confere_linhas():
    assert comparar_historico([H], [[*H[:3], 3, "b", "c"]], (0, 0)) == []
    assert comparar_historico([H], [[*H[:3], 4, "b", "c"]], (0, 0))


def test_historico_conta_linhas_a_mais():
    assert comparar_historico([H, H], [H], (0, 0))


def test_importado_pelo_dia_e_tamanho():
    d1, d2 = dt.datetime(2026, 11, 27, 9), dt.datetime(2026, 11, 27, 15)
    assert comparar_importado([{"id": 1, "importado_em": d1}], [{"id": 1, "importado_em": d2}]) == []
    assert comparar_importado([{"id": 1, "importado_em": d1}], [{"id": 1, "importado_em": dt.datetime(2026, 11, 26)}])
    assert comparar_importado([{"id": 1, "importado_em": None}], [])
