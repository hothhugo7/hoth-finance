import datetime as dt
import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.banco import esquema  # noqa: E402
from hoth.banco.gravar import BancoEmUso, codigo_e_grupo, normalizar  # noqa: E402
from hoth.banco.importar import importar  # noqa: E402
from hoth.banco.ler import ler  # noqa: E402
from hoth.estrutura import Conta, Estrutura, Grupo  # noqa: E402
from hoth.gravacao import PlanilhaOcupada  # noqa: E402
from test_banco_importar import REGRAS, _fixture  # noqa: E402


def _banco(tmp_path):
    importar(_fixture(), REGRAS, tmp_path / "Hoth.db", origem="teste", hash_planilha="abc")
    return BancoEmUso(tmp_path / "Hoth.db", tmp_path / "Hoth.bkp.db")


def test_trava_bloqueia_segunda_instancia(tmp_path):
    a = _banco(tmp_path)
    b = BancoEmUso(tmp_path / "Hoth.db", tmp_path / "Hoth.bkp.db")
    a.travar()
    with pytest.raises(PlanilhaOcupada, match="Em uso"):
        b.verificar_livre()
    a.destravar()
    b.verificar_livre()


def test_trava_vencida_libera(tmp_path):
    a = _banco(tmp_path)
    (tmp_path / "Hoth.db.trava").write_text(json.dumps({"maquina": "OUTRA", "usuario": "x", "pid": 1,
                                                         "desde": (dt.datetime.now() - dt.timedelta(minutes=3)).isoformat()}))
    a.verificar_livre()


def test_falha_no_meio_nao_altera(tmp_path):
    a = _banco(tmp_path)
    a.backup("inicio")
    antes = (tmp_path / "Hoth.bkp.db").read_bytes()
    n = len(ler(tmp_path / "Hoth.db")[0].lancamentos)
    with pytest.raises(RuntimeError):
        with a._gravando("Teste", "x", 1, "") as con:
            con.execute("delete from lancamento")
            raise RuntimeError("falhou no meio")
    assert len(ler(tmp_path / "Hoth.db")[0].lancamentos) == n
    assert (tmp_path / "Hoth.bkp.db").read_bytes() == antes


def test_gravacao_grava_auditoria_e_espelho(tmp_path):
    a = _banco(tmp_path)
    with a._gravando("Teste", "detalhe do teste", 0, "arq") as con:
        con.execute("update empresa set meses_fechados = 3")
    c, _ = ler(tmp_path / "Hoth.db")
    assert c.meses_fechados == 3 and c.auditoria[-1][1:5] == ["Teste", "detalhe do teste", 0, "arq"]
    assert ler(tmp_path / "Hoth.bkp.db")[0].meses_fechados == 3


def test_codigo_e_grupo_como_a_planilha():
    est = Estrutura([Grupo("03", "CPV - CUSTO DO PRODUTO VENDIDO ( - )", "Saída", True, True)],
                    [Conta("03.01", "FORNECEDOR EM GERAL", "03")], [])
    assert codigo_e_grupo(est, "FORNECEDOR EM GERAL") == ("03.01", "CPV - CUSTO DO PRODUTO VENDIDO ( - )")
    assert codigo_e_grupo(est, "") == ("", "") and codigo_e_grupo(est, "XYZ") == ("CONTA?", "")


def test_numero_inteiro_fica_inteiro_como_no_excel():
    assert normalizar(-100.0) == -100 and type(normalizar(-100.0)) is int
    assert normalizar(-100.5) == -100.5 and normalizar("x") == "x" and normalizar(None) is None


def test_banco_v1_migra_para_a_atual(tmp_path):
    con = sqlite3.connect(tmp_path / "v1.db")
    con.executescript(esquema.DDL.replace("create table auditoria (", "create table _x ("))
    con.execute("insert into metadados values ('versao_esquema', '1')")
    con.commit()
    esquema.migrar(con)
    assert con.execute("select valor from metadados where chave='versao_esquema'").fetchone()[0] == str(esquema.VERSAO_ESQUEMA)
    assert con.execute("select count(*) from sqlite_master where name='auditoria'").fetchone()[0] == 1


def _novo(i, **k):
    return {"id": i, "banco": "Cora", "data": dt.date(2026, 3, 10), "descricao": "PIX X", "documento": 778899, "valor": -20.0,
            "conta": "DAS", "origem": "Importação Cora", "referencia": "", "observacao": "", **k}


