"""Cenários comparados: a mesma operação feita na planilha-cópia (PlanilhaEmUso, Excel) e no banco-cópia (BancoEmUso);
depois de cada uma, os dois são relidos e comparados de forma estrita (`conferir`). Nunca toca a planilha oficial:
`rodar` trabalha numa pasta própria, com cópias.

Fora da comparação, por natureza: o horário de `importado_em` (confere-se o dia) e, no histórico, data/hora, arquivo e
backup (são de cada lado) — confere-se que cada gravação deixou uma linha com a mesma ação, detalhe e nº de linhas.
"""
import copy
import datetime as dt
import shutil
import sqlite3
from pathlib import Path

from .. import fonte as fonte_dados
from ..planilha_atual import ler as ler_planilha
from .conferir import conferir
from .gravar import BancoEmUso


def _ler(f):
    if fonte_dados.e_banco(f):
        return f.ler()
    return ler_planilha(f.caminho), fonte_dados.regras_fixas_brutas(f)


def _sem_horarios(cont):
    c = copy.copy(cont)
    c.lancamentos = [{**l, "importado_em": None} for l in cont.lancamentos]
    c.auditoria = []
    return c


def _num(v):
    return int(v) if isinstance(v, float) and v.is_integer() else v


def _dia(v):
    return v.date() if isinstance(v, dt.datetime) else v


def comparar_importado(la: list, lb: list) -> list[str]:
    """`importado_em`: o horário é de cada lado (cada um grava o seu "agora"); confere-se o DIA e o tamanho."""
    difs = [] if len(la) == len(lb) else [f"lançamentos: planilha {len(la)} × banco {len(lb)}"]
    for x, y in zip(la, lb):
        if _dia(x.get("importado_em")) != _dia(y.get("importado_em")):
            difs.append(f"ID {x.get('id')}: importado_em {x.get('importado_em')!r} → {y.get('importado_em')!r}")
    return difs


def comparar_historico(ha: list, hb: list, antes: tuple[int, int], extra_banco: int = 0) -> list[str]:
    """Linhas novas do histórico: mesma quantidade, e cada uma com a mesma ação, detalhe e nº de linhas
    (data/hora, arquivo e backup são de cada lado)."""
    na, nb = len(ha) - antes[0], len(hb) - antes[1] - extra_banco
    if na != nb:
        return [f"histórico: planilha ganhou {na} linha(s), banco {nb}"]
    novas_b = hb[antes[1]:antes[1] + nb]
    return [f"histórico: {x[1]!r} / {x[2]!r} / {x[3]!r} → {y[1]!r} / {y[2]!r} / {y[3]!r}"
            for x, y in zip(ha[antes[0]:], novas_b) if (x[1], x[2], _num(x[3])) != (y[1], y[2], _num(y[3]))]


def comparar(f_ref, f_novo, auditoria_antes: tuple[int, int], extra_banco: int = 0) -> dict:
    """`extra_banco`: linhas de histórico que só o banco grava (ex.: regra fixa — a planilha guarda regras num JSON
    sem Auditoria; o banco registra toda alteração, como a spec pede)."""
    (a, ra), (b, rb) = _ler(f_ref), _ler(f_novo)
    difs = comparar_importado(a.lancamentos, b.lancamentos)
    difs += comparar_historico(a.auditoria, b.auditoria, auditoria_antes, extra_banco)
    r = conferir(_sem_horarios(a), ra, _sem_horarios(b), rb)
    for i in r["itens"]:
        if not i["ok"]:
            difs += [f"{i['nome']}: {d}" for d in i["diferencas"]]
    return {"ok": not difs, "diferencas": difs[:30], "auditoria": (len(a.auditoria), len(b.auditoria))}


# ------------------------------------------------------------------ histórico do banco
def ultimo_historico(caminho) -> int:
    con = sqlite3.connect(caminho)
    try:
        return con.execute("select coalesce(max(id), 0) from historico").fetchone()[0]
    finally:
        con.close()


def conferir_historico(caminho, desde_id: int, tabelas: tuple) -> list[str]:
    """O cenário deixou ≥1 linha de histórico, todas da mesma ação e só nas tabelas que ele toca."""
    con = sqlite3.connect(caminho)
    try:
        novas = con.execute("select acao, tabela, chave from historico where id > ?", (desde_id,)).fetchall()
    finally:
        con.close()
    if not novas:
        return ["histórico: o banco não registrou nenhuma linha"]
    difs = [f"histórico: linha na tabela {t!r} ({c})" for _, t, c in novas if t not in tabelas][:5]
    if len({a for a, _, _ in novas}) > 1:
        difs.append("histórico: ações diferentes numa mesma gravação")
    return difs


