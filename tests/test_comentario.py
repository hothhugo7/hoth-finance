import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.web.api import detalhe_comentario  # noqa: E402

L = {"id": "X", "banco": "Santander", "data": dt.date(2026, 10, 16), "descricao": "HIGI SIM", "observacao": ""}


def test_detalhe_comentario_mostra_antes_e_depois():
    d = detalhe_comentario(L, "limpeza do açougue")
    assert "HIGI SIM" in d and '(vazio) → "limpeza do açougue"' in d
    assert '"a" → (vazio)' in detalhe_comentario({**L, "observacao": "a"}, "")
