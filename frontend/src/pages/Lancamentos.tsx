import { useAcesso } from "../acesso";
import { useCallback, useEffect, useState } from "react";
import { ArrowDown, ArrowUp, Pencil, Plus, Search, Tags, Trash2, X } from "lucide-react";
import { api, bonito, ConsultaLancamentos, dataBR, dinheiro, EdicaoLancamento, ErroApi, Lancamento, valorBR } from "../api";
import { Carregando, ContaInput, DataInput, Metrica, Modal, useAviso } from "../components/ui";
import { Comentario } from "../components/Comentario";

/** Consulta de lançamentos: achar um pagamento, um recebimento ou um estorno rápido (texto, valor, período, banco,
 *  entrada/saída, origem). Clique abre o detalhe. Lançamentos do Caixa Loja (manuais, colados do CONTROLE) podem ser
 *  corrigidos, excluídos ou incluídos aqui, com motivo; tudo vai para o histórico (Configurações → Versões e auditoria). */
const POR_PAGINA = 100;
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const reais = (v: number) => `${v < 0 ? "−" : ""}R$ ${dinheiro(Math.abs(v))}`;
type Filtros = { busca: string; banco: string; conta: string; pendentes: boolean; de: string | null; ate: string | null; vmin: string; vmax: string; tipo: string; origem: string; ordem: string; desc: boolean };
const VAZIO: Filtros = { busca: "", banco: "", conta: "", pendentes: false, de: null, ate: null, vmin: "", vmax: "", tipo: "", origem: "", ordem: "data", desc: true };

const PERIODOS: [string, () => [Date, Date]][] = [
  ["Hoje", () => [new Date(), new Date()]],
  ["7 dias", () => { const h = new Date(); const d = new Date(); d.setDate(h.getDate() - 6); return [d, h]; }],
  ["Este mês", () => { const h = new Date(); return [new Date(h.getFullYear(), h.getMonth(), 1), h]; }],
  ["Mês passado", () => { const h = new Date(); return [new Date(h.getFullYear(), h.getMonth() - 1, 1), new Date(h.getFullYear(), h.getMonth(), 0)]; }],
];

/** Filtros vindos do endereço (#/lancamentos?conta=…&de=…&ate=…), usados pela DFC para conferir uma conta. */
function filtrosDaUrl(): Filtros {
  const q = new URLSearchParams(window.location.hash.split("?")[1] ?? "");
  return { ...VAZIO, conta: q.get("conta") ?? "", de: q.get("de"), ate: q.get("ate"), busca: q.get("busca") ?? "" };
}

