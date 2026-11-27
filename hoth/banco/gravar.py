"""Gravações no banco com a MESMA interface de `gravacao.PlanilhaEmUso`, para o app trocar de fonte sem mudar o resto.

Cada gravação: trava de gravador → BEGIN EXCLUSIVE → altera → linha de auditoria → COMMIT → integrity_check → espelho
(`Hoth.bkp.db`) atualizado pela API de backup do SQLite (temporário + troca). Erro antes do commit = nada muda.
"""
import datetime as dt
import getpass
import json
import os
import socket
import uuid
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from ..gravacao import PlanilhaOcupada
from ..texto import chave
from . import esquema, historico
from .importar import para_banco
from .ler import ler

VALIDADE_TRAVA = dt.timedelta(minutes=2)


def normalizar(v):
    """Como o Excel: número inteiro guardado como float volta inteiro (100.0 → 100). O resto não muda."""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def codigo_e_grupo(est, conta: str) -> tuple[str, str]:
    """As colunas Código e Grupo do lançamento, como as fórmulas da planilha: pela conta no plano."""
    if not conta:
        return "", ""
    c = next((x for x in est.contas if chave(x.nome) == chave(conta)), None)
    if not c:
        return "CONTA?", ""
    g = next((x for x in est.grupos if x.codigo == c.grupo), None)
    return c.codigo, (g.nome if g else "")


class _Conexao:
    """A conexão da gravação + `auditoria = (detalhe, linhas)` quando o texto só se sabe no fim (ex.: quantos entraram)."""
    def __init__(self, con):
        self._con, self.auditoria = con, None

    def __getattr__(self, nome):
        return getattr(self._con, nome)


TODAS = ("empresa", "grupo", "conta", "banco", "lancamento", "saldo_informado", "ajuste_dre", "orcamento", "dre_manual")


