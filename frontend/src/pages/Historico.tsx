import { useCallback, useEffect, useState } from "react";
import { ArrowRight, ScrollText, Search } from "lucide-react";
import { api, HistoricoLog, LinhaHistorico } from "../api";
import { Carregando, ContaInput, DataInput, Modal, useAviso } from "../components/ui";

/** Configurações → Histórico de alterações: cada registro que mudou, quem mudou, quando e o antes → depois.
 *  Só leitura: o histórico do banco não pode ser editado nem apagado. */
const POR_PAGINA = 50;
const NOMES: Record<string, string> = {
  id: "ID", banco: "Banco", data: "Data", descricao: "Descrição", documento: "Documento", valor: "Valor", conta: "Conta",
  codigo: "Código", grupo: "Grupo", origem: "Origem", referencia: "Referência", observacao: "Comentário", importado_em: "Importado em",
  meses_fechados: "Meses fechados", ano: "Ano", mes: "Mês", tipo: "Tipo", motivo: "Motivo", saldo: "Saldo", chave: "Chave",
  fornecedor: "Fornecedor", dados: "Regra", espelho: "Espelho", guardado_em: "Banco anterior guardado em",
};
const TABELAS: Record<string, string> = {
  lancamento: "Lançamento", saldo_informado: "Saldo informado", ajuste_dre: "Ajuste DRE", orcamento: "Orçamento",
  dre_manual: "DRE Manual", empresa: "Empresa", regra_fixa: "Regra fixa", grupo: "Grupo", conta: "Conta", banco: "Banco",
};

const quando = (q: string) => {
  const [d, h = ""] = q.split("T");
  const [a, m, dia] = d.split("-");
  return `${dia}/${m}/${a} ${h.slice(0, 5)}`;
};
const DINHEIRO = new Set(["valor", "saldo", "saldo_inicial"]);
const valor = (v: unknown, campo = "") => {
  if (v === null || v === undefined || v === "") return <span className="mudo">vazio</span>;
  if (typeof v === "number") return DINHEIRO.has(campo)
    ? v.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : v.toLocaleString("pt-BR", { maximumFractionDigits: 2 });
  if (typeof v === "string" && /^\d{4}-\d{2}-\d{2}/.test(v)) return quando(v.length > 10 ? v : `${v}T`).trim();
  return String(v);
};
const tipoMudanca = (l: LinhaHistorico) => (l.origem === "planilha" ? "" : l.antes === null ? "incluído" : l.depois === null ? "excluído" : "alterado");

type Filtros = { de: string; ate: string; acao: string; usuario: string; conta: string; busca: string };
const VAZIO: Filtros = { de: "", ate: "", acao: "", usuario: "", conta: "", busca: "" };

