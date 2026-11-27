import { useAcesso } from "../acesso";
import { useState } from "react";
import { MessageSquare, Pencil } from "lucide-react";
import { api } from "../api";
import { useAviso } from "./ui";

/** Comentário de um lançamento (coluna Observação), em qualquer banco. Mostra o texto e, ao clicar, edita no lugar.
 *  Ex.: "HIGI SIM → produtos de limpeza do açougue". Grava com backup e linha na Auditoria. */
export function Comentario({ id, texto, aoSalvar, compacto }: { id: string; texto: string; aoSalvar?: (novo: string) => void; compacto?: boolean }) {
  const avisar = useAviso();
  const [atual, setAtual] = useState(texto);
  const [editando, setEditando] = useState(false);
  const [rascunho, setRascunho] = useState(texto);
  const [gravando, setGravando] = useState(false);
  const { podeGravar } = useAcesso();

  const salvar = async () => {
    setGravando(true);
    try {
      await api.comentarLancamento(id, rascunho);
      setAtual(rascunho.trim());
      setEditando(false);
      aoSalvar?.(rascunho.trim());
      avisar("ok", rascunho.trim() ? "Comentário salvo." : "Comentário apagado.");
    } catch (e) { avisar("erro", (e as Error).message); } finally { setGravando(false); }
  };

  if (!podeGravar) {
    return atual ? <span className={`comentario so-leitura ${compacto ? "compacto" : ""}`}><MessageSquare size={12} aria-hidden="true" /><span>{atual}</span></span> : null;
  }
  if (editando) {
    return (
      <div className="comentario-editor" onClick={(e) => e.stopPropagation()}>
        <textarea className="campo" rows={2} autoFocus value={rascunho} placeholder="Ex.: produtos de limpeza do açougue"
                  onChange={(e) => setRascunho(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || !e.shiftKey)) { e.preventDefault(); salvar(); } if (e.key === "Escape") { e.stopPropagation(); setEditando(false); setRascunho(atual); } }} />
        <div className="comentario-acoes">
          <small className="mudo">Enter salva · Esc cancela</small>
          <button className="botao pequeno" onClick={() => { setEditando(false); setRascunho(atual); }}>Cancelar</button>
          <button className="botao pequeno primario" disabled={gravando} onClick={salvar}>{gravando ? "Gravando…" : "Salvar"}</button>
        </div>
      </div>
    );
  }
  return atual ? (
    <button className={`comentario ${compacto ? "compacto" : ""}`} title="Editar comentário" onClick={(e) => { e.stopPropagation(); setRascunho(atual); setEditando(true); }}>
      <MessageSquare size={12} /><span>{atual}</span><Pencil size={11} className="comentario-lapis" />
    </button>
  ) : (
    <button className="comentario-novo" onClick={(e) => { e.stopPropagation(); setRascunho(""); setEditando(true); }}>
      <MessageSquare size={12} /> Comentar
    </button>
  );
}
