"""Fonte de dados do app: a planilha (hoje, oficial) ou o banco (depois da troca). Configurada no hoth.json:

    "fonte": "planilha" | "banco"     (padrão: planilha)
    "banco": caminho do Hoth.db       (padrão: ao lado da planilha)
    "banco_espelho": caminho do espelho (padrão: Hoth.bkp.db ao lado do banco)

As duas oferecem os mesmos métodos de gravação (PlanilhaEmUso / BancoEmUso); aqui ficam também ler o Conteudo e as
regras fixas, para a API não precisar saber de onde vêm os dados.
"""
import json
from pathlib import Path

from . import config
from .gravacao import PlanilhaEmUso


def caminhos(cfg: dict | None = None) -> dict:
    cfg = cfg or config.carregar()
    pasta = Path(cfg["planilha"]).parent
    banco = Path(cfg.get("banco") or pasta / "Hoth.db")
    return {"fonte": cfg.get("fonte", "planilha"), "planilha": Path(cfg["planilha"]), "banco": banco,
            "espelho": Path(cfg.get("banco_espelho") or banco.with_name(banco.stem + ".bkp.db"))}


def fonte():
    cfg = config.carregar()
    c = caminhos(cfg)
    if c["fonte"] == "banco":
        from .banco.gravar import BancoEmUso
        b = BancoEmUso(c["banco"], c["espelho"])
        b.pasta_bkp = c["espelho"].parent      # a tela de versões restaura só desta pasta
        return b
    return PlanilhaEmUso(cfg["planilha"], cfg["pasta_bkp"], cfg["manter_backups"])


def e_banco(f) -> bool:
    return hasattr(f, "carregar_regras_fixas")


def ler_conteudo(f=None):
    """Leitura fresca da fonte (sem cache)."""
    f = f or fonte()
    if e_banco(f):
        return f.ler()[0]
    from .planilha_atual import ler
    return ler(f.caminho)


def regras_fixas_brutas(f=None) -> dict:
    """As regras inteiras, no formato do Regras fixas.json: {chave: {fornecedor|descricao, conta}}."""
    f = f or fonte()
    if e_banco(f):
        return f.ler()[1]
    from .importacao import arquivo_regras_fixas
    arq = arquivo_regras_fixas(f.caminho)
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}


def regras_fixas(f=None) -> dict:
    """{chave: conta} — o que o classificador usa."""
    return {k: r["conta"] for k, r in regras_fixas_brutas(f).items()}


def salvar_regra(chave_regra: str, nome: str, conta: str | None, f=None):
    f = f or fonte()
    if e_banco(f):
        f.salvar_regra_fixa(chave_regra, nome, conta)
    else:
        from .importacao import salvar_regra_fixa
        salvar_regra_fixa(f.caminho, chave_regra, nome, conta)
