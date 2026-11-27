"""Gera o banco de demonstração (Demo/Hoth.db) a partir da planilha fictícia e deixa o app pronto para os prints:
usuários fictícios, algumas alterações no histórico e um mês fechado.

    .venv\\Scripts\\python.exe scripts\\gerar_demo.py          (a planilha fictícia, se ainda não existir)
    .venv\\Scripts\\python.exe scripts\\gerar_demo_banco.py <senha de demonstração> [foto do administrador .jpg]

Grava Demo/hoth_demo_banco.json para abrir o app nesse banco:
    .venv\\Scripts\\python.exe -m hoth.web.servidor --config Demo\\hoth_demo_banco.json
"""
import json
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
DEMO = RAIZ / "Demo"
PLANILHA = DEMO / "Fechamento Financeiro Exemplo 2026.xlsx"


ADMIN = "Hugo Hoth"


def main(senha: str, foto: Path | None = None):
    banco = DEMO / "Hoth.db"
    for f in (banco, DEMO / "Hoth.bkp.db"):
        f.unlink(missing_ok=True)
    cfg = DEMO / "hoth_demo_banco.json"
    cfg.write_text(json.dumps({"planilha": str(PLANILHA), "pasta_bkp": str(DEMO / "BKP"), "fonte": "banco",
                               "banco": str(banco), "banco_espelho": str(DEMO / "Hoth.bkp.db")}, indent=1), encoding="utf-8")
    os.environ["HOTH_CONFIG"] = str(cfg)

    from fastapi.testclient import TestClient
    from hoth import acesso
    from hoth.banco.validacao import gerar
    from hoth.web import api

    gerar(PLANILHA, banco)
    acesso.criar_usuario(banco, ADMIN, senha, "admin", por=None)
    acesso.criar_usuario(banco, "Carlos Lima", senha + "-consulta", "consulta", por=ADMIN)
    if foto:
        acesso.definir_foto(banco, ADMIN, Path(foto).read_bytes(), por=ADMIN)
    c = TestClient(api.app)
    assert c.post("/api/sessao/entrar", json={"nome": ADMIN, "senha": senha}).status_code == 200

    itens = c.get("/api/lancamentos?por_pagina=200&pagina=1").json()["itens"]
    alvo = [l for l in itens if l.get("conta")][:6]
    c.post("/api/lancamentos/comentar", json={"id": alvo[0]["id"], "observacao": "produtos de limpeza do açougue"})
    c.post("/api/lancamentos/comentar", json={"id": alvo[1]["id"], "observacao": "conferido com o boleto do malote"})
    contas = c.get("/api/contas").json()
    nova = next(x for x in contas if x != alvo[2]["conta"])
    c.post("/api/lancamentos/reclassificar", json={"ids": [alvo[2]["id"]], "conta": nova})
    r = c.post("/api/fechamento", json={"acao": "fechar", "motivo": "conferência do mês concluída", "confirmar": True})
    print("fechamento:", r.status_code, r.json().get("detalhe", r.text)[:100])
    print("histórico:", c.get("/api/historico").json()["total"], "linhas")
    print("pronto:", cfg)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("informe a senha de demonstração")
    main(sys.argv[1], Path(sys.argv[2]) if len(sys.argv) > 2 else None)