export function Historico({ contas }: { contas: string[] }) {
  const avisar = useAviso();
  const [f, setF] = useState<Filtros>(VAZIO);
  const [busca, setBusca] = useState("");
  const [pagina, setPagina] = useState(1);
  const [dados, setDados] = useState<HistoricoLog | null>(null);
  const [erro, setErro] = useState("");
  const [carregando, setCarregando] = useState(true);
  const [aberto, setAberto] = useState<LinhaHistorico | null>(null);

  const carregar = useCallback(async () => {
    setCarregando(true);
    try { setDados(await api.historico({ ...f, pagina })); setErro(""); }
    catch (e) { setErro((e as Error).message); avisar("erro", (e as Error).message); }
    finally { setCarregando(false); }
  }, [f, pagina, avisar]);
  useEffect(() => { carregar(); }, [carregar]);
  useEffect(() => {
    const t = setTimeout(() => setF((x) => (x.busca === busca ? x : { ...x, busca })), 300);
    return () => clearTimeout(t);
  }, [busca]);
  useEffect(() => { setPagina(1); }, [f]);
  const mudar = (k: keyof Filtros, v: string) => setF((x) => ({ ...x, [k]: v }));
  const paginas = dados ? Math.max(1, Math.ceil(dados.total / POR_PAGINA)) : 1;
  const filtrado = JSON.stringify(f) !== JSON.stringify(VAZIO);

  return (
    <section className="pagina">
      <header className="pagina-cab">
        <div className="pagina-titulo"><h1>Histórico de alterações</h1>
          <p className="sub">Tudo o que mudou nos dados, por quem e quando, com o antes e o depois. O histórico não pode ser editado nem apagado.</p></div>
      </header>

      <div className="consulta-filtros">
        <label className="campo-busca consulta-busca"><Search size={15} aria-hidden="true" />
          <input value={busca} onChange={(e) => setBusca(e.target.value)} placeholder="ID, descrição, valor, motivo…" aria-label="Buscar no histórico" name="busca-historico" autoComplete="off" spellCheck={false} />
        </label>
        <div className="consulta-linha">
          <label className="nota">De <DataInput valor={f.de} aoMudar={(v) => mudar("de", v ?? "")} permitirVazio /></label>
          <label className="nota">até <DataInput valor={f.ate} aoMudar={(v) => mudar("ate", v ?? "")} permitirVazio /></label>
          <select className="campo" value={f.acao} onChange={(e) => mudar("acao", e.target.value)} aria-label="Ação">
            <option value="">Todas as ações</option>{dados?.acoes.map((a) => <option key={a}>{a}</option>)}
          </select>
          {!!dados?.usuarios.length && (
            <select className="campo" value={f.usuario} onChange={(e) => mudar("usuario", e.target.value)} aria-label="Usuário">
              <option value="">Todos os usuários</option>{dados.usuarios.map((u) => <option key={u}>{u}</option>)}
            </select>
          )}
          <div className="campo-conta-filtro"><ContaInput valor={f.conta} contas={contas} aoMudar={(v) => mudar("conta", v)} placeholder="Qualquer conta" /></div>
          {filtrado && <button className="botao pequeno" onClick={() => { setF(VAZIO); setBusca(""); }}>Limpar filtros</button>}
        </div>
      </div>

      {carregando && !dados && <Carregando texto="Lendo o histórico…" />}
      {erro && !dados && <div className="bloco historico-vazio"><p>Não foi possível ler o histórico.</p><button className="botao" onClick={carregar}>Tentar de novo</button></div>}
      {dados && (
        <div className={`bloco historico ${carregando ? "atualizando" : ""}`} aria-busy={carregando}>
          <div className="bloco-cab" aria-live="polite">{dados.total.toLocaleString("pt-BR")} alteraç{dados.total === 1 ? "ão" : "ões"}<small>mais recentes primeiro</small></div>
          {!dados.itens.length ? (
            <div className="historico-vazio"><ScrollText size={22} aria-hidden="true" /><p>{filtrado ? "Nenhuma alteração com esses filtros." : "Nenhuma alteração registrada ainda."}</p></div>
          ) : (
            <div className="tabela-rolagem">
              <table className="tabela tabela-historico">
                <thead><tr><th>Quando</th><th>Quem</th><th>Ação</th><th>Registro</th><th>Motivo</th></tr></thead>
                <tbody>
                  {dados.itens.map((l, n) => (
                    <tr key={`${l.id ?? "p"}-${n}`} tabIndex={0} className="clicavel" onClick={() => setAberto(l)}
                      onKeyDown={(e) => e.key === "Enter" && setAberto(l)} aria-label={`${l.acao} · ${l.chave} — abrir detalhe`}>
                      <td className="nowrap num-tab">{quando(l.quando)}</td>
                      <td className="nowrap">{l.origem === "planilha" ? <span className="selo-historico">planilha</span> : l.usuario}</td>
                      <td>{l.acao}{tipoMudanca(l) && <small className={`mudanca ${tipoMudanca(l)}`}>{tipoMudanca(l)}</small>}</td>
                      <td><strong className="registro">{l.chave}</strong>{l.tabela && <small className="mudo"> · {TABELAS[l.tabela] ?? l.tabela}</small>}</td>
                      <td className="mudo">{l.origem === "planilha" ? "" : l.motivo}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {paginas > 1 && (
            <div className="paginacao">
              <button className="botao" disabled={pagina <= 1} onClick={() => setPagina(pagina - 1)}>Anterior</button>
              <span>Página {pagina} de {paginas}</span>
              <button className="botao" disabled={pagina >= paginas} onClick={() => setPagina(pagina + 1)}>Próxima</button>
            </div>
          )}
        </div>
      )}

      {aberto && (
        <Modal titulo={`${aberto.acao} · ${aberto.chave}`} aoFechar={() => setAberto(null)}>
          <p className="nota historico-meta">
            {quando(aberto.quando)}{aberto.usuario && ` · ${aberto.usuario}`}{aberto.tela && ` · tela ${aberto.tela}`}
            {aberto.tabela && ` · ${TABELAS[aberto.tabela] ?? aberto.tabela}`}{aberto.origem === "planilha" && " · histórico da planilha"}
          </p>
          {aberto.motivo && aberto.origem === "app" && <p className="historico-motivo">{aberto.motivo}</p>}
          {aberto.origem === "planilha" ? (
            <p className="nota">Registro da aba Auditoria da planilha: ela guardava só a ação e o detalhe, sem o antes e o depois{aberto.lote ? ` (${aberto.lote} linha(s))` : ""}.</p>
          ) : (
            <table className="tabela tabela-antes-depois">
              <thead><tr><th>Campo</th><th>Antes</th><th aria-hidden="true"></th><th>Depois</th></tr></thead>
              <tbody>
                {[...new Set([...Object.keys(aberto.antes ?? {}), ...Object.keys(aberto.depois ?? {})])].map((c) => (
                  <tr key={c}>
                    <td className="mudo">{NOMES[c] ?? c}</td>
                    <td className="antes">{aberto.antes ? valor(aberto.antes[c], c) : <span className="mudo">—</span>}</td>
                    <td aria-hidden="true" className="seta"><ArrowRight size={13} aria-hidden="true" /></td>
                    <td className="depois">{aberto.depois ? valor(aberto.depois[c], c) : <span className="mudo">excluído</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Modal>
      )}
    </section>
  );
}