def historico_protegido(caminho) -> list[str]:
    """Tenta editar e apagar o histórico: as duas tentativas têm de ser recusadas e nada pode mudar."""
    con = sqlite3.connect(caminho)
    try:
        antes = con.execute("select count(*), coalesce(group_concat(motivo), '') from historico").fetchone()
        difs = []
        for sql in ("update historico set motivo = 'alterado'", "delete from historico"):
            try:
                con.execute(sql)
                difs.append(f"histórico aceitou: {sql}")
            except sqlite3.IntegrityError:
                pass
        con.rollback()
        if con.execute("select count(*), coalesce(group_concat(motivo), '') from historico").fetchone() != antes:
            difs.append("histórico mudou")
        return difs
    finally:
        con.close()


def consulta_bloqueada(banco: Path, planilha: Path) -> list[str]:
    """Entra no app como Consulta (num banco-cópia) e tenta TODAS as rotas de gravação: todas têm de responder 403
    e o arquivo do banco não pode mudar. Usa um usuário administrador e um de consulta próprios do teste."""
    import hashlib
    import json as _json
    import os
    import re
    import secrets
    from fastapi.testclient import TestClient
    from .. import acesso
    from ..web import api
    banco = Path(banco)
    cfg = banco.with_name("hoth_cenario_consulta.json")
    cfg.write_text(_json.dumps({"planilha": str(planilha), "pasta_bkp": str(banco.parent / "BKP"), "fonte": "banco",
                                "banco": str(banco), "banco_espelho": str(banco.with_name(banco.stem + ".bkp.db"))}),
                   encoding="utf-8")
    antes_env = os.environ.get("HOTH_CONFIG")
    os.environ["HOTH_CONFIG"] = str(cfg)
    try:
        senha = secrets.token_urlsafe(12)
        if not acesso.ha_usuarios(banco):
            acesso.criar_usuario(banco, "cenario-admin", secrets.token_urlsafe(12), "admin", por=None)
        acesso.criar_usuario(banco, f"cenario-consulta-{secrets.token_hex(3)}", senha, "consulta", por="cenario-admin")
        nome = [u["nome"] for u in acesso.listar_usuarios(banco) if u["nome"].startswith("cenario-consulta-")][-1]
        api._cache["chave"] = None
        c = TestClient(api.app)
        if c.post("/api/sessao/entrar", json={"nome": nome, "senha": senha}).status_code != 200:
            return ["não consegui entrar como Consulta"]
        livres = {("POST", "/api/sessao/entrar"), ("POST", "/api/sessao/sair"), ("POST", "/api/sessao/primeiro-admin"),
                  ("POST", "/api/preferencias"), ("POST", "/api/preferencias/favorito")}
        hash0 = hashlib.sha256(banco.read_bytes()).hexdigest()
        difs, n = [], 0
        for r in api.app.routes:
            for m in sorted(getattr(r, "methods", None) or ()):
                if m in ("GET", "HEAD") or not r.path.startswith("/api/") or (m, r.path) in livres:
                    continue
                n += 1
                st = c.request(m, re.sub(r"\{[^}]+\}", "x", r.path), json={}).status_code
                if st != 403:
                    difs.append(f"{m} {r.path} respondeu {st} para Consulta")
        if hashlib.sha256(banco.read_bytes()).hexdigest() != hash0:
            difs.append("o banco mudou durante as tentativas do perfil Consulta")
        if n < 30:
            difs.append(f"só {n} rotas de gravação encontradas")
        return difs
    finally:
        if antes_env is None:
            os.environ.pop("HOTH_CONFIG", None)
        else:
            os.environ["HOTH_CONFIG"] = antes_env
        cfg.unlink(missing_ok=True)


# ------------------------------------------------------------------ cenários
def _manual_cod(cont):
    return next(c.codigo for c in cont.estrutura.contas if c.dre_manual)


def _conta(cont, i=0):
    usadas = [c.nome for c in cont.estrutura.contas if c.ativa]
    return usadas[i % len(usadas)]


