import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hoth.checklist import dia_esperado, montar  # noqa: E402

D = dt.date


def _l(banco, data, conta="X"):
    return {"id": f"{banco}{data}", "banco": banco, "data": data, "valor": -1.0, "conta": conta}


def _item(lista, id_):
    return next(i for i in lista if i["id"] == id_)


def test_dia_esperado_pula_fim_de_semana_e_sabado_entra_na_terca():
    assert dia_esperado(D(2026, 12, 2)) == D(2026, 12, 1)      # quarta → terça
    assert dia_esperado(D(2026, 11, 30)) == D(2026, 11, 27)    # segunda → sexta
    assert dia_esperado(D(2026, 12, 1)) == D(2026, 11, 27)     # terça → sexta (sábado e segunda entram juntos na terça)


def test_diario_marca_sozinho_o_que_o_app_sabe():
    lanc = [_l("Santander", D(2026, 12, 1)), _l("Caixa Loja", D(2026, 11, 30)), _l("Caixa Loja", D(2026, 12, 1), conta="")]
    r = montar(lanc, meses_fechados=10, ano=2026, hoje=D(2026, 12, 2), pendencias_mes=[], marcados={})
    d = r["diario"]["itens"]
    assert [i["id"] for i in d] == ["santander", "caixa", "classificar", "comprovantes"]
    assert _item(d, "santander")["feito"] and _item(d, "santander")["automatico"]
    assert _item(d, "caixa")["feito"]
    assert not _item(d, "classificar")["feito"] and "1 lançamento" in _item(d, "classificar")["detalhe"]
    assert not _item(d, "comprovantes")["feito"] and not _item(d, "comprovantes")["automatico"]


def test_marcacoes_manuais_por_dia_e_por_mes():
    marcados = {"dia": {"2026-12-02": ["comprovantes"], "2026-12-01": ["x"]}, "mes": {"2026-11": ["impressos"]}}
    r = montar([], meses_fechados=10, ano=2026, hoje=D(2026, 12, 2), pendencias_mes=[], marcados=marcados)
    assert _item(r["diario"]["itens"], "comprovantes")["feito"]
    assert r["mensal"]["mes"] == "2026-11" and _item(r["mensal"]["itens"], "impressos")["feito"]
    r2 = montar([], meses_fechados=10, ano=2026, hoje=D(2026, 12, 3), pendencias_mes=[], marcados=marcados)
    assert not _item(r2["diario"]["itens"], "comprovantes")["feito"]          # o diário recomeça todo dia


def test_mensal_do_mes_em_aberto():
    lanc = [_l("Santander", D(2026, 11, 30)), _l("Cora", D(2026, 10, 31))]
    pend = [{"tipo": "manual_vazia", "texto": "DRE Manual sem valor: FATURAMENTO"}]
    r = montar(lanc, meses_fechados=10, ano=2026, hoje=D(2026, 12, 2), pendencias_mes=pend, marcados={})
    m = r["mensal"]
    assert m["titulo"] == "Fechamento de novembro"
    ids = [i["id"] for i in m["itens"]]
    assert ids == ["santander_mes", "cora_mes", "loterica_mes", "relatorios", "classificados", "dre_manual", "impressos", "fechar"]
    assert _item(m["itens"], "santander_mes")["feito"] and not _item(m["itens"], "cora_mes")["feito"]
    assert _item(m["itens"], "classificados")["feito"]
    assert not _item(m["itens"], "dre_manual")["feito"] and "FATURAMENTO" in _item(m["itens"], "dre_manual")["detalhe"]
    assert m["feitos"] == 2 and m["total"] == 8


def test_ano_todo_fechado():
    r = montar([], meses_fechados=12, ano=2026, hoje=D(2027, 1, 5), pendencias_mes=[], marcados={})
    assert r["mensal"] is None


def test_rotas_do_checklist(tmp_path, monkeypatch):
    import json
    from fastapi.testclient import TestClient
    from hoth.banco.importar import importar
    from test_banco_importar import REGRAS, _fixture
    importar(_fixture(), REGRAS, tmp_path / "Hoth.db", origem="t", hash_planilha="x")
    cfg = tmp_path / "hoth.json"
    cfg.write_text(json.dumps({"planilha": str(tmp_path / "p.xlsx"), "pasta_bkp": str(tmp_path / "BKP"), "fonte": "planilha"}), encoding="utf-8")
    monkeypatch.setenv("HOTH_CONFIG", str(cfg))
    from hoth.web import api
    monkeypatch.setattr(api, "_conteudo", lambda: __import__("hoth.banco.ler", fromlist=["ler"]).ler(tmp_path / "Hoth.db")[0])
    c = TestClient(api.app)
    r = c.get("/api/checklist").json()
    assert r["diario"]["itens"][0]["id"] == "santander" and r["mensal"]["itens"]
    mes = r["mensal"]["mes"]
    assert c.post("/api/checklist/marcar", json={"tipo": "mes", "periodo": mes, "id": "impressos", "feito": True}).status_code == 200
    assert next(i for i in c.get("/api/checklist").json()["mensal"]["itens"] if i["id"] == "impressos")["feito"]
    assert c.post("/api/checklist/marcar", json={"tipo": "mes", "periodo": mes, "id": "relatorios", "feito": True}).status_code == 400
    assert c.post("/api/checklist/marcar", json={"tipo": "mes", "periodo": mes, "id": "santander_mes", "feito": True}).status_code == 400   # automático
    assert c.post("/api/checklist/marcar", json={"tipo": "dia", "periodo": "x", "id": "comprovantes", "feito": True}).status_code == 400


def test_relatorios_do_mes_vem_da_central():
    r = montar([], meses_fechados=10, ano=2026, hoje=D(2026, 12, 2), pendencias_mes=[], marcados={},
               relatorios_faltando=["Extrato Cielo"])
    i = _item(r["mensal"]["itens"], "relatorios")
    assert i["automatico"] and not i["feito"] and "Extrato Cielo" in i["detalhe"] and i["destino"] == "central"
    r = montar([], meses_fechados=10, ano=2026, hoje=D(2026, 12, 2), pendencias_mes=[], marcados={}, relatorios_faltando=[])
    assert _item(r["mensal"]["itens"], "relatorios")["feito"]


def test_contas_pagar_fecha_a_rotina_diaria():
    cp = {"importado_hoje": True, "ultima_importacao": "2026-12-15T08:30:00", "faltam": [{"valor": 100.0}],
          "valor_faltam": 1234.5, "atrasados": [{}, {}]}
    r = montar([], meses_fechados=10, ano=2026, hoje=D(2026, 12, 15), pendencias_mes=[], marcados={}, contas_pagar=cp)
    i = r["diario"]["itens"][-1]
    assert i["id"] == "contas_pagar" and i["feito"] and i["destino"] == "pagar"
    assert i["detalhe"] == "1 em aberto hoje (R$ 1.234,50) · 2 em atraso"
    cp["importado_hoje"] = False
    r = montar([], meses_fechados=10, ano=2026, hoje=D(2026, 12, 15), pendencias_mes=[], marcados={}, contas_pagar=cp)
    assert not r["diario"]["itens"][-1]["feito"] and "15/12" in r["diario"]["itens"][-1]["detalhe"]
