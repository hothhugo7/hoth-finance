"""Partes do capturador de prints que não precisam do navegador: o protocolo WebSocket mínimo, as imagens e as telas."""
import io
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

RAIZ = Path(__file__).resolve().parent.parent

from capturar_prints import caminho_local, mascarar_caminho, TELAS, ler_quadro, quadro, salvar_variantes, tela_com_erro  # noqa: E402


def _png(largura: int, altura: int) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (largura, altura), (7, 8, 10)).save(b, "PNG")
    return b.getvalue()


def test_quadro_ida_e_volta():
    dados = quadro('{"id":1}')
    assert dados[0] == 0x81 and dados[1] & 0x80            # texto, final, mascarado (cliente sempre mascara)
    assert len(dados) == 2 + 4 + 8
    # o servidor responde sem máscara: o leitor decodifica e diz quantos bytes usou
    assert ler_quadro(b"\x81\x08" + b'{"id":1}') == ('{"id":1}', 10)


def test_quadro_grande_usa_tamanho_estendido():
    texto = "x" * 70000
    dados = quadro(texto)
    assert dados[1] & 0x7F == 127
    servidor = b"\x81\x7f" + len(texto).to_bytes(8, "big") + texto.encode()
    assert ler_quadro(servidor) == (texto, len(servidor))
    assert ler_quadro(servidor[:-1]) is None                 # quadro incompleto: espera mais bytes


def test_variantes(tmp_path):
    arqs = salvar_variantes(_png(2000, 1250), "dre", tmp_path)
    assert [a.name for a in arqs] == ["dre-960.webp", "dre-1920.webp"]
    assert Image.open(arqs[0]).size == (960, 600) and Image.open(arqs[1]).size == (1920, 1200)


def test_tela_com_erro():
    assert tela_com_erro('<div class="aviso aviso-erro">Falha ao carregar</div>')
    assert tela_com_erro('<p class="central-erro">Não consegui abrir a pasta</p>')
    assert not tela_com_erro('<main class="conteudo"><div class="aviso aviso-ok">ok</div></main>')
    assert not tela_com_erro('<p class="entrada-erro" role="alert"></p>')      # o lugar do erro existe, mas vazio
    assert tela_com_erro('<p class="entrada-erro" role="alert">Senha incorreta</p>')


def test_telas_cobrem_os_nomes():
    assert [t.nome for t in TELAS] == [
        "entrada", "painel", "visao-executiva", "visao-executiva-claro", "kpis", "orcado", "setores", "orcamento",
        "dre-manual", "dre", "dfc", "central", "pagar", "malote", "historico", "usuarios", "importar",
        "evolucao", "despesas", "caixa", "forecast"]
    assert all(t.rota.startswith("#/") for t in TELAS)


def test_caminho_da_demo_vira_pasta_de_rede():
    texto = r"C:\Users\Fulano\Projetos\hoth-finance\Demo\Fechamento Financeiro\2026\11. Novembro"
    assert mascarar_caminho(texto) == r"\\servidor\financeiro\2026\11. Novembro"
    assert mascarar_caminho("Dados\\Extratos") == "Dados\\Extratos"


def test_caminho_local_na_tela_e_barrado():
    assert caminho_local(r"Pasta: C:\Users\Fulano\Documentos")
    assert caminho_local(r"D:\Users\x")
    assert not caminho_local(r"\\servidor\financeiro\2026") and not caminho_local("O arquivo fica na pasta Dados\\Extratos")


def test_telas_sem_marca_de_erro_esperam_um_dado_proprio():
    """Contas a Pagar e Usuários mostram o erro num cartão comum, e a central vazia não tem erro: só o dado prova a tela."""
    seletores = {t.nome: t.seletor for t in TELAS}
    assert seletores["pagar"] == ".cp-hoje .cp-lista li"
    assert seletores["usuarios"] == ".tabela-usuarios tbody tr"
    assert seletores["central"] == ".central-meta"


def test_rotas_todas_cobrem_as_paginas():
    from capturar_prints import ROTAS_TODAS, SEM_ROTA
    paginas = {p.stem for p in (RAIZ / "frontend" / "src" / "pages").glob("*.tsx")}
    nomes = {t.nome for t in ROTAS_TODAS}
    assert paginas <= nomes | set(SEM_ROTA)
    assert set(SEM_ROTA) <= paginas and not (nomes & set(SEM_ROTA))
    assert all(motivo.strip() for motivo in SEM_ROTA.values())
    assert len({t.rota for t in ROTAS_TODAS}) == len(ROTAS_TODAS)          # cada tela uma vez só


def test_kpis_novos_esperam_dado():
    from capturar_prints import TELAS
    por_nome = {t.nome: t for t in TELAS}
    for nome in ("evolucao", "despesas", "caixa", "forecast"):
        assert por_nome[nome].rota == f"#/kpis/{nome}"
        assert por_nome[nome].seletor != "main.conteudo"


def test_iguais(tmp_path):
    from PIL import Image
    from capturar_prints import iguais
    a, b, c = tmp_path / "a.png", tmp_path / "b.png", tmp_path / "c.png"
    Image.new("RGB", (4, 3), "#123456").save(a)
    Image.new("RGB", (4, 3), "#123456").save(b)
    img = Image.new("RGB", (4, 3), "#123456"); img.putpixel((2, 1), (0, 0, 0)); img.save(c)
    assert iguais(a, b)
    assert not iguais(a, c)
    Image.new("RGB", (4, 4), "#123456").save(c)
    assert not iguais(a, c)                                                    # tamanho diferente


def test_tamanhos():
    from capturar_prints import TAMANHOS
    assert TAMANHOS["celular"][:2] == (375, 812)
    assert TAMANHOS["tablet"][:2] == (768, 1024)
    assert TAMANHOS["computador"][:2] == (1600, 1000)
    assert [TAMANHOS[t][3] for t in ("computador", "tablet", "celular")] == [False, True, True]


def test_raiz_da_demo_vira_pasta_de_rede():
    texto = r"Planilha: C:\Users\Fulano\Projetos\hoth-finance\Demo\Hoth - Fluxo de Caixa Projetado 2026.xlsx"
    assert mascarar_caminho(texto) == r"Planilha: \\servidor\financeiro\Hoth - Fluxo de Caixa Projetado 2026.xlsx"
    assert not caminho_local(mascarar_caminho(texto))
    fech = r"C:\Users\Fulano\Projetos\hoth-finance\Demo\Fechamento Financeiro\2026"
    assert mascarar_caminho(fech) == r"\\servidor\financeiro\2026"