class BancoEmUso:
    ultimo_aviso = ""

    def __init__(self, caminho, espelho=None, manter_backups: int = 0):
        self.caminho = Path(caminho)
        self.espelho = Path(espelho) if espelho else self.caminho.with_name(self.caminho.stem + ".bkp.db")
        self.arquivo_trava = self.caminho.with_name(self.caminho.name + ".trava")
        self.pasta_fechamentos = self.espelho.parent / "Fechamentos"   # uma cópia do banco por mês fechado, junto do espelho
        self._dono = {"maquina": socket.gethostname(), "usuario": getpass.getuser(), "pid": os.getpid(),
                      "instancia": uuid.uuid4().hex}   # cada BancoEmUso é um gravador; a trava dura só a gravação
        from .. import acesso
        s = acesso.atual.get()   # quem entrou no app; sem sessão (scripts, testes): o usuário do Windows
        self.usuario, self.perfil = (s.nome, s.perfil) if s else (self._dono["usuario"], "admin")
        self.aviso_espelho = ""   # falha ao atualizar o espelho depois de gravar (o dado já está gravado)

    # ------------------------------------------------------------ trava de gravador
    def _trava_atual(self) -> dict | None:
        try:
            t = json.loads(self.arquivo_trava.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if dt.datetime.now() - dt.datetime.fromisoformat(t["desde"]) > VALIDADE_TRAVA:
            return None   # vencida (app fechado à força): libera
        return t

    def _minha(self, t: dict) -> bool:
        return all(t.get(k) == v for k, v in self._dono.items())

    def verificar_livre(self):
        if not self.caminho.exists():
            raise FileNotFoundError(self.caminho)
        t = self._trava_atual()
        if t and not self._minha(t):
            desde = dt.datetime.fromisoformat(t["desde"]).strftime("%H:%M")
            raise PlanilhaOcupada(f"Em uso por {t['usuario']} em {t['maquina']} desde {desde}. Tente de novo em instantes.")

    def travar(self):
        """Atômica: o arquivo da trava é criado com O_EXCL — de duas instâncias ao mesmo tempo, só uma cria."""
        self.verificar_livre()
        dados = json.dumps({**self._dono, "desde": dt.datetime.now().isoformat()}).encode("utf-8")
        for tentativa in range(2):
            try:
                fd = os.open(self.arquivo_trava, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                t = self._trava_atual()
                if tentativa == 0 and (t is None or self._minha(t)):   # vencida/ilegível ou minha: libera e tenta de novo
                    self.arquivo_trava.unlink(missing_ok=True)
                    continue
                if t is None:
                    raise PlanilhaOcupada("Em uso por outro gravador. Tente de novo em instantes.")
                desde = dt.datetime.fromisoformat(t["desde"]).strftime("%H:%M")
                raise PlanilhaOcupada(f"Em uso por {t['usuario']} em {t['maquina']} desde {desde}. Tente de novo em instantes.")
            with os.fdopen(fd, "wb") as f:
                f.write(dados)
            return

    def destravar(self):
        t = self._trava_atual()
        if t is None or self._minha(t):
            self.arquivo_trava.unlink(missing_ok=True)

    # ------------------------------------------------------------ leitura
    def ler(self):
        return ler(self.caminho)

    def contas(self) -> list[str]:
        return [c.nome for c in self.ler()[0].estrutura.contas if c.ativa]

    def ids_existentes(self) -> set:
        con = esquema.conectar(self.caminho, somente_leitura=True)
        try:
            return {r[0] for r in con.execute("select id from lancamento")}
        finally:
            con.close()

    def listar_backups(self) -> list[Path]:
        return [self.espelho] if self.espelho.exists() else []

    # ------------------------------------------------------------ backup (espelho único)
    def backup(self, motivo: str = "") -> Path:
        """Atualiza o espelho no lugar: cópia consistente para um temporário e troca de uma vez."""
        tmp = self.espelho.with_name("~" + self.espelho.name)
        tmp.unlink(missing_ok=True)
        origem = esquema.conectar(self.caminho, somente_leitura=True)
        destino = sqlite3.connect(tmp)
        try:
            origem.backup(destino)
        finally:
            destino.close()
            origem.close()
        os.replace(tmp, self.espelho)
        return self.espelho

    def _copiar_para(self, destino: Path) -> Path:
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_name("~" + destino.name)
        tmp.unlink(missing_ok=True)
        origem = esquema.conectar(self.caminho, somente_leitura=True)
        alvo = sqlite3.connect(tmp)
        try:
            origem.backup(alvo)
        finally:
            alvo.close()
            origem.close()
        os.replace(tmp, destino)
        return destino

    def copia_fechamento(self, ano: int, mes: int) -> Path:
        """`Fechamentos/Hoth fechamento AAAA-MM.db`: o banco como ficou ao fechar o mês (refechar substitui)."""
        return self._copiar_para(self.pasta_fechamentos / f"{self.caminho.stem} fechamento {int(ano)}-{int(mes):02d}.db")

    def listar_fechamentos(self) -> list[Path]:
        if not self.pasta_fechamentos.exists():
            return []
        return sorted(f for f in self.pasta_fechamentos.glob(f"{self.caminho.stem} fechamento *.db"))

    # ------------------------------------------------------------ gravação
    @contextmanager
    def _gravando(self, acao: str, detalhe: str, linhas, arquivo: str, tabelas: tuple = (), tela: str = ""):
        self.travar()
        con = esquema.conectar(self.caminho)
        try:
            esquema.migrar(con)
            con.isolation_level = None
            con.execute("begin exclusive")
            try:
                alvos = [(t, "", ()) if isinstance(t, str) else t for t in tabelas]   # "t" ou ("t", filtro, args)
                fotos = [historico.foto(con, *a) for a in alvos]
                pacote = _Conexao(con)
                yield pacote
                if pacote.auditoria:
                    detalhe, linhas = pacote.auditoria
                n = con.execute("select coalesce(max(ordem), -1) + 1 from auditoria").fetchone()[0]
                agora = para_banco(dt.datetime.now().replace(microsecond=0))
                itens = [i for a, f in zip(alvos, fotos) for i in historico.diferencas(a[0], f, historico.foto(con, *a))]
                historico.registrar(con, itens, quando=agora, usuario=self.usuario, perfil=self.perfil, acao=acao,
                                    tela=tela, motivo=detalhe, lote=n)
                con.execute("insert into auditoria values (?,?,?,?,?,?,?)",
                            (n, agora, acao, detalhe, linhas, arquivo, str(self.espelho)))
                con.execute("commit")
            except BaseException:
                con.execute("rollback")
                raise
            # daqui em diante o dado JÁ está gravado: uma falha vira aviso, não erro de gravação
            self.aviso_espelho = ""
            try:
                ok = con.execute("pragma integrity_check").fetchone()[0]
                if ok != "ok":
                    self.aviso_espelho = f"O banco não passou na verificação de integridade: {ok}"
            except sqlite3.Error as e:
                self.aviso_espelho = f"Não foi possível verificar a integridade: {e}"
        finally:
            con.close()
            self.destravar()
        if not self.aviso_espelho:   # espelho só de um banco íntegro
            try:
                self.backup(acao)
            except Exception as e:
                self.aviso_espelho = f"Gravado, mas o espelho não foi atualizado: {e}"
        BancoEmUso.ultimo_aviso = self.aviso_espelho   # a API cria um BancoEmUso por requisição

    # ------------------------------------------------------------ lançamentos (mesmas regras da PlanilhaEmUso)
    def _linha_nova(self, est, l: dict, ordem: int, agora) -> tuple:
        """O lançamento como a planilha o devolve depois de gravado (ver planilha_atual.ler e gravacao._acrescentar):
        textos vazios = "", valor 0 = 0.0, inteiro = int, ID e Documento como texto, Código/Grupo pelo plano."""
        conta = l.get("conta") or ""
        cod, grp = codigo_e_grupo(est, conta)
        valor = normalizar(l.get("valor")) or 0.0
        return (ordem, str(l.get("id") or ""), l.get("banco"), para_banco(l.get("data")), l.get("descricao") or "",
                str(l.get("documento") or ""), valor, conta, cod, grp, l.get("origem") or "", l.get("referencia") or "",
                l.get("observacao") or "", para_banco(agora))

    def _acrescentar(self, con, novos: list[dict]) -> tuple[int, int]:
        est = _ler_estrutura(con)
        existentes = {r[0] for r in con.execute("select id from lancamento") if r[0]}
        entrar = [l for l in novos if l["id"] not in existentes]
        n = con.execute("select coalesce(max(ordem), -1) + 1 from lancamento").fetchone()[0]
        agora = dt.datetime.now().replace(microsecond=0)
        con.executemany("insert into lancamento values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        [self._linha_nova(est, l, n + i, agora) for i, l in enumerate(entrar)])
        return len(entrar), len(novos) - len(entrar)

    def _gravar_saldos(self, con, saldos) -> list[str]:
        msgs = []
        atuais = {(chave(b), int(a or 0), int(m or 0)): s for b, a, m, s in con.execute("select banco, ano, mes, saldo from saldo_informado")}
        for s in saldos:
            k = (chave(s["banco"]), s["ano"], s["mes"])
            if k in atuais:
                if abs((atuais[k] or 0) - s["saldo"]) > 0.005:
                    msgs.append(f"{s['banco']} {s['mes']:02d}/{s['ano']}: já havia saldo informado {atuais[k]:.2f}; "
                                f"o extrato diz {s['saldo']:.2f} (não alterado)")
                continue
            n = con.execute("select coalesce(max(ordem), -1) + 1 from saldo_informado").fetchone()[0]
            con.execute("insert into saldo_informado values (?,?,?,?,?)", (n, s["banco"], s["ano"], s["mes"], normalizar(s["saldo"])))
            atuais[k] = s["saldo"]
            msgs.append(f"{s['banco']} {s['mes']:02d}/{s['ano']}: saldo inicial informado {s['saldo']:.2f}")
        return msgs

    def gravar_lancamentos(self, novos: list[dict], *, acao: str, detalhe: str, arquivo: str, saldos=()) -> dict:
        info = {}
        ids = json.dumps(sorted({str(l.get("id") or "") for l in novos}))
        with self._gravando(acao, detalhe, 0, arquivo, (("lancamento", "id in (select value from json_each(?))", (ids,)), "saldo_informado"), "Importação") as con:
            info["linhas_antes"] = con.execute("select count(*) from lancamento").fetchone()[0]
            info["gravados"], info["duplicados_ignorados"] = self._acrescentar(con, novos)
            info["saldos"] = self._gravar_saldos(con, saldos)
            dup = info["duplicados_ignorados"]
            con.auditoria = (detalhe + (f" ({dup} já existiam)" if dup else ""), info["gravados"])
        info["backup"] = self.espelho
        return info

    def substituir_lancamentos(self, remover: list[str], novos: list[dict], *, acao: str, detalhe: str, arquivo: str = "") -> dict:
        info = {}
        ids = json.dumps(sorted({str(x) for x in remover} | {str(l.get("id") or "") for l in novos}))
        with self._gravando(acao, detalhe, 0, arquivo, (("lancamento", "id in (select value from json_each(?))", (ids,)),), "Lançamentos") as con:
            alvo = sorted(set(remover))
            achados = {r[0] for r in con.execute("select id from lancamento") if r[0] in set(alvo)}
            faltam = set(alvo) - achados
            if faltam:
                raise ValueError("Lançamento não encontrado na planilha (já foi alterado?): " + ", ".join(sorted(faltam)))
            marcas = ",".join("?" * len(alvo))
            info["removidos"] = con.execute(f"delete from lancamento where id in ({marcas})", alvo).rowcount if alvo else 0
            info["gravados"], info["duplicados_ignorados"] = self._acrescentar(con, novos)
            con.auditoria = (detalhe, info["gravados"])
        info["backup"] = self.espelho
        return info

    EDITAVEIS = ("data", "descricao", "valor", "conta", "observacao", "documento")

    def editar_lancamento(self, id_: str, campos: dict, *, origem: str, acao: str, detalhe: str) -> dict:
        with self._gravando(acao, detalhe, 1, "", (("lancamento", "id = ?", (id_,)),), "Lançamentos") as con:
            linhas = [r[0] for r in con.execute("select ordem from lancamento where id = ?", (id_,))]
            if len(linhas) != 1:
                raise ValueError(f"Lançamento não encontrado na planilha (já foi alterado?): {id_}")
            sets, vals = [], []
            for campo, valor in campos.items():
                if campo not in self.EDITAVEIS:
                    raise ValueError(f"Campo não editável: {campo}")
                if campo == "data":
                    valor = para_banco(valor)
                elif campo == "documento":
                    valor = str(valor or "")
                elif campo == "valor":
                    valor = normalizar(valor) or 0.0
                else:
                    valor = "" if valor is None else valor
                sets.append(f"{campo} = ?")
                vals.append(valor)
            if "conta" in campos:
                cod, grp = codigo_e_grupo(_ler_estrutura(con), campos["conta"] or "")
                sets += ["codigo = ?", "grupo = ?"]
                vals += [cod, grp]
            if origem is not None:   # sem origem (ex.: só comentário): mantém a que estava
                sets.append("origem = ?")
                vals.append(origem)
            con.execute(f"update lancamento set {', '.join(sets)} where ordem = ?", (*vals, linhas[0]))
        return {"alterados": 1, "backup": self.espelho}

    def reclassificar(self, ids: list[str], conta: str, origem: str) -> dict:
        info = {}
        alvo_ids = json.dumps(sorted({str(x) for x in ids}))
        with self._gravando("Reclassificação", "", 0, "", (("lancamento", "id in (select value from json_each(?))", (alvo_ids,)),), "Lançamentos") as con:
            cod, grp = codigo_e_grupo(_ler_estrutura(con), conta or "")
            alvo = sorted(set(ids))
            marcas = ",".join("?" * len(alvo))
            n = con.execute(f"update lancamento set conta = ?, codigo = ?, grupo = ?, origem = ? where id in ({marcas})",
                            (conta or "", cod, grp, origem, *alvo)).rowcount if alvo else 0
            info["alterados"] = n
            con.auditoria = (f"{n} lançamentos para {conta or '(sem classificação)'}", n)
        info["backup"] = self.espelho
        return info


    # ------------------------------------------------------------ planejamento, DRE Manual, fechamento
    def _reescrever(self, tabela: str, linhas: list[tuple], acao: str, detalhe: str) -> Path:
        with self._gravando(acao, detalhe, len(linhas), "", (tabela,), {"ajuste_dre": "DRE", "orcamento": "Orçamento"}.get(tabela, "")) as con:
            con.execute(f"delete from {tabela}")
            if linhas:
                marcas = ",".join("?" * len(linhas[0]))
                con.executemany(f"insert into {tabela} values ({marcas})", linhas)
        return self.espelho

    def gravar_ajustes(self, ajustes: list[dict], *, detalhe: str) -> Path:
        n = normalizar
        return self._reescrever("ajuste_dre", [(i, n(a["ano"]), n(a["mes"]), a["conta"], a["tipo"], n(a["valor"]), a.get("motivo") or "")
                                               for i, a in enumerate(ajustes)], "Ajustes DRE", detalhe)

    def gravar_orcamento(self, linhas: list[dict], *, detalhe: str) -> Path:
        n = normalizar
        return self._reescrever("orcamento", [(i, n(o["ano"]), n(o["mes"]), o["conta"], n(o["valor"])) for i, o in enumerate(linhas)],
                                "Orçamento", detalhe)

    def gravar_dre_manual(self, alteracoes: list[dict], *, detalhe: str) -> dict:
        """Como a aba DRE Manual: uma linha por conta manual (ordem do plano) × 12 meses; None apaga a célula."""
        with self._gravando("DRE Manual", detalhe, len(alteracoes), "", ("dre_manual",), "DRE Manual") as con:
            ano = con.execute("select ano_base from empresa").fetchone()[0]
            manuais = [(c, nm) for c, nm in con.execute("select codigo, nome from conta where dre_manual = 1 order by rowid")]
            nome_por_cod = dict(manuais)
            vals = {(chave(c), int(m)): (c, v) for c, m, v in con.execute("select conta, mes, valor from dre_manual")}
            for a in alteracoes:
                cod = str(a["codigo"])
                if cod not in nome_por_cod:
                    raise ValueError(f"Conta {cod} não tem linha na aba DRE Manual")
                if not 1 <= int(a["mes"]) <= 12:
                    raise ValueError(f"Mês inválido: {a['mes']}")
                k = (chave(nome_por_cod[cod]), int(a["mes"]))
                if a["valor"] is None:
                    vals.pop(k, None)
                else:
                    vals[k] = (nome_por_cod[cod], normalizar(a["valor"]))
            linhas = []
            for _, nome in manuais:
                for m in range(1, 13):
                    if (chave(nome), m) in vals:
                        linhas.append((len(linhas), ano, m, nome, vals[(chave(nome), m)][1]))
            con.execute("delete from dre_manual")
            con.executemany("insert into dre_manual values (?,?,?,?,?)", linhas)
        return {"alterados": len(alteracoes), "backup": self.espelho}

    def definir_meses_fechados(self, n: int, *, acao: str, detalhe: str) -> dict:
        if not 0 <= int(n) <= 12:
            raise ValueError("Meses fechados precisa ficar entre 0 e 12.")
        info = {}
        with self._gravando(acao, detalhe, 0, "", ("empresa",), "Fechamento") as con:
            info["antes"] = int(con.execute("select meses_fechados from empresa").fetchone()[0] or 0)
            ano = con.execute("select ano_base from empresa").fetchone()[0]
            con.execute("update empresa set meses_fechados = ?", (int(n),))
        info["backup"] = self.espelho
        if int(n) > info["antes"]:   # fechou: guarda o banco como ficou (o mês já está fechado; falha vira aviso)
            try:
                info["copia_fechamento"] = self.copia_fechamento(ano, int(n))
            except Exception as e:
                self.aviso_espelho = f"Mês fechado, mas a cópia do fechamento não foi gravada: {e}"
                BancoEmUso.ultimo_aviso = self.aviso_espelho
        return info

    def reconstruir(self, conteudo, acao: str, detalhe: str, motivo: str = "alteracao do plano") -> Path:
        """Plano de contas / grupos / bancos mudaram: regrava tudo do `conteudo` (dados preservados) e recalcula
        Código/Grupo dos lançamentos pelo plano novo, como as fórmulas da planilha fariam."""
        from .importar import inserir_tudo
        with self._gravando(acao, detalhe, 0, "", TODAS, "Plano de contas") as con:
            for t in ("empresa", "grupo", "conta", "banco", "lancamento", "saldo_informado", "ajuste_dre", "orcamento", "dre_manual"):
                con.execute(f"delete from {t}")
            inserir_tudo(con, conteudo, regras_fixas=None, auditoria=False)
            est = conteudo.estrutura
            for ordem, conta in con.execute("select ordem, conta from lancamento").fetchall():
                cod, grp = codigo_e_grupo(est, conta or "")
                con.execute("update lancamento set codigo = ?, grupo = ? where ordem = ?", (cod, grp, ordem))
        return self.espelho

    def restaurar(self, backup) -> Path:
        """Volta o banco para o espelho (`backup`). O banco atual fica em `<nome>.antes-da-restauracao.db` (um só arquivo,
        substituído a cada restauração), para dar para desfazer."""
        import shutil
        backup = Path(backup)
        if not backup.exists():
            raise FileNotFoundError(backup)
        if backup.resolve() not in {b.resolve() for b in self.listar_backups()}:
            raise ValueError(f"Só é possível restaurar o espelho do banco, não {backup.name}.")
        self.travar()
        tmp = self.caminho.with_name("~" + self.caminho.name)
        try:
            shutil.copy2(backup, tmp)
            try:
                c = sqlite3.connect(tmp)
                try:
                    ok = c.execute("pragma integrity_check").fetchone()[0]
                    c.execute("select count(*) from lancamento").fetchone()
                finally:
                    c.close()
            except sqlite3.DatabaseError as e:
                raise ValueError(f"O espelho {backup.name} não é um banco válido: {e}") from e
            if ok != "ok":
                raise ValueError(f"O espelho {backup.name} não passou na verificação de integridade: {ok}")
            guarda = self.caminho.with_name(self.caminho.stem + ".antes-da-restauracao.db")
            shutil.copy2(self.caminho, guarda)
            con = esquema.conectar(tmp)
            try:
                esquema.migrar(con)
                # o histórico não volta no tempo: as linhas gravadas depois do espelho vêm do banco atual
                con.execute("attach database ? as atual", (str(self.caminho),))
                try:
                    if con.execute("select count(*) from atual.sqlite_master where name = 'historico'").fetchone()[0]:
                        con.execute("insert into historico select * from atual.historico"
                                    " where id > (select coalesce(max(id), 0) from main.historico) order by id")
                    con.commit()
                finally:
                    con.execute("detach database atual")
                n = con.execute("select coalesce(max(ordem), -1) + 1 from auditoria").fetchone()[0]
                agora = para_banco(dt.datetime.now().replace(microsecond=0))
                detalhe = f"Banco voltou para a versão {backup.name}"
                historico.registrar(con, [{"tabela": "banco", "chave": backup.name, "antes": None,
                                           "depois": {"espelho": backup.name, "guardado_em": guarda.name}}],
                                    quando=agora, usuario=self.usuario, perfil=self.perfil, acao="Restauração",
                                    tela="Versões", motivo=detalhe, lote=n)
                con.execute("insert into auditoria values (?,?,?,?,?,?,?)",
                            (n, agora, "Restauração", detalhe, 0, str(backup), str(guarda)))
                con.commit()
            finally:
                con.close()
            os.replace(tmp, self.caminho)
        finally:
            tmp.unlink(missing_ok=True)
            self.destravar()
        return guarda

    # ------------------------------------------------------------ regras fixas (mesmo formato do Regras fixas.json)
    def carregar_regras_fixas(self) -> dict:
        return {k: r.get("conta") for k, r in self.ler()[1].items()}

    def salvar_regra_fixa(self, chave_regra: str, nome: str, conta: str | None):
        acao = "Regra fixa removida" if conta is None else "Regra fixa"
        with self._gravando(acao, f"{chave_regra}: {nome} → {conta if conta is not None else '(removida)'}", 1, "", ("regra_fixa",), "Aprendizado") as con:
            regras = {k: json.loads(d) for k, d in con.execute("select chave, dados from regra_fixa")}
            if conta is None:
                regras.pop(chave_regra, None)
            else:
                campo = "descricao" if chave_regra.startswith("desc:") else "fornecedor"
                regras[chave_regra] = {campo: nome, "conta": conta}
            con.execute("delete from regra_fixa")
            con.executemany("insert into regra_fixa values (?,?,?)",
                            [(k, r.get("conta"), json.dumps(r, ensure_ascii=False)) for k, r in sorted(regras.items())])


def _ler_estrutura(con):
    """Grupos e contas da própria conexão (dentro da transação), para calcular Código/Grupo."""
    from ..estrutura import Conta, Estrutura, Grupo
    grupos = [Grupo(c, n, "", False, False) for c, n in con.execute("select codigo, nome from grupo order by ordem")]
    contas = [Conta(codigo=c, nome=n, grupo=g) for c, n, g in con.execute("select codigo, nome, grupo from conta order by rowid")]
    return Estrutura(grupos, contas, [])
