import { useAcesso } from "../acesso";
import { useCallback, useEffect, useState } from "react";
import { ChevronDown, CircleCheck, LockKeyhole, TriangleAlert, X } from "lucide-react";
import { api, ErroApi, MESES_NOMES, SituacaoFechamento, valorCurto } from "../api";
import { Modal, useAviso } from "./ui";

/** Fechamento do mês no Painel: uma faixa discreta de uma linha ("Outubro em aberto · 1 ponto para conferir").
 *  As pendências abrem ao clicar (cada uma leva à tela que resolve). O × recolhe a faixa até o próximo mês em aberto;
 *  depois de fechar o mês ela também some, e o Painel volta a ficar limpo. */
const LINK: Record<string, string> = {
  sem_classificacao: "#/lancamentos", manual_vazia: "#/projecoes/manual", saldo_divergente: "#/dfc",
};
const CHAVE = "hoth.fechamento.oculto";
const lerOculto = () => { try { return localStorage.getItem(CHAVE) ?? ""; } catch { return ""; } };
const ocultar = (marca: string) => { try { localStorage.setItem(CHAVE, marca); } catch { /* sem armazenamento: some só nesta sessão */ } };

export function Fechamento(props: { aoMudar: () => void }) {
  return useAcesso().podeGravar ? <FechamentoAdmin {...props} /> : null;   // Consulta não fecha nem reabre o mês
}

function FechamentoAdmin({ aoMudar }: { aoMudar: () => void }) {
  const avisar = useAviso();
  const [s, setS] = useState<SituacaoFechamento | null>(null);
  const [aberta, setAberta] = useState(false);
  const [saindo, setSaindo] = useState(false);
  const [oculto, setOculto] = useState(lerOculto);
  const [acao, setAcao] = useState<"fechar" | "reabrir" | null>(null);
  const [motivo, setMotivo] = useState("");
  const [gravando, setGravando] = useState(false);

  const carregar = useCallback(() => { api.fechamento().then(setS).catch((e) => avisar("erro", (e as Error).message)); }, [avisar]);
  useEffect(() => { carregar(); }, [carregar]);

  const marca = s ? `${s.ano}-${s.proximo ?? "fim"}` : "";
  const recolher = (m = marca) => { setSaindo(true); ocultar(m); setTimeout(() => { setOculto(m); setSaindo(false); }, 260); };
  if (!s || oculto === marca) return null;

  const mes = s.proximo ? MESES_NOMES[s.proximo - 1] : null;
  const ultimo = s.meses_fechados ? MESES_NOMES[s.meses_fechados - 1] : null;
  const pend = s.pendencias;

  const enviar = async (confirmar: boolean) => {
    if (!acao) return;
    setGravando(true);
    try {
      const r = await api.fechar({ acao, motivo, confirmar });
      avisar("ok", r.detalhe);
      const fechou = acao === "fechar";
      setAcao(null); setMotivo(""); aoMudar();
      if (fechou) recolher(`${s.ano}-${r.meses_fechados < 12 ? r.meses_fechados + 1 : "fim"}`);   // mês fechado: some
      carregar();
    } catch (e) {
      avisar("erro", e instanceof ErroApi ? e.message : (e as Error).message);
    } finally { setGravando(false); }
  };

  return (
    <>
      <div className={`fechamento-faixa ${pend.length ? "tem-pendencia" : "pronto"} ${saindo ? "saindo" : ""}`}>
        <div className="fechamento-linha">
          <LockKeyhole size={14} className="fechamento-cadeado" />
          {mes ? (
            <>
              <strong>{mes} em aberto</strong>
              {pend.length ? (
                <button className="fechamento-pend" aria-expanded={aberta} onClick={() => setAberta((x) => !x)}>
                  <TriangleAlert size={13} /> {pend.length} {pend.length === 1 ? "ponto" : "pontos"} para conferir
                  <ChevronDown size={13} className={`fechamento-seta ${aberta ? "girada" : ""}`} />
                </button>
              ) : <span className="fechamento-ok"><CircleCheck size={13} /> tudo conferido</span>}
              <span className="fechamento-espaco" />
              {ultimo && <button className="botao discreto pequeno" onClick={() => setAcao("reabrir")}>Reabrir {ultimo.toLowerCase()}</button>}
              <button className={`botao pequeno ${pend.length ? "" : "primario"}`} onClick={() => setAcao("fechar")}>Fechar {mes.toLowerCase()}</button>
            </>
          ) : (
            <>
              <strong>{s.ano} fechado</strong><span className="fechamento-espaco" />
              <button className="botao discreto pequeno" onClick={() => setAcao("reabrir")}>Reabrir dezembro</button>
            </>
          )}
          <button className="icone fechamento-x" aria-label="Recolher até o próximo mês" title="Recolher até o próximo mês" onClick={() => recolher()}><X size={14} /></button>
        </div>
        <div className={`fechamento-detalhe ${aberta && pend.length ? "aberto" : ""}`}>
          <ul>
            {pend.map((p) => (
              <li key={p.tipo + p.texto}><a href={LINK[p.tipo]}>{p.texto}</a>{p.valor ? <span className="num mudo">{valorCurto(p.valor)}</span> : null}</li>
            ))}
          </ul>
        </div>
      </div>

      {acao && (
        <Modal titulo={acao === "fechar" ? `Fechar ${mes?.toLowerCase()}` : `Reabrir ${(ultimo ?? "dezembro").toLowerCase()}`} aoFechar={() => setAcao(null)}
               acoes={<><button className="botao" onClick={() => setAcao(null)}>Voltar</button>
                 <button className="botao primario" disabled={gravando || ((acao === "reabrir" || pend.length > 0) && motivo.trim().length < 3)}
                         onClick={() => enviar(acao === "fechar" && pend.length > 0)}>
                   {gravando ? "Gravando…" : acao === "fechar" ? (pend.length ? "Fechar mesmo assim" : "Fechar o mês") : "Reabrir"}</button></>}>
          {acao === "fechar" ? (
            <>
              <p>Os meses fechados passam de <strong>{s.meses_fechados}</strong> para <strong>{s.meses_fechados + 1}</strong>. Depois disso, alterar {mes?.toLowerCase()} pede confirmação.</p>
              {pend.length > 0 && <ul className="fechamento-modal-pend">{pend.map((p) => <li key={p.tipo}>{p.texto}</li>)}</ul>}
            </>
          ) : <p>Os meses fechados voltam de <strong>{s.meses_fechados}</strong> para <strong>{s.meses_fechados - 1}</strong>: {(ultimo ?? "dezembro").toLowerCase()} volta a ficar em aberto.</p>}
          <label className="nota lanc-form">Motivo{acao === "fechar" && !pend.length ? " (opcional)" : ""}
            <input className="campo" autoFocus value={motivo} onChange={(e) => setMotivo(e.target.value)}
                   onKeyDown={(e) => e.key === "Enter" && !gravando && (acao === "fechar" && !pend.length || motivo.trim().length >= 3) && enviar(acao === "fechar" && pend.length > 0)}
                   placeholder={acao === "fechar" ? "ex.: conferido com o contador" : "ex.: faltou lançar a DRE Manual"} /></label>
          <p className="nota">Grava com backup antes e registra no histórico.</p>
        </Modal>
      )}
    </>
  );
}