def test_gravar_lancamentos_como_a_planilha(tmp_path):
    a = _banco(tmp_path)
    info = a.gravar_lancamentos([_novo("N1"), _novo("L0")], acao="Importação Cora", detalhe="d", arquivo="x.ofx",
                                saldos=[{"banco": "Cora", "ano": 2026, "mes": 3, "saldo": 1500.0}])
    assert info["gravados"] == 1 and info["duplicados_ignorados"] == 1
    c, _ = ler(tmp_path / "Hoth.db")
    n = next(l for l in c.lancamentos if l["id"] == "N1")
    assert n["valor"] == -20 and type(n["valor"]) is int and n["documento"] == "778899" and n["referencia"] == ""
    assert isinstance(n["importado_em"], dt.datetime) and n["codigo"] == next(x.codigo for x in c.estrutura.contas if x.nome == "DAS")
    assert c.saldos[-1] == {"banco": "Cora", "ano": 2026, "mes": 3, "saldo": 1500}
    assert c.auditoria[-1][1:4] == ["Importação Cora", "d (1 já existiam)", 1]   # como a planilha


def test_substituir_lancamentos(tmp_path):
    a = _banco(tmp_path)
    with pytest.raises(ValueError, match="não encontrado"):
        a.substituir_lancamentos(["NAOEXISTE"], [], acao="Fatura do cartão", detalhe="d")
    info = a.substituir_lancamentos(["L0"], [_novo("F1"), _novo("F2", valor=0)], acao="Fatura do cartão", detalhe="d")
    c, _ = ler(tmp_path / "Hoth.db")
    ids = [l["id"] for l in c.lancamentos]
    assert info["removidos"] == 1 and "L0" not in ids and ids[-2:] == ["F1", "F2"]
    assert c.lancamentos[-1]["valor"] == 0.0 and type(c.lancamentos[-1]["valor"]) is float   # zero volta 0.0, como a planilha


def test_editar_lancamento(tmp_path):
    a = _banco(tmp_path)
    a.editar_lancamento("L1", {"valor": -15.5, "observacao": "limpeza do açougue", "conta": "VENDAS"},
                        origem="Editado no app", acao="Edição de lançamento", detalhe="d")
    l = next(x for x in ler(tmp_path / "Hoth.db")[0].lancamentos if x["id"] == "L1")
    assert l["valor"] == -15.5 and l["observacao"] == "limpeza do açougue" and l["origem"] == "Editado no app" and l["conta"] == "VENDAS"
    a.editar_lancamento("L1", {"observacao": ""}, origem="x", acao="Comentário", detalhe="d")
    assert next(x for x in ler(tmp_path / "Hoth.db")[0].lancamentos if x["id"] == "L1")["observacao"] == ""


def test_editar_id_repetido_e_recusado(tmp_path):
    c = _fixture()
    c.lancamentos[1]["id"] = "L0"
    importar(c, REGRAS, tmp_path / "Hoth.db", origem="t", hash_planilha="x")
    with pytest.raises(ValueError, match="não encontrado"):
        BancoEmUso(tmp_path / "Hoth.db").editar_lancamento("L0", {"observacao": "x"}, origem="o", acao="a", detalhe="d")


def test_reclassificar(tmp_path):
    a = _banco(tmp_path)
    info = a.reclassificar(["L0", "L2"], "", "Reclassificado no app em 27/11/2026")
    c, _ = ler(tmp_path / "Hoth.db")
    l0 = next(x for x in c.lancamentos if x["id"] == "L0")
    assert info["alterados"] == 2 and l0["conta"] == "" and l0["codigo"] == "" and l0["origem"].startswith("Reclassificado")
    assert c.auditoria[-1][1:4] == ["Reclassificação", "2 lançamentos para (sem classificação)", 2]


def test_gravar_ajustes_e_orcamento_reescrevem(tmp_path):
    a = _banco(tmp_path)
    a.gravar_ajustes([{"ano": 2026, "mes": 3, "conta": "DAS", "tipo": "SOMA", "valor": -10.0, "motivo": None}], detalhe="aj")
    a.gravar_orcamento([{"ano": 2026, "mes": 1, "conta": "DAS", "valor": -40.5}], detalhe="orc")
    c, _ = ler(tmp_path / "Hoth.db")
    assert c.ajustes == [{"ano": 2026, "mes": 3, "conta": "DAS", "tipo": "SOMA", "valor": -10, "motivo": ""}]
    assert c.orcamento == [{"ano": 2026, "mes": 1, "conta": "DAS", "valor": -40.5}]
    assert [x[1] for x in c.auditoria[-2:]] == ["Ajustes DRE", "Orçamento"]


