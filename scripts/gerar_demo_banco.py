"""Gera a demonstração completa em banco (Demo/Hoth.db) e deixa o app pronto para os prints: planilha fictícia,
usuários fictícios, algumas alterações no histórico, outubro fechado, novembro em fechamento com relatórios do mês,
Desempenho por setor de setembro a novembro, contas a pagar do dia e malotes.

    .venv\\Scripts\\python.exe scripts\\gerar_demo_banco.py <senha de demonstração> [foto do administrador .jpg]

Grava Demo/hoth_demo_banco.json para abrir o app nesse banco:
    .venv\\Scripts\\python.exe -m hoth.web.servidor --config Demo\\hoth_demo_banco.json

Os relatórios do ERP entram pela mesma API que a tela usa (Relatórios do mês), não por atalho.
"""
import datetime as dt
import json
import os
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "scripts"))
DEMO = RAIZ / "Demo"

ADMIN = "Hugo Hoth"


def _ok(r, oque: str):
    if r.status_code != 200:
        raise SystemExit(f"{oque}: {r.status_code} {r.text[:200]}")
    return r.json()


def _importar(c, mes: int, tipo: str, nome: str, conteudo: bytes):
    tipo_mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return _ok(c.post("/api/central/importar", data={"mes": str(mes), "tipo": tipo},
                      files=[("arquivos", (nome, conteudo, tipo_mime))]), f"{tipo} de {mes:02d}")


def main(senha: str, foto: Path | None = None, pasta: Path = DEMO, hoje: dt.date | None = None) -> Path:
    import gerar_demo

    hoje = hoje or dt.date.today()
    pasta = Path(pasta)
    planilha = gerar_demo.main(pasta, hoje)
    banco = pasta / "Hoth.db"
    for f in (banco, pasta / "Hoth.bkp.db"):
        f.unlink(missing_ok=True)
    for gerada in ("Setores", "Fechamento Financeiro"):   # saídas de uma execução anterior: começa do zero
        shutil.rmtree(pasta / gerada, ignore_errors=True)
    for sub in ("Comprovantes", "Faturas"):
        (pasta / sub).mkdir(exist_ok=True)
    cfg = pasta / "hoth_demo_banco.json"
    cfg.write_text(json.dumps({
        "planilha": str(planilha), "pasta_bkp": str(pasta / "BKP"), "fonte": "banco",
        "banco": str(banco), "banco_espelho": str(pasta / "Hoth.bkp.db"),
        "pasta_setores": str(pasta / "Setores"), "pasta_fechamento": str(pasta / "Fechamento Financeiro"),
        "pasta_comprovantes": str(pasta / "Comprovantes"), "pasta_faturas": str(pasta / "Faturas"),
    }, indent=1), encoding="utf-8")
    os.environ["HOTH_CONFIG"] = str(cfg)

    from fastapi.testclient import TestClient
    from hoth import acesso
    from hoth.banco.validacao import gerar
    from hoth.web import api

    gerar(planilha, banco)
    acesso.criar_usuario(banco, ADMIN, senha, "admin", por=None)
    acesso.criar_usuario(banco, "Carlos Lima", senha + "-consulta", "consulta", por=ADMIN)
    if foto:
        acesso.definir_foto(banco, ADMIN, Path(foto).read_bytes(), por=ADMIN)
    c = TestClient(api.app)
    _ok(c.post("/api/sessao/entrar", json={"nome": ADMIN, "senha": senha}), "entrar")

    itens = c.get("/api/lancamentos?por_pagina=200&pagina=1").json()["itens"]
    alvo = [l for l in itens if l.get("conta")][:6]
    c.post("/api/lancamentos/comentar", json={"id": alvo[0]["id"], "observacao": "produtos de limpeza do açougue"})
    c.post("/api/lancamentos/comentar", json={"id": alvo[1]["id"], "observacao": "conferido com o boleto do malote"})
    contas = c.get("/api/contas").json()
    nova = next(x for x in contas if x != alvo[2]["conta"])
    c.post("/api/lancamentos/reclassificar", json={"ids": [alvo[2]["id"]], "conta": nova})
    r = c.post("/api/fechamento", json={"acao": "fechar", "motivo": "conferência do mês concluída", "confirmar": True})
    print("fechamento:", r.status_code, r.json().get("detalhe", r.text)[:100])

    # Relatórios do mês: as 4 Curvas ABC de setembro a novembro (geram o Desempenho por setor) e, em novembro,
    # o mês em fechamento, também a entrada por CFOP e os relatórios que a central só arquiva.
    for mes in (9, 10, 11):
        for tipo, (nome, conteudo) in gerar_demo.curva_abc(mes).items():
            r = _importar(c, mes, tipo, nome, conteudo)
        print(f"setores {mes:02d}:", r.get("aviso"))
    _importar(c, 11, "cfop", *gerar_demo.cfop_entradas(11))
    for tipo, titulo in (("balancete", "Balancete"), ("contas_pagas", "Contas Pagas")):
        _importar(c, 11, tipo, f"{titulo}.xlsx", gerar_demo.planilha_simples(titulo, 11))

    # Malotes: um da semana passada (3 boletos já voltaram com baixa no RET, 1 ainda não) e um de anteontem com
    # boletos que vencem hoje.
    carteira = api._arquivo_titulos().ler()
    semana = hoje - dt.timedelta(days=7)
    voltaram = sorted((t for t in carteira.titulos if t["no_ret"] == "Não" and t.get("baixa_ret")
                       and semana <= t["baixa_ret"] < hoje), key=lambda t: t["vencimento"])[:3]
    sem_retorno = [t for t in carteira.titulos if t["no_ret"] == "Sim" and t["vencimento"] == hoje - dt.timedelta(days=5)][:1]
    do_dia = [t for t in carteira.titulos if t["vencimento"] == hoje and t["no_ret"] == "Sim"][:3]
    for envio, grupo, obs in ((semana, voltaram + sem_retorno, "malote da semana"),
                              (hoje - dt.timedelta(days=2), do_dia, "boletos que vencem hoje")):
        if grupo:
            _ok(c.post("/api/cp/malote", json={"envio": envio.isoformat(), "observacao": obs,
                                               "total_fita": round(sum(t["valor"] for t in grupo), 2),
                                               "valores": [{"valor": t["valor"], "titulo": t["id"]} for t in grupo]}),
                f"malote {envio}")
    print("histórico:", c.get("/api/historico").json()["total"], "linhas")
    print("pronto:", cfg)
    return cfg


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        sys.exit("informe a senha de demonstração")
    main(sys.argv[1], Path(sys.argv[2]) if len(sys.argv) > 2 else None)
