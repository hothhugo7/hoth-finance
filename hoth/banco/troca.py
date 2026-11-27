"""A troca da fonte: planilha → banco de dados (só com a aprovação do usuário) e o caminho de volta.

Condições: o relatório de validação mais recente está todo ✓, é da mesma planilha e a planilha não mudou desde ele
(mesmo hash). A troca: congela uma cópia da planilha (somente leitura; a oficial fica onde está, intocada), guarda o
banco que já existir, gera o banco oficial da planilha (os usuários são mantidos), confere planilha × banco (se não der
ok, desfaz e recusa), atualiza o espelho e muda `"fonte"` para `"banco"` no hoth.json deste computador.
"""
import datetime as dt
import os
import shutil
import stat
from pathlib import Path

from .. import config
from . import esquema, historico
from .importar import hash_arquivo
from .relatorio import listar_relatorios


def _gerar_padrao(planilha, banco):
    from .validacao import gerar
    gerar(Path(planilha), Path(banco))


def _conferir_padrao(planilha, banco):
    from .validacao import conferir_arquivos
    return conferir_arquivos(Path(planilha), Path(banco))


def _config_gravavel() -> bool:
    """A troca grava `"fonte"` no hoth.json deste computador: confere ANTES de mexer em qualquer coisa."""
    arq = config.arquivo_local()
    teste = arq.with_name(arq.name + ".teste")
    try:
        teste.write_text("ok", encoding="utf-8")
        teste.unlink()
        return True
    except OSError:
        return False


def _sem_sobras(banco: Path):
    for ext in ("-wal", "-shm", "-journal"):
        banco.with_name(banco.name + ext).unlink(missing_ok=True)


def pode_trocar(planilha, pasta_relatorios) -> dict:
    planilha = Path(planilha)
    motivos = []
    if not _config_gravavel():
        motivos.append(f"Sem permissão para gravar a configuração ({config.arquivo_local()}).")
    lista = listar_relatorios(pasta_relatorios)
    if not lista:
        motivos.append("Gere o relatório de validação primeiro.")
    else:
        r = lista[0]
        if not r["ok"]:
            motivos.append("O último relatório de validação tem diferenças.")
        if Path(r["planilha"]).resolve() != planilha.resolve():
            motivos.append("O último relatório é de outra planilha.")
        elif not planilha.exists() or hash_arquivo(planilha) != r["hash_planilha"]:
            motivos.append("A planilha mudou depois do último relatório: gere o relatório de novo.")
    return {"ok": not motivos, "motivos": motivos, "relatorio": lista[0] if lista else None}


def _registrar(banco: Path, acao: str, detalhe: str, depois: dict):
    from .. import acesso
    s = acesso.atual.get()
    con = esquema.conectar(banco)
    try:
        esquema.migrar(con)
        agora = dt.datetime.now().replace(microsecond=0).isoformat()
        historico.registrar(con, [{"tabela": "banco", "chave": banco.name, "antes": None, "depois": depois}], quando=agora,
                            usuario=s.nome if s else os.environ.get("USERNAME", ""), perfil=s.perfil if s else "admin",
                            acao=acao, tela="Banco de dados", motivo=detalhe, lote=None)
        con.commit()
    finally:
        con.close()


def trocar(planilha, banco, espelho, pasta_relatorios, *, gerar=_gerar_padrao, conferir=_conferir_padrao) -> dict:
    planilha, banco, espelho = Path(planilha), Path(banco), Path(espelho)
    p = pode_trocar(planilha, pasta_relatorios)
    if not p["ok"]:
        raise ValueError(" ".join(p["motivos"]))
    carimbo = dt.datetime.now().strftime("%Y-%m-%d %H%M%S")   # cada troca guarda as suas cópias (nada é sobrescrito)
    n = 1
    while planilha.with_name(f"Planilha congelada {carimbo}.xlsx").exists():
        n += 1
        carimbo = dt.datetime.now().strftime("%Y-%m-%d %H%M%S") + f" ({n})"
    congelada = planilha.with_name(f"Planilha congelada {carimbo}.xlsx")
    shutil.copy2(planilha, congelada)
    if hash_arquivo(congelada) != p["relatorio"]["hash_planilha"]:    # salvaram a planilha depois do relatório
        congelada.unlink(missing_ok=True)
        raise ValueError("A planilha mudou depois do último relatório: gere o relatório de novo.")
    os.chmod(congelada, stat.S_IREAD)                      # somente leitura
    anterior = banco.with_name(f"{banco.stem}.antes-da-troca {carimbo}.db")
    havia = banco.exists()
    if havia:
        shutil.copy2(banco, anterior)                      # guarda; e a importação mantém os usuários dele
    from .gravar import BancoEmUso
    try:
        # o banco vem da CÓPIA congelada — exatamente os bytes que o relatório validou
        _sem_sobras(banco)
        gerar(congelada, banco)
        r = conferir(congelada, banco)
        if not r.get("ok"):
            raise ValueError("A conferência planilha × banco não deu igual na troca; nada foi trocado.")
        BancoEmUso(banco, espelho).backup("troca")
        _registrar(banco, "Troca para o banco de dados", f"Fonte passou a ser o banco, gerado de {planilha.name}",
                   {"planilha_congelada": congelada.name, "relatorio": p["relatorio"]["arquivo"]})
        BancoEmUso(banco, espelho).backup("troca")        # espelho já com a linha da troca
        config.salvar({"fonte": "banco"})
    except Exception:
        _sem_sobras(banco)
        if havia:
            shutil.copy2(anterior, banco)
        else:
            banco.unlink(missing_ok=True)
        raise
    return {"planilha_congelada": str(congelada), "banco": str(banco), "banco_anterior": str(anterior) if havia else None}


def voltar_para_planilha(banco) -> dict:
    """Volta a usar a planilha (o banco fica como está, para consulta ou para trocar de novo)."""
    banco = Path(banco)
    if banco.exists():
        _registrar(banco, "Volta para a planilha", "Fonte voltou a ser a planilha", {"fonte": "planilha"})
    config.salvar({"fonte": "planilha"})
    return {"fonte": "planilha"}
