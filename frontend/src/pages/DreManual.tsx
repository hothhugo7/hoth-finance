import { useCallback, useEffect, useMemo, useState } from "react";
import { Save, Undo2 } from "lucide-react";
import { api, bonito, dinheiro, DreManualGrade, ErroApi, MESES_CURTOS, MESES_NOMES, valorBR } from "../api";
import { Carregando, Modal, useAviso } from "../components/ui";

/** DRE Manual pelo app: valores de competência digitados (faturamento da Curva ABC, CPV, copa e cozinha, taxas das
 *  maquininhas, pró-labore). Grade conta × mês; o que muda fica marcado com o valor anterior; grava só as células
 *  alteradas, com motivo, backup e Auditoria. Mês fechado pede confirmação. */
type Chave = `${string}|${number}`;
const k = (codigo: string, mes: number): Chave => `${codigo}|${mes}`;
const fmt = (v: number | null | undefined) => (v === null || v === undefined ? "" : `${v < 0 ? "−" : ""}${dinheiro(Math.abs(v))}`);

export function DreManual() {
  const avisar = useAviso();
  const [d, setD] = useState<DreManualGrade | null>(null);
  const [mud, setMud] = useState<Record<Chave, number | null>>({});
  const [editando, setEditando] = useState<Chave | null>(null);
  const [texto, setTexto] = useState("");
  const [revisar, setRevisar] = useState(false);
  const [motivo, setMotivo] = useState("");
  const [gravando, setGravando] = useState(false);
  const [pergunta, setPergunta] = useState("");

  const carregar = useCallback(async () => {
    try { setD(await api.dreManual()); setMud({}); } catch (e) { avisar("erro", (e as Error).message); }
  }, [avisar]);
  useEffect(() => { carregar(); }, [carregar]);

  const original = (codigo: string, mes: number) => d?.contas.find((c) => c.codigo === codigo)?.valores[mes - 1] ?? null;
  const valor = (codigo: string, mes: number) => (k(codigo, mes) in mud ? mud[k(codigo, mes)] : original(codigo, mes));
  const lista = useMemo(() => Object.entries(mud).map(([ch, v]) => { const [codigo, m] = ch.split("|"); return { codigo, mes: +m, valor: v }; }), [mud]);

  if (!d) return <Carregando texto="Carregando a DRE Manual…" />;

  const confirmarCelula = () => {
    if (!editando) return;
    const [codigo, m] = editando.split("|");
    const t = texto.trim();
    const v = t === "" ? null : valorBR(t.replace("−", "-"));
    if (t !== "" && v === null) { avisar("erro", "Valor inválido. Ex.: 856.381,63 ou -12.000,00"); return; }
    setMud((x) => {
      const n = { ...x };
      if ((v ?? null) === (original(codigo, +m) ?? null)) delete n[editando]; else n[editando] = v;
      return n;
    });
    setEditando(null);
  };

  const gravar = async (confirmar = false) => {
    setGravando(true);
    try {
      const r = await api.gravarDreManual({ alteracoes: lista, assinatura: d.assinatura, motivo, confirmar });
      avisar("ok", `DRE Manual: ${r.alterados} valor(es) gravado(s).`);
      setRevisar(false); setMotivo(""); await carregar();
    } catch (e) {
      if (e instanceof ErroApi && e.status === 409 && !confirmar) setPergunta(e.message);
      else avisar("erro", (e as Error).message);
    } finally { setGravando(false); }
  };

  const totalMes = (m: number) => d.contas.reduce((s, c) => s + (valor(c.codigo, m) ?? 0), 0);

  return (
    <div className="painel-caixa">
      <p className="nota">Valores de competência digitados na DRE (as contas com "Valor na DRE = Manual" no plano). Clique numa célula para alterar; vazio apaga. Mês fechado: até {MESES_NOMES[d.meses_fechados - 1]?.toLowerCase() ?? "—"}.</p>
      {lista.length > 0 && (
        <div className="barra-lote">
          <span><strong>{lista.length}</strong> alteração(ões) ainda não gravada(s)</span>
          <button className="botao discreto" onClick={() => setMud({})}><Undo2 size={14} /> Desfazer</button>
          <button className="botao primario" onClick={() => setRevisar(true)}><Save size={14} /> Revisar e gravar</button>
        </div>
      )}
      <div className="bloco">
        <div className="tabela-rolagem tabela-dre demo demo-fixas">
          <table className="tabela">
            <thead><tr><th>Conta</th>{MESES_CURTOS.map((n, i) => <th key={n} className="num" title={`${MESES_NOMES[i]}${i + 1 <= d.meses_fechados ? " (fechado)" : ""}`}>{n}{i + 1 <= d.meses_fechados ? "" : "*"}</th>)}</tr></thead>
            <tbody>
              {d.contas.map((c) => (
                <tr key={c.codigo} className="linha-conta">
                  <td title={`${c.codigo} ${bonito(c.conta)} · ${bonito(c.grupo)}`}><span className="demo-codigo">{c.codigo}</span> {bonito(c.conta)}</td>
                  {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => {
                    const ch = k(c.codigo, m);
                    const mudou = ch in mud;
                    return editando === ch ? (
                      <td key={m} className="num manual-editando">
                        <input className="campo manual-campo" autoFocus value={texto} onChange={(e) => setTexto(e.target.value)} onBlur={confirmarCelula}
                               onKeyDown={(e) => { if (e.key === "Enter") confirmarCelula(); if (e.key === "Escape") setEditando(null); }} />
                      </td>
                    ) : (
                      <td key={m} className={`num manual-celula ${mudou ? "manual-mudou" : ""}`} title={mudou ? `antes: ${fmt(original(c.codigo, m)) || "vazio"}` : "Clique para alterar"}
                          onClick={() => { setEditando(ch); setTexto(fmt(valor(c.codigo, m)).replace("−", "-")); }}>
                        {mudou && <small className="manual-antes">{fmt(original(c.codigo, m)) || "vazio"}</small>}
                        {fmt(valor(c.codigo, m)) || <span className="mudo">—</span>}
                      </td>
                    );
                  })}
                </tr>
              ))}
              <tr className="linha-resultado"><td>Total das contas manuais</td>{Array.from({ length: 12 }, (_, i) => <td key={i} className="num">{fmt(totalMes(i + 1)) || "—"}</td>)}</tr>
            </tbody>
          </table>
        </div>
      </div>

      {revisar && (
        <Modal titulo="Gravar a DRE Manual" aoFechar={() => setRevisar(false)}
               acoes={<><button className="botao" onClick={() => setRevisar(false)}>Voltar</button>
                 <button className="botao primario" disabled={gravando || motivo.trim().length < 3} onClick={() => gravar()}>{gravando ? "Gravando…" : "Gravar"}</button></>}>
          <table className="tabela"><tbody>
            {lista.map((a) => { const c = d.contas.find((x) => x.codigo === a.codigo)!; return (
              <tr key={k(a.codigo, a.mes)}><td>{bonito(c.conta)}</td><td>{MESES_NOMES[a.mes - 1]}</td>
                <td className="num mudo">{fmt(original(a.codigo, a.mes)) || "vazio"}</td><td>→</td><td className="num"><strong>{fmt(a.valor) || "vazio"}</strong></td></tr>); })}
          </tbody></table>
          <label className="nota lanc-form">Motivo <input className="campo" value={motivo} autoFocus onChange={(e) => setMotivo(e.target.value)} placeholder="ex.: faturamento da Curva ABC de outubro" /></label>
          <p className="nota">Antes de gravar é feito um backup; a alteração fica no histórico (Configurações → Histórico de alterações).</p>
        </Modal>
      )}
      {pergunta && (
        <Modal titulo="Mês fechado" aoFechar={() => setPergunta("")}
               acoes={<><button className="botao" onClick={() => setPergunta("")}>Voltar</button><button className="botao primario" onClick={() => { setPergunta(""); gravar(true); }}>Alterar mesmo assim</button></>}>
          <p>{pergunta}</p>
        </Modal>
      )}
    </div>
  );
}