def _lanc(cont, banco=None, mes=None, n=0):
    sel = [l for l in cont.lancamentos if l.get("id") and (banco is None or l["banco"] == banco)
           and (mes is None or (l["data"] and l["data"].month == mes))]
    ids = {}
    for l in sel:
        ids[l["id"]] = ids.get(l["id"], 0) + 1
    unicos = [l for l in sel if ids[l["id"]] == 1]
    return unicos[n]


def _novo(i, **k):
    return {"id": i, "banco": "Cora", "data": dt.date(2026, 11, 20), "descricao": f"CENARIO {i}", "documento": "",
            "valor": -123.45, "conta": "", "origem": "Cenário de validação", "referencia": "", "observacao": "", **k}


def cenarios(cont) -> list:
    """(nome, função(fonte)) — mesmos parâmetros para os dois lados, tirados dos dados do início."""
    mf = cont.meses_fechados
    antigo = _lanc(cont, "Caixa Loja", 1)
    um = _lanc(cont, mes=3, n=5)
    lote = [_lanc(cont, mes=4, n=i)["id"] for i in range(3)]
    debito = _lanc(cont, "Santander", 10, n=7)
    compras = [_novo("CEN-FAT-1", banco=debito["banco"], data=debito["data"], valor=-10.0),
               _novo("CEN-FAT-2", banco=debito["banco"], data=debito["data"], valor=round(debito["valor"] + 10.0, 2))]
    cod = _manual_cod(cont)
    orc = [dict(o) for o in cont.orcamento]
    if orc:
        orc[0]["valor"] = (orc[0]["valor"] or 0) + 100
    hoje = f"{dt.date.today():%d/%m/%Y}"
    return [
        ("Importar extrato (novo + já existente + saldo)", lambda f: f.gravar_lancamentos(
            [_novo("CEN-EXT-1", conta=_conta(cont, 3)), _novo(antigo["id"])], acao="Importação Cora", detalhe="cenário extrato",
            arquivo="extrato.ofx", saldos=[{"banco": "Cora", "ano": 2026, "mes": 12, "saldo": 1234.5}])),
        ("Colar Caixa Loja", lambda f: f.gravar_lancamentos(
            [_novo("CEN-CX-1", banco="Caixa Loja", valor=250.0, conta=_conta(cont, 5))], acao="Colagem Caixa Loja",
            detalhe="cenário caixa", arquivo="CONTROLE DE CAIXA (colado)")),
        ("Reclassificar um lançamento", lambda f: f.reclassificar([um["id"]], _conta(cont, 7), f"Reclassificado no app em {hoje}")),
        ("Reclassificar em lote para sem classificação", lambda f: f.reclassificar(lote, "", f"Reclassificado no app em {hoje}")),
        ("Alterar dado antigo (mês fechado)", lambda f: f.editar_lancamento(
            antigo["id"], {"valor": round((antigo["valor"] or 0) - 1.25, 2), "descricao": "CORRIGIDO NO CENÁRIO", "data": dt.date(2026, 1, 15)},
            origem=f"Editado no app em {hoje}", acao="Edição de lançamento", detalhe="cenário dado antigo")),
        ("Comentar (só observação)", lambda f: f.editar_lancamento(
            um["id"], {"observacao": "produtos de limpeza do açougue"}, origem=um.get("origem") or None,
            acao="Comentário em lançamento", detalhe="cenário comentário")),
        ("Incluir lançamento manual", lambda f: f.gravar_lancamentos(
            [_novo("MANCEN1", banco="Caixa Loja", valor=-55.0, conta=_conta(cont, 2))], acao="Lançamento manual", detalhe="cenário incluir", arquivo="")),
        ("Excluir lançamento manual", lambda f: f.substituir_lancamentos(["MANCEN1"], [], acao="Exclusão de lançamento", detalhe="cenário excluir")),
        ("Ajustes DRE (SOMA e SUBSTITUI)", lambda f: f.gravar_ajustes(
            [{"ano": 2026, "mes": 2, "conta": _conta(cont, 4), "tipo": "SOMA", "valor": -321.0, "motivo": "cenário"},
             {"ano": 2026, "mes": 3, "conta": _conta(cont, 6), "tipo": "SUBSTITUI", "valor": -999.99, "motivo": ""}], detalhe="cenário ajustes")),
        ("Orçamento", lambda f: f.gravar_orcamento(orc, detalhe="cenário orçamento")),
        ("DRE Manual (alterar e apagar)", lambda f: f.gravar_dre_manual(
            [{"codigo": cod, "mes": 11, "valor": 12345.67}, {"codigo": cod, "mes": 1, "valor": None}], detalhe="cenário DRE Manual")),
        ("Abrir fatura do cartão", lambda f: f.substituir_lancamentos([debito["id"]], compras, acao="Fatura do cartão", detalhe="cenário fatura")),
        ("Desfazer fatura do cartão", lambda f: f.substituir_lancamentos(["CEN-FAT-1", "CEN-FAT-2"], [debito], acao="Desfazer fatura", detalhe="cenário desfazer")),
        ("Fechar o mês", lambda f: f.definir_meses_fechados(mf + 1, acao="Fechamento do mês", detalhe="cenário fechar")),
        ("Reabrir o mês", lambda f: f.definir_meses_fechados(mf, acao="Reabertura do mês", detalhe="cenário reabrir")),
        ("Regra fixa (incluir)", lambda f: fonte_dados.salvar_regra("99999", "FORNECEDOR CENÁRIO", _conta(cont, 1), f)),
        ("Regra fixa (remover)", lambda f: fonte_dados.salvar_regra("99999", "", None, f)),
    ]