export function Lancamentos({ contas, bancos, aoMudar }: { contas: string[]; bancos: string[]; aoMudar: () => void }) {
  const { podeGravar } = useAcesso();
  const [f, setF] = useState<Filtros>(filtrosDaUrl);
  const [busca, setBusca] = useState(f.busca);
  const [pagina, setPagina] = useState(1);
  const [dados, setDados] = useState<ConsultaLancamentos | null>(null);
  const [marcados, setMarcados] = useState<Set<string>>(new Set());
  const [novaConta, setNovaConta] = useState("");
  const [confirmar, setConfirmar] = useState(false);
  const [gravando, setGravando] = useState(false);
  const [aberto, setAberto] = useState<Lancamento | "novo" | null>(null);
  const avisar = useAviso();

  const carregar = useCallback(async () => {
    try {
      const vmin = valorBR(f.vmin), vmax = valorBR(f.vmax);
      setDados(await api.lancamentos({
        busca: f.busca, banco: f.banco, conta: f.conta, pendentes: f.pendentes, de: f.de ?? "", ate: f.ate ?? "", tipo: f.tipo, origem: f.origem,
        ordem: f.ordem, desc: f.desc ? "true" : "false", ...(vmin !== null ? { vmin } : {}), ...(vmax !== null ? { vmax } : {}), pagina, por_pagina: POR_PAGINA,
      }));
    } catch (e) { avisar("erro", (e as Error).message); }
  }, [f, pagina, avisar]);
  useEffect(() => { carregar(); }, [carregar]);
  useEffect(() => {
    const t = setTimeout(() => setF((x) => (x.busca === busca ? x : { ...x, busca })), 350);
    return () => clearTimeout(t);
  }, [busca]);
  useEffect(() => { setPagina(1); setMarcados(new Set()); }, [f]);

  const mudar = <K extends keyof Filtros>(k: K, v: Filtros[K]) => setF((x) => ({ ...x, [k]: v }));
  const alternar = (id: string) => setMarcados((m) => { const n = new Set(m); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const todosMarcados = !!dados && dados.itens.length > 0 && dados.itens.every((l) => marcados.has(l.id));
  const ordenar = (c: string) => setF((x) => ({ ...x, ordem: c, desc: x.ordem === c ? !x.desc : c === "data" || c === "valor" }));
  const seta = (c: string) => (f.ordem === c ? (f.desc ? <ArrowDown size={11} /> : <ArrowUp size={11} />) : null);
  const filtrando = JSON.stringify({ ...f, ordem: "", desc: true }) !== JSON.stringify({ ...VAZIO, ordem: "", desc: true }) || !!busca;

  const reclassificar = async () => {
    setConfirmar(false);
    setGravando(true);
    try {
      const r = await api.reclassificar([...marcados], novaConta);
      avisar("ok", `${r.alterados} lançamentos agora em ${novaConta || "sem classificação"}`);
      setMarcados(new Set());
      aoMudar();
      await carregar();
    } catch (e) { avisar("erro", (e as Error).message); } finally { setGravando(false); }
  };
  const paginas = dados ? Math.max(1, Math.ceil(dados.total / POR_PAGINA)) : 1;

  return (
    <section className="pagina">
      <header className="pagina-cab">
        <div className="pagina-titulo">
          <h1>Lançamentos</h1>
          <p className="sub">Encontre um pagamento, um recebimento ou um estorno. Clique para ver o detalhe{podeGravar ? "; o Caixa Loja pode ser corrigido aqui." : "."}</p>
        </div>
        {podeGravar && <button className="botao" onClick={() => setAberto("novo")}><Plus size={15} /> Lançamento no {dados?.editavel_banco ?? "Caixa Loja"}</button>}
      </header>

      <div className="consulta-filtros">
        <label className="campo-busca consulta-busca"><Search size={15} />
          <input value={busca} onChange={(e) => setBusca(e.target.value)} placeholder="Fornecedor, cliente, descrição, documento, valor (ex.: 1.250,00)…" autoFocus />
        </label>
        <div className="consulta-linha">
          <label className="nota">De <DataInput valor={f.de} aoMudar={(v) => mudar("de", v)} permitirVazio /></label>
          <label className="nota">até <DataInput valor={f.ate} aoMudar={(v) => mudar("ate", v)} permitirVazio /></label>
          <div className="segmentos segmentos-pequenos">
            {PERIODOS.map(([t, p]) => <button key={t} onClick={() => { const [a, b] = p(); setF((x) => ({ ...x, de: iso(a), ate: iso(b) })); }}>{t}</button>)}
          </div>
          <div className="segmentos segmentos-pequenos">
            {([["", "Tudo"], ["entrada", "Entradas"], ["saida", "Saídas"]] as [string, string][]).map(([v, t]) => <button key={v} className={f.tipo === v ? "ativo" : ""} onClick={() => mudar("tipo", v)}>{t}</button>)}
          </div>
          <label className="nota">Valor <input className="campo campo-valor" value={f.vmin} placeholder="de" onChange={(e) => mudar("vmin", e.target.value)} />
            <input className="campo campo-valor" value={f.vmax} placeholder="até" onChange={(e) => mudar("vmax", e.target.value)} /></label>
        </div>
        <div className="consulta-linha">
          <select className="campo" value={f.banco} onChange={(e) => mudar("banco", e.target.value)}>
            <option value="">Todos os bancos</option>{bancos.map((b) => <option key={b}>{b}</option>)}
          </select>
          <div className="campo-conta-filtro"><ContaInput valor={f.conta} contas={contas} aoMudar={(v) => mudar("conta", v)} placeholder="Qualquer conta" /></div>
          <select className="campo" value={f.origem} onChange={(e) => mudar("origem", e.target.value)}>
            <option value="">Qualquer origem</option>{dados?.origens.map((o) => <option key={o}>{o}</option>)}
          </select>
          <label className="marcar"><input type="checkbox" checked={f.pendentes} onChange={(e) => mudar("pendentes", e.target.checked)} /> Só sem classificação</label>
          {filtrando && <button className="botao discreto" onClick={() => { setBusca(""); setF(VAZIO); }}><X size={14} /> Limpar filtros</button>}
        </div>
      </div>

      {dados && (
        <div className="grade-metricas grade-quatro">
          <Metrica rotulo="Lançamentos" valor={dados.total.toLocaleString("pt-BR")} detalhe={filtrando ? "no filtro" : "todos"} />
          <Metrica rotulo="Entradas" valor={reais(dados.entradas)} />
          <Metrica rotulo="Saídas" valor={reais(dados.saidas)} />
          <Metrica rotulo="Saldo do filtro" valor={reais(dados.soma)} tom={dados.soma < 0 ? "erro" : undefined} />
        </div>
      )}

      {marcados.size > 0 && (
        <div className="barra-lote">
          <Tags size={16} />
          <span><strong>{marcados.size}</strong> selecionados</span>
          <div className="lote-conta"><ContaInput valor={novaConta} contas={contas} aoMudar={setNovaConta} placeholder="Nova conta (vazio = sem classificação)" /></div>
          <button className="botao primario" disabled={gravando} onClick={() => setConfirmar(true)}>Reclassificar</button>
          <button className="botao discreto" onClick={() => setMarcados(new Set())}>Limpar seleção</button>
        </div>
      )}

      {!dados ? <Carregando /> : (
        <div className="bloco">
          <div className="tabela-rolagem tabela-consulta">
            <table className="tabela">
              <thead>
                <tr>
                  {podeGravar && <th><input type="checkbox" checked={todosMarcados} aria-label="Selecionar a página"
                             onChange={() => setMarcados((m) => { const n = new Set(m); dados.itens.forEach((l) => (todosMarcados ? n.delete(l.id) : n.add(l.id))); return n; })} /></th>}
                  <th className="ordenavel" onClick={() => ordenar("data")}>Data {seta("data")}</th>
                  <th className="ordenavel" onClick={() => ordenar("banco")}>Banco {seta("banco")}</th>
                  <th className="ordenavel" onClick={() => ordenar("descricao")}>Descrição {seta("descricao")}</th>
                  <th className="num ordenavel" onClick={() => ordenar("valor")}>Valor {seta("valor")}</th>
                  <th className="ordenavel" onClick={() => ordenar("conta")}>Conta {seta("conta")}</th>
                </tr>
              </thead>
              <tbody>
                {dados.itens.map((l) => (
                  <tr key={l.id} className={`linha-clicavel ${l.conta ? "" : "linha-pendente"} ${aberto !== "novo" && aberto?.id === l.id ? "selecionada" : ""}`} onClick={() => setAberto(l)}>
                    {podeGravar && <td onClick={(e) => e.stopPropagation()}><input type="checkbox" checked={marcados.has(l.id)} onChange={() => alternar(l.id)} aria-label={`Selecionar ${l.descricao}`} /></td>}
                    <td className="nowrap">{dataBR(l.data)}</td>
                    <td className="nowrap mudo">{l.banco}</td>
                    <td>{l.descricao}{l.observacao && <div className="mini">{l.observacao}</div>}</td>
                    <td className={`num nowrap ${l.valor < 0 ? "" : "pos"}`}>{reais(l.valor)}</td>
                    <td>{l.conta ? bonito(l.conta) : <span className="etiqueta etiqueta-pend">sem classificação</span>}</td>
                  </tr>
                ))}
                {!dados.itens.length && <tr><td colSpan={6} className="nota vazio">Nenhum lançamento com esses filtros.</td></tr>}
              </tbody>
            </table>
          </div>
          {paginas > 1 && (
            <div className="paginacao">
              <button className="botao" disabled={pagina <= 1} onClick={() => setPagina(pagina - 1)}>Anterior</button>
              <span>Página {pagina} de {paginas}</span>
              <button className="botao" disabled={pagina >= paginas} onClick={() => setPagina(pagina + 1)}>Próxima</button>
            </div>
          )}
        </div>
      )}

      {aberto && <PainelLancamento l={aberto === "novo" ? null : aberto} editavel={dados?.editavel_banco ?? "Caixa Loja"} contas={contas}
                                    aoFechar={() => setAberto(null)} aoGravar={async (fechar = true) => { if (fechar) setAberto(null); aoMudar(); await carregar(); }} />}

      {confirmar && (
        <Modal titulo="Reclassificar lançamentos" aoFechar={() => setConfirmar(false)}
               acoes={<><button className="botao" onClick={() => setConfirmar(false)}>Voltar</button>
                 <button className="botao primario" onClick={reclassificar}>Confirmar</button></>}>
          <p>{marcados.size} lançamentos passam para <strong>{novaConta || "sem classificação"}</strong>.</p>
          <p className="nota">Antes de gravar é feito um backup; a alteração fica no histórico (Configurações → Histórico de alterações).</p>
        </Modal>
      )}
    </section>
  );
}

/** Detalhe do lançamento (gaveta). No Caixa Loja: corrigir, excluir; `l = null` = lançamento novo. */
function PainelLancamento({ l, editavel, contas, aoFechar, aoGravar }: {
  l: Lancamento | null; editavel: string; contas: string[]; aoFechar: () => void; aoGravar: (fechar?: boolean) => Promise<void>;
}) {
  const avisar = useAviso();
  const pode = useAcesso().podeGravar && (!l || l.banco === editavel);
  const [editando, setEditando] = useState(!l);
  const [excluindo, setExcluindo] = useState(false);
  const [form, setForm] = useState({ data: l?.data ?? iso(new Date()), descricao: l?.descricao ?? "", valor: l ? dinheiro(l.valor) : "", conta: l?.conta ?? "", observacao: l?.observacao ?? "" });
  const [motivo, setMotivo] = useState("");
  const [pergunta, setPergunta] = useState<{ texto: string; acao: () => Promise<void> } | null>(null);
  const [ocupado, setOcupado] = useState(false);
  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === "Escape" && aoFechar();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [aoFechar]);

  const enviar = async (fn: (e: EdicaoLancamento) => Promise<{ detalhe: string }>, corpo: EdicaoLancamento) => {
    setOcupado(true);
    try {
      const r = await fn(corpo);
      avisar("ok", r.detalhe);
      await aoGravar();
    } catch (e) {
      if (e instanceof ErroApi && e.status === 409 && !corpo.confirmar) setPergunta({ texto: e.message, acao: () => enviar(fn, { ...corpo, confirmar: true }) });
      else avisar("erro", (e as Error).message);
    } finally { setOcupado(false); }
  };
  const gravar = () => {
    const v = valorBR(form.valor);
    if (v === null || !v) { avisar("erro", "Valor inválido (saída com sinal de menos, ex.: -150,00)."); return; }
    const corpo: EdicaoLancamento = { id: l?.id, data: form.data, descricao: form.descricao, valor: v, conta: form.conta, observacao: form.observacao, motivo };
    enviar(l ? api.editarLancamento : api.incluirLancamento, corpo);
  };
  const campo = (rotulo: string, valor: React.ReactNode) => valor ? <div className="lanc-campo"><span>{rotulo}</span><strong>{valor}</strong></div> : null;

  return (
    <>
      <div className="gaveta-fundo" onClick={aoFechar} />
      <aside className="gaveta" role="dialog" aria-label="Lançamento">
        <div className="gaveta-cab">
          <div><small className="mudo">{l ? `${l.banco} · ${dataBR(l.data)}` : `Novo lançamento no ${editavel}`}</small>
            <h3>{l ? l.descricao : "Lançamento manual"}</h3></div>
          <button className="icone" aria-label="Fechar" onClick={aoFechar}><X size={16} /></button>
        </div>
        <div className="gaveta-corpo">
          {l && !editando && (
            <>
              <div className={`lanc-valor ${l.valor < 0 ? "" : "pos"}`}>{reais(l.valor)}<small>{l.valor < 0 ? "saída" : "entrada"}</small></div>
              <div className="lanc-campos">
                {campo("Data", dataBR(l.data))}
                {campo("Banco", l.banco)}
                {campo("Conta", l.conta ? `${bonito(l.conta)}${l.codigo ? ` · ${l.codigo}` : ""}` : <span className="etiqueta etiqueta-pend">sem classificação</span>)}
                {campo("Grupo", l.grupo)}
                {campo("Documento", l.documento)}

                {campo("Origem", l.origem)}
                {campo("Referência", l.referencia)}
                {campo("Importado em", l.importado_em ? new Date(l.importado_em).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" }) : "")}
                {campo("ID", <code>{l.id}</code>)}
              </div>
              <div className="lanc-comentario"><span className="mudo">Comentário</span>
                <Comentario id={l.id} texto={l.observacao ?? ""} aoSalvar={() => { void aoGravar(false); }} /></div>
              {pode ? (
                <div className="lanc-acoes">
                  <button className="botao" onClick={() => setEditando(true)}><Pencil size={14} /> Corrigir</button>
                  <button className="botao discreto perigo" onClick={() => setExcluindo(true)}><Trash2 size={14} /> Excluir</button>
                </div>
              ) : <p className="nota">Lançamento de banco: vem do extrato e não é editado aqui. Para trocar só a conta, marque e use Reclassificar.</p>}
              {excluindo && (
                <div className="lanc-form">
                  <label className="nota">Motivo da exclusão <input className="campo" value={motivo} autoFocus onChange={(e) => setMotivo(e.target.value)} placeholder="ex.: lançado em duplicidade" /></label>
                  <div className="lanc-acoes">
                    <button className="botao" onClick={() => setExcluindo(false)}>Cancelar</button>
                    <button className="botao primario perigo" disabled={ocupado || motivo.trim().length < 3} onClick={() => enviar(api.excluirLancamento, { id: l.id, motivo })}><Trash2 size={14} /> Excluir</button>
                  </div>
                </div>
              )}
            </>
          )}
          {editando && (
            <div className="lanc-form">
              <label className="nota">Data <DataInput valor={form.data} aoMudar={(v) => setForm((x) => ({ ...x, data: v ?? x.data }))} /></label>
              <label className="nota">Descrição <input className="campo" value={form.descricao} onChange={(e) => setForm((x) => ({ ...x, descricao: e.target.value }))} /></label>
              <label className="nota">Valor <input className="campo" value={form.valor} placeholder="entrada 150,00 · saída -150,00" onChange={(e) => setForm((x) => ({ ...x, valor: e.target.value }))} /></label>
              <label className="nota">Conta <ContaInput valor={form.conta} contas={contas} aoMudar={(v) => setForm((x) => ({ ...x, conta: v }))} placeholder="Conta do plano" /></label>
              <label className="nota">Observação <input className="campo" value={form.observacao} onChange={(e) => setForm((x) => ({ ...x, observacao: e.target.value }))} /></label>
              <label className="nota">Motivo {l ? "da correção" : "do lançamento"} <input className="campo" value={motivo} onChange={(e) => setMotivo(e.target.value)} placeholder="fica no histórico de alterações" /></label>
              <div className="lanc-acoes">
                {l && <button className="botao" onClick={() => setEditando(false)}>Cancelar</button>}
                <button className="botao primario" disabled={ocupado || motivo.trim().length < 3} onClick={gravar}>{l ? "Gravar correção" : "Incluir lançamento"}</button>
              </div>
              <p className="nota">Antes de gravar é feito um backup; a alteração (antes → depois e o motivo) fica em Configurações → Histórico de alterações.</p>
            </div>
          )}
        </div>
      </aside>
      {pergunta && (
        <Modal titulo="Confirmar" aoFechar={() => setPergunta(null)}
               acoes={<><button className="botao" onClick={() => setPergunta(null)}>Voltar</button>
                 <button className="botao primario" onClick={() => { const a = pergunta.acao; setPergunta(null); a(); }}>Confirmar</button></>}>
          <p>{pergunta.texto}</p>
        </Modal>
      )}
    </>
  );
}
