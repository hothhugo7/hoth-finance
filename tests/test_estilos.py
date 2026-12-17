"""Regras de CSS que não aparecem num teste de tela, mas quebram o app quando esquecidas."""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "frontend" / "src"

# Animações de entrada de blocos que podem conter algo fixo (gaveta de detalhe, fundo escuro, diálogos).
ENTRADAS = {"surge", "aparece", "numero-surge", "entrada-surge", "modal-entra", "gaveta-entra", "gaveta-fundo", "vitrine-entra"}


def _animacoes(css: str):
    for seletor, corpo in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        for valor in re.findall(r"(?:^|;)\s*animation\s*:\s*([^;]+)", corpo):
            nomes = set(re.findall(r"[a-z][a-z-]*", valor)) & ENTRADAS
            if nomes:
                yield seletor.strip(), valor.strip()


def test_entradas_nao_ficam_presas_no_fim():
    """Com `both`/`forwards` a animação continua "valendo" depois de acabar, e o navegador trata o bloco como se
    tivesse transform: tudo que é `position: fixed` lá dentro (a gaveta da DRE) passa a se medir pelo bloco, não
    pela tela — a gaveta fica com a altura da página, começa fora da tela e vai para baixo do painel da demonstração.
    O quadro final das entradas é o estado normal do elemento, então `backwards` desenha igual."""
    achadas, presas = 0, []
    for arquivo in (SRC / "styles.css", SRC / "movel.css", SRC / "vitrine" / "vitrine.css"):
        for seletor, valor in _animacoes(arquivo.read_text(encoding="utf-8")):
            achadas += 1
            if re.search(r"\b(both|forwards)\b", valor):
                presas.append(f"{arquivo.name}: {seletor} {{ animation: {valor} }}")
    assert achadas >= 10, "o teste não achou as animações de entrada"
    assert not presas, "animações de entrada presas no fim:\n" + "\n".join(presas)


def test_telas_de_tabela_larga_usam_a_largura_toda():
    """DRE, DFC e Controladoria (DRE Manual, orçamento) têm a tabela mês a mês. Com o limite de 1480 px da página,
    nem num monitor Full HD os meses cabiam: ficavam atrás do Total, e o print saía com coluna pela metade."""
    css = (SRC / "styles.css").read_text(encoding="utf-8")
    assert re.search(r"\.pagina\.pagina-larga\s*\{[^}]*max-width:\s*none", css), "falta .pagina.pagina-larga sem limite"
    for arquivo in ("DreGerencial.tsx", "Dfc.tsx", "Planejamento.tsx"):
        assert 'className="pagina pagina-larga' in (SRC / "pages" / arquivo).read_text(encoding="utf-8"), arquivo
