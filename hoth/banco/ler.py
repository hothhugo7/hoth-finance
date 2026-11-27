"""Banco → `Conteudo`: o mesmo objeto (mesmos campos e tipos) que `planilha_atual.ler` devolve, para todo o app
(DRE, DFC, dashboards…) rodar sobre o banco sem mudar nenhuma regra. Devolve também as regras fixas."""
import datetime as dt
import json
import re
from pathlib import Path

from ..estrutura import Banco, Conta, Estrutura, Grupo
from ..planilha_atual import Conteudo
from . import esquema

_DATA_HORA = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d{1,6})?)?$")   # com fração de segundo (Auditoria)


def do_banco(v):
    """Inverso de importar.para_banco: texto ISO de data/hora volta a datetime; o resto como está."""
    if isinstance(v, str) and _DATA_HORA.match(v):
        return dt.datetime.fromisoformat(v)
    return v


def _data(v):
    return dt.date.fromisoformat(v) if v else None


def ler(caminho: Path) -> tuple[Conteudo, dict]:
    con = esquema.conectar(caminho, somente_leitura=True)
    try:
        q = lambda sql: con.execute(sql).fetchall()
        empresa, ano, mf = q("select nome, ano_base, meses_fechados from empresa")[0]
        grupos = [Grupo(c, n, nat, bool(d), bool(f), r or "", bool(b))
                  for c, n, nat, d, f, r, b in q("select codigo, nome, natureza, entra_dre, entra_dfc, resultado_apos, base_percentual from grupo order by ordem")]
        contas = [Conta(codigo=r[0], nome=r[1], grupo=r[2], grupo_dre=r[3] or "", entra_dfc=bool(r[4]), entra_dre=bool(r[5]),
                        fixo_variavel=r[6] or "", ativa=bool(r[7]), ordem=r[8], ordem_dre=r[9], dre_manual=bool(r[10]),
                        observacao=r[11] or "")
                  for r in q("select codigo, nome, grupo, grupo_dre, entra_dfc, entra_dre, fixo_variavel, ativa, ordem, ordem_dre, dre_manual, observacao from conta order by rowid")]
        bancos = [Banco(n, t, s, bool(a)) for n, t, s, a in q("select nome, tipo, saldo_inicial, ativo from banco order by ordem")]
        cont = Conteudo(Estrutura(grupos, contas, bancos, empresa=empresa, ano=ano), meses_fechados=mf)
        campos = ("id", "banco", "data", "descricao", "documento", "valor", "conta", "codigo", "grupo", "origem",
                  "referencia", "observacao", "importado_em")
        for r in q(f"select {', '.join(campos)} from lancamento order by ordem"):
            l = dict(zip(campos, r))
            l["data"] = _data(l["data"])
            l["importado_em"] = do_banco(l["importado_em"])
            cont.lancamentos.append(l)
        cont.ajustes = [dict(zip(("ano", "mes", "conta", "tipo", "valor", "motivo"), r))
                        for r in q("select ano, mes, conta, tipo, valor, motivo from ajuste_dre order by ordem")]
        cont.orcamento = [dict(zip(("ano", "mes", "conta", "valor"), r)) for r in q("select ano, mes, conta, valor from orcamento order by ordem")]
        cont.dre_manual = [dict(zip(("ano", "mes", "conta", "valor"), r)) for r in q("select ano, mes, conta, valor from dre_manual order by ordem")]
        cont.saldos = [dict(zip(("banco", "ano", "mes", "saldo"), r)) for r in q("select banco, ano, mes, saldo from saldo_informado order by ordem")]
        cont.auditoria = [[do_banco(x) for x in r] for r in q("select quando, acao, detalhe, linhas, arquivo, backup from auditoria_planilha order by ordem")]
        if q("select 1 from sqlite_master where name='auditoria'"):   # gravações feitas no banco (v2)
            cont.auditoria += [[do_banco(x) for x in r] for r in q("select quando, acao, detalhe, linhas, arquivo, backup from auditoria order by ordem")]
        regras = {k: json.loads(d) for k, d in q("select chave, dados from regra_fixa order by rowid")}
        return cont, regras
    finally:
        con.close()


def metadados(caminho: Path) -> dict:
    con = esquema.conectar(caminho, somente_leitura=True)
    try:
        return dict(con.execute("select chave, valor from metadados").fetchall())
    finally:
        con.close()
