import { FormEvent, useCallback, useEffect, useState } from "react";
import { ArrowRightLeft, CircleCheck, CircleX, Undo2 } from "lucide-react";
import { api, EstadoTroca } from "../api";
import { useAviso } from "../components/ui";

/** A troca da fonte (planilha → banco) e o caminho de volta. Só com o relatório de validação ✓ e a palavra digitada. */
export function TrocaBanco({ atualizado }: { atualizado: number }) {
  const avisar = useAviso();
  const [e, setE] = useState<EstadoTroca | null>(null);
  const [texto, setTexto] = useState("");
  const [enviando, setEnviando] = useState(false);
  const ler = useCallback(() => { api.bancoTroca().then(setE).catch((x) => avisar("erro", (x as Error).message)); }, [avisar]);
  useEffect(() => { ler(); }, [ler, atualizado]);
  if (!e) return null;
  const banco = e.fonte === "banco";
  const palavra = banco ? "VOLTAR" : "TROCAR";
  const pronto = texto.trim().toUpperCase() === palavra && (banco || e.ok);

  const enviar = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!pronto) return;
    setEnviando(true);
    try {
      if (banco) await api.bancoVoltar(texto); else await api.bancoTrocar(texto);
      avisar("ok", banco ? "O app voltou a usar a planilha." : "Pronto: o app agora usa o banco de dados.");
      setTimeout(() => window.location.reload(), 900);   // recarrega: com o banco, pede a entrada / o administrador
    } catch (x) { avisar("erro", (x as Error).message); ler(); } finally { setEnviando(false); }
  };

  return (
    <div className="bloco nao-imprimir troca">
      <div className="bloco-cab">{banco ? "Fonte atual: banco de dados" : "Trocar para o banco de dados"}
        <small>{banco ? "a planilha congelada continua guardada" : "só com a sua aprovação"}</small></div>
      {!banco && (
        <>
          <ol className="troca-passos">
            <li>Guarda uma cópia <strong>congelada</strong> da planilha (somente leitura). A oficial fica onde está, sem mudança.</li>
            <li>Gera o banco oficial a partir dela (<code>{e.banco.split(/[\\/]/).pop()}</code>), mantendo os usuários.</li>
            <li>Confere planilha × banco de novo. Se não der igual, desfaz e não troca.</li>
            <li>O app passa a gravar e ler só no banco. Dá para voltar para a planilha a qualquer momento.</li>
          </ol>
          <div className={`troca-condicao ${e.ok ? "ok" : "falha"}`} role="status">
            {e.ok ? <CircleCheck size={16} aria-hidden="true" /> : <CircleX size={16} aria-hidden="true" />}
            <span>{e.ok ? "Último relatório de validação ✓ e planilha sem mudança desde ele." : e.motivos.join(" ")}</span>
          </div>
        </>
      )}
      {banco && <p className="nota">Voltar faz o app ler e gravar na planilha de novo. O banco fica guardado como está.</p>}
      <form className="troca-confirma" onSubmit={enviar}>
        <label>Para confirmar, digite <strong>{palavra}</strong>
          <input className="campo" name="confirmacao" autoComplete="off" spellCheck={false} value={texto}
                 onChange={(x) => setTexto(x.target.value)} disabled={!banco && !e.ok} /></label>
        <button className={`botao ${banco ? "" : "primario"}`} type="submit" disabled={!pronto || enviando}>
          {banco ? <Undo2 size={15} aria-hidden="true" /> : <ArrowRightLeft size={15} aria-hidden="true" />}
          {enviando ? (banco ? "Voltando…" : "Trocando…") : banco ? "Voltar para a planilha" : "Trocar para o banco"}
        </button>
      </form>
    </div>
  );
}