def test_gravar_dre_manual(tmp_path):
    a = _banco(tmp_path)
    cod = {c.nome: c.codigo for c in ler(tmp_path / "Hoth.db")[0].estrutura.contas}
    a.gravar_dre_manual([{"codigo": cod["VENDAS"], "mes": 3, "valor": 1234.0}, {"codigo": cod["CPV"], "mes": 1, "valor": None}], detalhe="dm")
    dm = ler(tmp_path / "Hoth.db")[0].dre_manual
    assert {"ano": 2026, "mes": 3, "conta": "VENDAS", "valor": 1234} in dm and not any(d["conta"] == "CPV" and d["mes"] == 1 for d in dm)
    ordem = [(d["conta"], d["mes"]) for d in dm]
    assert ordem == sorted(ordem, key=lambda x: ([c for c in cod].index(x[0]), x[1]))   # conta (ordem do plano) e mês
    with pytest.raises(ValueError, match="não tem linha na aba DRE Manual"):
        a.gravar_dre_manual([{"codigo": cod["DAS"], "mes": 1, "valor": 1.0}], detalhe="x")


def test_definir_meses_fechados(tmp_path):
    a = _banco(tmp_path)
    assert a.definir_meses_fechados(3, acao="Fechamento do mês", detalhe="d")["antes"] == 2
    assert ler(tmp_path / "Hoth.db")[0].meses_fechados == 3
    with pytest.raises(ValueError):
        a.definir_meses_fechados(13, acao="x", detalhe="d")


def test_reconstruir_recalcula_codigo_e_preserva_dados(tmp_path):
    a = _banco(tmp_path)
    c, _ = ler(tmp_path / "Hoth.db")
    das = next(x for x in c.estrutura.contas if x.nome == "DAS")
    das.codigo = "02.99"
    a.reconstruir(c, "Plano de contas", "código do DAS mudou")
    c2, _ = ler(tmp_path / "Hoth.db")
    assert all(l["codigo"] == "02.99" for l in c2.lancamentos if l["conta"] == "DAS")
    assert len(c2.lancamentos) == len(c.lancamentos) and c2.auditoria[-1][1] == "Plano de contas"


def test_restaurar_volta_ao_espelho(tmp_path):
    a = _banco(tmp_path)
    a.definir_meses_fechados(5, acao="Fechamento do mês", detalhe="d")      # espelho = 5
    con = sqlite3.connect(tmp_path / "Hoth.db"); con.execute("update empresa set meses_fechados = 9"); con.commit(); con.close()
    a.restaurar(a.espelho)
    c, _ = ler(tmp_path / "Hoth.db")
    assert c.meses_fechados == 5 and c.auditoria[-1][1] == "Restauração"


def test_regras_fixas_salvar_e_remover(tmp_path):
    a = _banco(tmp_path)
    a.salvar_regra_fixa("00999", "FORNECEDOR Z", "DAS")
    a.salvar_regra_fixa("desc:TARIFA PIX", "TARIFA PIX", "")
    assert a.carregar_regras_fixas() == {"00487": "DAS", "00999": "DAS", "desc:TARIFA PIX": ""}
    r = ler(tmp_path / "Hoth.db")[1]
    assert r["00999"] == {"fornecedor": "FORNECEDOR Z", "conta": "DAS"} and r["desc:TARIFA PIX"] == {"descricao": "TARIFA PIX", "conta": ""}
    assert list(r) == sorted(r)
    a.salvar_regra_fixa("00999", "", None)
    assert "00999" not in a.carregar_regras_fixas()


def test_espelho_que_falha_nao_vira_erro_de_gravacao(tmp_path, monkeypatch):
    a = _banco(tmp_path)
    monkeypatch.setattr(a, "backup", lambda motivo="": (_ for _ in ()).throw(OSError("espelho aberto")))
    a.definir_meses_fechados(4, acao="Fechamento do mês", detalhe="d")       # não levanta
    assert ler(tmp_path / "Hoth.db")[0].meses_fechados == 4 and "espelho aberto" in a.aviso_espelho


def test_trava_atomica_mesmo_se_a_checagem_passar(tmp_path, monkeypatch):
    a = _banco(tmp_path)
    b = BancoEmUso(tmp_path / "Hoth.db", tmp_path / "Hoth.bkp.db")
    a.travar()
    monkeypatch.setattr(b, "verificar_livre", lambda: None)              # as duas passaram juntas pela checagem
    with pytest.raises(PlanilhaOcupada):
        b.travar()