TABELAS_CENARIO = {
    "Importar extrato (novo + já existente + saldo)": ("lancamento", "saldo_informado"),
    "Ajustes DRE (SOMA e SUBSTITUI)": ("ajuste_dre",), "Orçamento": ("orcamento",),
    "DRE Manual (alterar e apagar)": ("dre_manual",), "Fechar o mês": ("empresa",), "Reabrir o mês": ("empresa",),
    "Regra fixa (incluir)": ("regra_fixa",), "Regra fixa (remover)": ("regra_fixa",),
}   # os demais mexem só em lançamentos


def rodar(planilha_origem: Path, pasta: Path, so: list[str] | None = None, progresso=print) -> list[dict]:
    """Copia a planilha (e as regras fixas) para `pasta`, gera o banco a partir da cópia e roda os cenários."""
    from ..gravacao import PlanilhaEmUso
    from ..importacao import arquivo_regras_fixas
    from .validacao import gerar
    pasta = Path(pasta)
    if pasta.exists():
        shutil.rmtree(pasta)
    pasta.mkdir(parents=True)
    copia = pasta / Path(planilha_origem).name
    shutil.copy2(planilha_origem, copia)
    regras = arquivo_regras_fixas(planilha_origem)
    if regras.exists():
        shutil.copy2(regras, arquivo_regras_fixas(copia))
    gerar(copia, pasta / "Hoth.db")
    pl = PlanilhaEmUso(copia, pasta / "BKP", 60)
    bd = BancoEmUso(pasta / "Hoth.db", pasta / "Hoth.bkp.db")
    inicial = comparar(pl, bd, (0, 0))
    saida = [{"nome": "Ponto de partida (planilha × banco)", **{k: inicial[k] for k in ("ok", "diferencas")}}]
    aud = inicial["auditoria"]
    for nome, fazer in cenarios(ler_planilha(copia)):
        if so and nome not in so:
            continue
        progresso(f"… {nome}")
        try:
            fazer(pl)
            ini = ultimo_historico(bd.caminho)
            fazer(bd)
            r = comparar(pl, bd, aud, extra_banco=1 if nome.startswith("Regra fixa") else 0)
            aud = r["auditoria"]
            difs = r["diferencas"] + conferir_historico(bd.caminho, ini, TABELAS_CENARIO.get(nome, ("lancamento",)))
            saida.append({"nome": nome, "ok": not difs, "diferencas": difs})
        except Exception as e:   # um cenário que quebra é ✗, os outros seguem
            saida.append({"nome": nome, "ok": False, "diferencas": [f"erro: {e}"]})
        progresso(("  ✓ " if saida[-1]["ok"] else "  ✗ ") + nome)
    difs = historico_protegido(bd.caminho)
    saida.append({"nome": "Histórico não pode ser editado nem apagado", "ok": not difs, "diferencas": difs})
    progresso("… Perfil Consulta")
    difs = consulta_bloqueada(bd.caminho, copia)
    saida.append({"nome": "Perfil Consulta bloqueado em todas as rotas de gravação", "ok": not difs, "diferencas": difs})
    return saida
