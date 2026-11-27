import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.dre import assinatura_dre_manual, diff_dre_manual  # noqa: E402

ATUAL = {("06.15", 9): 102.0, ("06.15", 10): None}


def test_diff_dre_manual_so_o_que_mudou():
    assert diff_dre_manual(ATUAL, [{"codigo": "06.15", "mes": 9, "valor": 102.0}]) == []
    d = diff_dre_manual(ATUAL, [{"codigo": "06.15", "mes": 9, "valor": 0.0}, {"codigo": "06.15", "mes": 10, "valor": 50.0}])
    assert d == [{"codigo": "06.15", "mes": 9, "valor": 0.0, "antes": 102.0},
                 {"codigo": "06.15", "mes": 10, "valor": 50.0, "antes": None}]


def test_assinatura_muda_quando_valor_muda():
    a = [{"ano": 2026, "mes": 9, "conta": "ACIL", "valor": 102.0}]
    b = [{"ano": 2026, "mes": 9, "conta": "ACIL", "valor": 0.0}]
    assert assinatura_dre_manual(a) == assinatura_dre_manual(list(a)) != assinatura_dre_manual(b)


def test_codigo_da_celula_numerica_bate_com_o_texto():
    from hoth.gravacao import codigo_celula
    assert codigo_celula(301.0) == "301" and codigo_celula("06.15 ") == "06.15" and codigo_celula(None) == ""


def test_mes_fora_de_1_a_12_e_recusado():
    import pytest
    from pydantic import ValidationError
    from hoth.web.api import AlteracaoManual
    with pytest.raises(ValidationError):
        AlteracaoManual(codigo="01.03", mes=0, valor=1)
    with pytest.raises(ValidationError):
        AlteracaoManual(codigo="01.03", mes=13, valor=1)