def test_restaurar_so_do_espelho_e_integro(tmp_path):
    a = _banco(tmp_path)
    a.backup("x")
    estranho = tmp_path / "planilha.xlsx"
    estranho.write_bytes(b"nao e banco")
    with pytest.raises(ValueError):
        a.restaurar(estranho)
    assert not (tmp_path / "~Hoth.db").exists()
    a.espelho.write_bytes(b"corrompido")
    with pytest.raises(ValueError):
        a.restaurar(a.espelho)
    assert ler(tmp_path / "Hoth.db")[0].lancamentos and not (tmp_path / "~Hoth.db").exists()


def test_editar_sem_origem_mantem_a_anterior(tmp_path):
    a = _banco(tmp_path)
    a.editar_lancamento("L1", {"valor": -1.0}, origem="Editado no app", acao="Edição", detalhe="d")
    a.editar_lancamento("L1", {"observacao": "nota"}, origem=None, acao="Comentário", detalhe="d")
    l = next(x for x in ler(tmp_path / "Hoth.db")[0].lancamentos if x["id"] == "L1")
    assert l["origem"] == "Editado no app" and l["observacao"] == "nota"


# ------------------------------------------------------------ histórico (Plano 3)
def _hist(tmp_path):
    con = sqlite3.connect(tmp_path / "Hoth.db")
    try:
        cur = con.execute("select * from historico order by id")
        nomes = [d[0] for d in cur.description]
        return [dict(zip(nomes, r)) | {"antes": json.loads(r[nomes.index("antes")] or "null"),
                                       "depois": json.loads(r[nomes.index("depois")] or "null")} for r in cur]
    finally:
        con.close()


def test_historico_editar(tmp_path):
    a = _banco(tmp_path)
    a.editar_lancamento("L1", {"valor": -15.5, "observacao": "limpeza do açougue"}, origem="Editado no app",
                        acao="Edição de lançamento", detalhe="corrigido")
    h = _hist(tmp_path)
    assert len(h) == 1 and h[0]["chave"] == "ID L1" and h[0]["tela"] == "Lançamentos" and h[0]["perfil"] == "admin"
    assert h[0]["depois"]["valor"] == -15.5 and h[0]["depois"]["observacao"] == "limpeza do açougue"
    assert h[0]["motivo"] == "corrigido" and h[0]["usuario"] and h[0]["lote"] == 0   # ordem da linha na tabela auditoria do banco


def test_historico_reclassificar_lote(tmp_path):
    a = _banco(tmp_path)
    a.reclassificar(["L0", "L2"], "", "Reclassificado no app")
    h = _hist(tmp_path)
    assert sorted(x["chave"] for x in h) == ["ID L0", "ID L2"] and all(x["depois"]["conta"] == "" for x in h)
    assert all(x["depois"]["origem"] == "Reclassificado no app" for x in h)


def test_historico_fechar_reabrir(tmp_path):
    a = _banco(tmp_path)
    n = ler(tmp_path / "Hoth.db")[0].meses_fechados
    a.definir_meses_fechados(n + 1, acao="Fechamento do mês", detalhe="f")
    a.definir_meses_fechados(n, acao="Reabertura do mês", detalhe="r")
    h = _hist(tmp_path)
    assert [(x["acao"], x["antes"], x["depois"]) for x in h] == [
        ("Fechamento do mês", {"meses_fechados": n}, {"meses_fechados": n + 1}),
        ("Reabertura do mês", {"meses_fechados": n + 1}, {"meses_fechados": n})]


def test_historico_dre_manual_e_orcamento(tmp_path):
    a = _banco(tmp_path)
    cod = {c.nome: c.codigo for c in ler(tmp_path / "Hoth.db")[0].estrutura.contas}
    a.gravar_dre_manual([{"codigo": cod["VENDAS"], "mes": 3, "valor": 1234.0}], detalhe="dm")
    a.gravar_orcamento([{"ano": 2026, "mes": 1, "conta": "DAS", "valor": -40.5}], detalhe="orc")
    h = _hist(tmp_path)
    assert any(x["tela"] == "DRE Manual" and x["chave"] == "2026-03 · VENDAS" and x["depois"]["valor"] == 1234 for x in h)
    assert any(x["tela"] == "Orçamento" and x["chave"] == "2026-01 · DAS" for x in h)


def test_historico_regra_fixa(tmp_path):
    a = _banco(tmp_path)
    a.salvar_regra_fixa("99999", "FORNECEDOR X", "DAS")
    h = _hist(tmp_path)
    assert h[-1]["tabela"] == "regra_fixa" and h[-1]["chave"] == "99999" and h[-1]["antes"] is None and h[-1]["depois"]["conta"] == "DAS"


