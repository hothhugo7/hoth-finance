import { useCallback, useEffect, useRef, useState } from "react";
import { CheckCircle2, ChevronLeft, ChevronRight, CircleDashed, FileUp, FolderOpen, TriangleAlert } from "lucide-react";
import { api, bonito, CartaoCentral, Central, dinheiro, ErroApi, MESES_NOMES } from "../api";
import { Carregando, Modal, useAviso } from "../components/ui";

/** Central de relatórios do fechamento: um cartão por relatório, com área para arrastar o arquivo. Importar lê os
 *  números, arquiva na pasta do mês (nome padrão; a versão anterior vai para .anteriores) e gera propostas para a
 *  DRE Manual — que só mudam quando o usuário aplica. */
const fmt = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${v < 0 ? "−" : ""}${dinheiro(Math.abs(v))}`);
const quando = (iso: string) => new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
const GRUPOS = ["Vendas e estoque", "Cartões", "Consumo", "Bancos", "Contas a pagar"];

type LinhaConc = { id: string; data: string; descricao: string; valor: number };
type Conciliacao = { bate: boolean; extrato: { quantidade: number; total: number }; app: { quantidade: number; total: number };
                     faltam_no_app: LinhaConc[]; so_no_app: LinhaConc[]; faturas: { data: string; valor: number; itens: number }[] };

function Lista({ titulo, itens }: { titulo: string; itens: LinhaConc[] }) {
  return (
    <details className="central-lista">
      <summary>{titulo}</summary>
      <ul>{itens.map((l) => <li key={l.id}><span>{l.data.split("-").reverse().join("/")}</span><span>{l.descricao}</span><strong>{fmt(l.valor)}</strong></li>)}</ul>
    </details>);
}

function Resumo({ c }: { c: CartaoCentral }) {
  const r = c.importado?.resumo;
  if (!r) return null;
  if (c.id.startsWith("curva_")) return <span>Venda {fmt(r.venda)} · CMV {fmt(r.cmv)} · {r.produtos} produtos</span>;
  if (c.id === "cfop") return (
    <span>Revenda ({(r.cfops_revenda as string[]).join(", ")}): <strong>{fmt(r.total)}</strong>
      <small className="central-sub">{Object.entries(r.por_cfop as Record<string, number>).map(([k, v]) =>
        `${k} ${fmt(v)}${(r.cfops_revenda as string[]).includes(k) ? "" : " (fora)"}`).join(" · ")}</small></span>);
  if (c.id === "rede") return (
    <span>MDR descontado: <strong>{fmt(r.tarifa)}</strong> · {r.lancamentos} parcelas
      {(r.ajustes as { motivo: string; valor: number | null }[]).length > 0 &&
        <small className="central-sub">Ajustes (só informativo): {(r.ajustes as { motivo: string; valor: number | null }[]).map((a) => `${a.motivo} ${fmt(a.valor)}`).join(" · ")}</small>}</span>);
  if (c.id === "cielo") return (
    <span>Taxas: <strong>{fmt(r.tarifa)}</strong> · {r.lancamentos} lançamentos
      {r.aluguel > 0 && <small className="central-sub">Aluguel de máquina (só informativo): {fmt(r.aluguel)}</small>}
      {r.alerta && <small className="central-sub alerta"><TriangleAlert size={12} aria-hidden="true" /> {r.alerta}</small>}</span>);
  if (c.id === "fichas") return (
    <span>{(r.fichas as { ficha: number; baixadas: number }[]).length} fichas
      <small className="central-sub">{(r.fichas as { ficha: number; baixadas: number }[]).slice().sort((a, b) => a.ficha - b.ficha)
        .map((f) => `Ficha ${String(f.ficha).padStart(2, "0")} ${fmt(f.baixadas)}`).join(" · ")}</small></span>);
  if (c.id === "santander") {
    const k = r.conciliacao as Conciliacao | undefined;
    const br = (iso: string) => iso.split("-").reverse().slice(0, 2).join("/");
    return (
      <span>{(r.partes as { nome: string; linhas: number }[]).length} partes · {r.quantidade} lançamentos · {r.de && `${br(r.de)} a ${br(r.ate)}`}
        <small className="central-sub">{(r.partes as { nome: string; linhas: number }[]).map((p) => `${p.nome} (${p.linhas})`).join(" · ")}
          {r.sobrepostas > 0 && ` · ${r.sobrepostas} linha(s) repetida(s) na emenda, contadas uma vez`}</small>
        {k?.faturas?.map((f) => <small key={f.data} className="central-sub">Fatura do cartão de {br(f.data)} ({fmt(f.valor)}) = {f.itens} itens no app</small>)}
        {k && (k.bate
          ? <small className="central-sub central-bate"><CheckCircle2 size={12} aria-hidden="true" /> Bate com o app: {k.app.quantidade} lançamentos, {fmt(k.app.total)}</small>
          : <span className="central-concilia">
              <small className="central-sub alerta"><TriangleAlert size={12} aria-hidden="true" /> Não bate — extrato {k.extrato.quantidade} ({fmt(k.extrato.total)}) × app {k.app.quantidade} ({fmt(k.app.total)})</small>
              {k.faltam_no_app.length > 0 && <Lista titulo={`Faltam no app (${k.faltam_no_app.length})`} itens={k.faltam_no_app} />}
              {k.so_no_app.length > 0 && <Lista titulo={`Só no app (${k.so_no_app.length})`} itens={k.so_no_app} />}
            </span>)}
      </span>);
  }
  return <span>{c.importado!.arquivos.length} arquivo{c.importado!.arquivos.length > 1 ? "s" : ""} arquivado{c.importado!.arquivos.length > 1 ? "s" : ""}</span>;
}

function Cartao({ c, mes, aoImportar }: { c: CartaoCentral; mes: number; aoImportar: () => void }) {
  const avisar = useAviso();
  const input = useRef<HTMLInputElement>(null);
  const [sobre, setSobre] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState("");

  const enviar = async (lista: FileList | null) => {
    const arquivos = Array.from(lista ?? []);
    if (!arquivos.length || enviando) return;
    if (!c.multiplo && arquivos.length > 1) { setErro("Envie um arquivo só."); return; }
    const ruim = arquivos.find((a) => !c.ext.some((e) => a.name.toLowerCase().endsWith(e)));
    if (ruim) { setErro(`${ruim.name}: este cartão aceita ${c.ext.join(", ")}.`); return; }
    setEnviando(true); setErro("");
    try {
      const r = await api.centralImportar(mes, c.id, arquivos);
      avisar("ok", r.detalhe);
      if (r.aviso) avisar(r.aviso.includes("não") ? "erro" : "ok", r.aviso);
      aoImportar();
    } catch (e) { setErro((e as Error).message); }
    finally { setEnviando(false); if (input.current) { input.current.value = ""; input.current.blur(); } }
  };

  const feito = !!c.importado;
  return (
    <article className={`central-cartao ${feito ? "feito" : ""}`}>
      <header>
        {feito ? <CheckCircle2 size={16} className="central-ok" aria-label="Importado" />
               : <CircleDashed size={16} className="central-pend" aria-label="Pendente" />}
        <h3>{c.titulo}</h3>
        {c.obrigatorio && !feito && <span className="central-tag">obrigatório</span>}
      </header>
      <p className="central-desc">{c.descricao}</p>
      {feito && (
        <div className="central-resumo">
          <Resumo c={c} />
          <small className="central-meta">{quando(c.importado!.importado_em)}{c.importado!.usuario ? ` · ${c.importado!.usuario}` : ""} · {c.subpasta}</small>
        </div>
      )}
      <label className={`central-drop ${sobre ? "sobre" : ""} ${enviando ? "enviando" : ""}`}
             onDragOver={(e) => { e.preventDefault(); setSobre(true); }} onDragLeave={() => setSobre(false)}
             onDrop={(e) => { e.preventDefault(); setSobre(false); enviar(e.dataTransfer.files); }}>
        <input ref={input} type="file" accept={c.ext.join(",")} multiple={c.multiplo} disabled={enviando}
               onChange={(e) => enviar(e.target.files)} />
        <FileUp size={14} aria-hidden="true" />
        <span>{enviando ? "Lendo e arquivando…" : feito ? `Substituir${c.multiplo ? " (todos juntos)" : ""}` : `Arraste ${c.multiplo ? "os arquivos" : "o arquivo"} ou clique`}</span>
        <small>{c.ext.join(" ")}</small>
      </label>
      {erro && <p className="central-erro" role="alert">{erro}</p>}
    </article>
  );
}

export function CentralRelatorios({ aoGravar }: { aoGravar?: () => void }) {
  const avisar = useAviso();
  const [mes, setMes] = useState<number | undefined>(undefined);
  const [d, setD] = useState<Central | null>(null);
  const [erro, setErro] = useState("");
  const [marcadas, setMarcadas] = useState<Set<string>>(new Set());
  const [revisar, setRevisar] = useState(false);
  const [gravando, setGravando] = useState(false);
  const [pergunta, setPergunta] = useState("");
  const [gerandoSetor, setGerandoSetor] = useState(false);

  const ler = useCallback(() => {
    api.central(mes).then((x) => {
      setD(x); setErro("");
      setMarcadas(new Set(x.propostas.filter((p) => Math.abs(p.diferenca) >= 0.01).map((p) => p.codigo)));
    }).catch((e) => setErro((e as Error).message));
  }, [mes]);
  useEffect(() => { ler(); }, [ler]);

  if (erro) return <div className="pagina painel-caixa"><p className="nota">Não foi possível abrir a central: {erro}</p></div>;
  if (!d) return <Carregando texto="Abrindo os relatórios do mês…" />;

  const aplicaveis = d.propostas.filter((p) => marcadas.has(p.codigo) && Math.abs(p.diferenca) >= 0.01);
  const aplicar = async (confirmar = false) => {
    setGravando(true);
    try {
      const r = await api.gravarDreManual({ alteracoes: aplicaveis.map((p) => ({ codigo: p.codigo, mes: d.mes, valor: p.proposto })),
                                            assinatura: d.assinatura, motivo: `Central de relatórios — ${MESES_NOMES[d.mes - 1]}`, confirmar });
      avisar("ok", `DRE Manual atualizada: ${r.alterados} conta(s).`);
      setRevisar(false); ler(); aoGravar?.();
    } catch (e) {
      if (e instanceof ErroApi && e.status === 409) { setRevisar(false); setPergunta(e.message); }
      else avisar("erro", (e as Error).message);
    } finally { setGravando(false); }
  };
  const gerarSetor = async () => {
    setGerandoSetor(true);
    try { const r = await api.centralSetores(d.mes); avisar(r.detalhe.endsWith("atualizado.") ? "ok" : "erro", r.detalhe); ler(); }
    catch (e) { avisar("erro", (e as Error).message); } finally { setGerandoSetor(false); }
  };
  const trocar = (codigo: string) => setMarcadas((s) => { const n = new Set(s); n.has(codigo) ? n.delete(codigo) : n.add(codigo); return n; });

  return (
    <div className="pagina painel-caixa central">
      <div className="central-topo">
        <div className="central-mes">
          <button className="botao discreto" aria-label="Mês anterior" disabled={d.mes <= 1} onClick={() => setMes(d.mes - 1)}><ChevronLeft size={16} /></button>
          <strong>{MESES_NOMES[d.mes - 1]} {d.ano}</strong>
          <button className="botao discreto" aria-label="Próximo mês" disabled={d.mes >= 12} onClick={() => setMes(d.mes + 1)}><ChevronRight size={16} /></button>
          {d.fechado && <span className="central-tag">mês fechado</span>}
        </div>
        <p className="nota central-pasta"><FolderOpen size={14} aria-hidden="true" /> {d.pasta || "a pasta do mês é criada na primeira importação"}</p>
        <p className={`nota ${d.faltando.length ? "" : "checklist-ok"}`}>
          {d.faltando.length ? `Faltam ${d.faltando.length} obrigatórios: ${d.faltando.join(", ")}.` : "Todos os relatórios obrigatórios importados."}
        </p>
        {d.erro_pasta && <p className="central-erro" role="alert">{d.erro_pasta}</p>}
      </div>

      <section className="bloco">
        <div className="bloco-cab"><span>Propostas para a DRE Manual</span><small>{MESES_NOMES[d.mes - 1]}</small></div>
        {d.propostas.length === 0 ? (
          <div className="bloco-corpo"><p className="nota">Importe a Curva ABC Geral, a Entrada por CFOP, os extratos das maquininhas e as fichas de consumo para ver as propostas.</p></div>
        ) : (
          <div className="tabela-rolagem">
            <table className="tabela">
              <thead><tr><th aria-label="Aplicar" /><th>Conta</th><th className="num">Atual</th><th className="num">Proposto</th><th className="num">Diferença</th><th>De onde veio</th></tr></thead>
              <tbody>
                {d.propostas.map((p) => {
                  const igual = Math.abs(p.diferenca) < 0.01;
                  return (
                    <tr key={p.codigo} className={igual ? "mudo" : ""}>
                      <td><input type="checkbox" checked={!igual && marcadas.has(p.codigo)} disabled={igual} onChange={() => trocar(p.codigo)} aria-label={`Aplicar ${bonito(p.conta)}`} /></td>
                      <td>{bonito(p.conta)}</td>
                      <td className="num">{fmt(p.atual)}</td>
                      <td className="num"><strong>{fmt(p.proposto)}</strong></td>
                      <td className="num">{igual ? "igual" : fmt(p.diferenca)}</td>
                      <td className="mudo">{p.origem}</td>
                    </tr>);
                })}
              </tbody>
            </table>
          </div>
        )}
        {d.propostas.length > 0 && (
          <div className="bloco-corpo central-aplicar">
            <button className="botao primario" disabled={!aplicaveis.length} onClick={() => setRevisar(true)}>Aplicar na DRE Manual ({aplicaveis.length})</button>
            <small className="nota">Nada muda na DRE até você aplicar. Fica no histórico com o valor anterior.</small>
          </div>
        )}
      </section>

      {GRUPOS.map((g) => {
        const cartoes = d.cartoes.filter((c) => c.grupo === g);
        return cartoes.length ? (
          <section key={g} className="central-grupo">
            <h2>{g}</h2>
            {g === "Vendas e estoque" && d.setores.curvas && (
              <div className={`central-setor ${d.setores.gerado && d.setores.ok !== false ? "ok" : "pend"}`}>
                {d.setores.gerado && d.setores.ok !== false
                  ? <span><CheckCircle2 size={14} aria-hidden="true" /> Desempenho por setor de {MESES_NOMES[d.mes - 1].toLowerCase()} gerado com as 4 Curvas ABC.</span>
                  : <span><TriangleAlert size={14} aria-hidden="true" /> {d.setores.texto || `Desempenho por setor de ${MESES_NOMES[d.mes - 1].toLowerCase()} ainda não gerado.`}</span>}
                <button className="botao" disabled={gerandoSetor} onClick={gerarSetor}>
                  {gerandoSetor ? "Gerando…" : d.setores.gerado ? "Gerar de novo" : "Gerar agora"}
                </button>
              </div>
            )}
            <div className="central-grade">{cartoes.map((c) => <Cartao key={c.id} c={c} mes={d.mes} aoImportar={ler} />)}</div>
          </section>) : null;
      })}

      {revisar && (
        <Modal titulo="Aplicar na DRE Manual" aoFechar={() => setRevisar(false)}
               acoes={<><button className="botao" onClick={() => setRevisar(false)}>Voltar</button>
                 <button className="botao primario" disabled={gravando} onClick={() => aplicar()}>{gravando ? "Gravando…" : "Aplicar"}</button></>}>
          <table className="tabela"><tbody>
            {aplicaveis.map((p) => <tr key={p.codigo}><td>{bonito(p.conta)}</td><td className="num mudo">{fmt(p.atual)}</td><td>→</td><td className="num"><strong>{fmt(p.proposto)}</strong></td></tr>)}
          </tbody></table>
          <p className="nota">Motivo no histórico: “Central de relatórios — {MESES_NOMES[d.mes - 1]}”. Antes de gravar é feito um backup.</p>
        </Modal>
      )}
      {pergunta && (
        <Modal titulo="Mês fechado" aoFechar={() => setPergunta("")}
               acoes={<><button className="botao" onClick={() => setPergunta("")}>Voltar</button>
                 <button className="botao primario" onClick={() => { setPergunta(""); aplicar(true); }}>Alterar mesmo assim</button></>}>
          <p>{pergunta}</p>
        </Modal>
      )}
    </div>
  );
}
