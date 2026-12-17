"""Malote: número seguido de "dias"/"boletos" escrito à mão vira "1 dias" quando é 1; a tela usa `contagem`."""
import re
from pathlib import Path

MALOTE = Path(__file__).resolve().parent.parent / "frontend" / "src" / "pages" / "Malote.tsx"


def test_malote_nao_escreve_plural_fixo_depois_de_numero():
    fixos = [l.strip() for l in MALOTE.read_text(encoding="utf-8").splitlines()
             if re.search(r"\{[^{}]+\}\s+(dias|boletos)\b", l)]
    assert not fixos, "use contagem(n, singular, plural):\n" + "\n".join(fixos)