def test_falha_no_meio_nao_deixa_historico(tmp_path):
    a = _banco(tmp_path)
    antes = len(ler(tmp_path / "Hoth.db")[0].auditoria)
    with pytest.raises(ValueError):
        with a._gravando("x", "d", 0, "", ("lancamento",), "Lançamentos") as con:
            con.execute("update lancamento set valor = 1")
            raise ValueError("quebrou")
    assert _hist(tmp_path) == [] and len(ler(tmp_path / "Hoth.db")[0].auditoria) == antes


def test_historico_restaurar(tmp_path):
    a = _banco(tmp_path)
    a.definir_meses_fechados(4, acao="Fechamento do mês", detalhe="d")
    a.restaurar(a.espelho)
    h = _hist(tmp_path)
    assert h[-1]["acao"] == "Restauração" and h[-1]["tela"] == "Versões" and h[-1]["chave"] == a.espelho.name


def test_restaurar_preserva_o_historico(tmp_path):
    a = _banco(tmp_path)
    a.definir_meses_fechados(4, acao="Fechamento do mês", detalhe="d1")   # espelho feito aqui
    a.definir_meses_fechados(5, acao="Fechamento do mês", detalhe="d2")
    a.backup = lambda motivo="": a.espelho                                   # espelho fica no estado de d1
    a.definir_meses_fechados(6, acao="Fechamento do mês", detalhe="d3")
    del a.backup
    a.restaurar(a.espelho)
    motivos = [x["motivo"] for x in _hist(tmp_path)]
    assert motivos[:3] == ["d1", "d2", "d3"] and _hist(tmp_path)[-1]["acao"] == "Restauração"


def test_edicao_nao_le_todos_os_lancamentos(tmp_path, monkeypatch):
    from hoth.banco import historico
    lidas = []
    original = historico.foto
    monkeypatch.setattr(historico, "foto", lambda con, t, *a, **k: lidas.append((t, a, k)) or original(con, t, *a, **k))
    a = _banco(tmp_path)
    a.editar_lancamento("L1", {"observacao": "x"}, origem=None, acao="Comentário", detalhe="d")
    a.reclassificar(["L0"], "", "x")
    assert lidas and all(a or k for _, a, k in lidas)    # sempre com filtro


# ------------------------------------------------------------ cópia por fechamento (Plano 5)
def test_fechar_grava_copia_do_mes(tmp_path):
    a = _banco(tmp_path)
    n = ler(tmp_path / "Hoth.db")[0].meses_fechados
    a.definir_meses_fechados(n + 1, acao="Fechamento do mês", detalhe="f")
    ano = ler(tmp_path / "Hoth.db")[0].estrutura.ano
    f = tmp_path / "Fechamentos" / f"Hoth fechamento {ano}-{n + 1:02d}.db"
    assert f.exists() and ler(f)[0].meses_fechados == n + 1 and a.listar_fechamentos() == [f]


def test_refechar_substitui_a_copia(tmp_path):
    a = _banco(tmp_path)
    n = ler(tmp_path / "Hoth.db")[0].meses_fechados
    a.definir_meses_fechados(n + 1, acao="Fechamento do mês", detalhe="f")
    a.definir_meses_fechados(n, acao="Reabertura do mês", detalhe="r")
    assert len(a.listar_fechamentos()) == 1                     # reabrir não apaga a cópia
    a.editar_lancamento("L1", {"observacao": "corrigido"}, origem=None, acao="Comentário", detalhe="c")
    a.definir_meses_fechados(n + 1, acao="Fechamento do mês", detalhe="f2")
    (f,) = a.listar_fechamentos()
    assert next(l for l in ler(f)[0].lancamentos if l["id"] == "L1")["observacao"] == "corrigido"


def test_falha_na_copia_vira_aviso(tmp_path, monkeypatch):
    a = _banco(tmp_path)
    monkeypatch.setattr(a, "copia_fechamento", lambda ano, mes: (_ for _ in ()).throw(OSError("pasta sem acesso")))
    n = ler(tmp_path / "Hoth.db")[0].meses_fechados
    a.definir_meses_fechados(n + 1, acao="Fechamento do mês", detalhe="f")
    assert ler(tmp_path / "Hoth.db")[0].meses_fechados == n + 1 and "cópia do fechamento" in a.aviso_espelho


def test_fechamentos_ficam_ao_lado_do_espelho(tmp_path):
    importar(_fixture(), REGRAS, tmp_path / "Hoth.db", origem="teste", hash_planilha="abc")
    a = BancoEmUso(tmp_path / "Hoth.db", tmp_path / ".Sistema" / "Hoth.bkp.db")
    assert a.pasta_fechamentos == tmp_path / ".Sistema" / "Fechamentos"
