import { useCallback, useEffect, useState } from "react";
import { Check, ChevronRight, ChevronsRight } from "lucide-react";
import { api, Checklist as Dados, ItemChecklist } from "../api";
import { useAcesso } from "../acesso";
import { Carregando, useAviso } from "./ui";
import type { Pagina } from "../App";

/** Checklist do Painel: diário (aberto) e do fechamento do mês (pela seta discreta ao lado do título).
 *  O que o app verifica sozinho vem marcado com ✓; o resto o usuário marca na caixinha. Ordem = prioridade. */
export function Checklist({ ir, atualizado }: { ir: (p: Pagina) => void; atualizado?: unknown }) {
  const avisar = useAviso();
  const { podeGravar } = useAcesso();
  const [dados, setDados] = useState<Dados | null>(null);
  const [erro, setErro] = useState("");
  const [mensal, setMensal] = useState(false);

  const ler = useCallback(() => {
    api.checklist().then((d) => { setDados(d); setErro(""); }).catch((e) => setErro((e as Error).message));
  }, []);
  useEffect(() => { ler(); }, [ler, atualizado]);
  useEffect(() => {   // contas a pagar ainda sendo conferido em segundo plano: pede de novo
    if (!dados?.parcial) return;
    const t = setTimeout(ler, 5000);
    return () => clearTimeout(t);
  }, [dados, ler]);

  const lista = dados ? (mensal && dados.mensal ? dados.mensal : dados.diario) : null;
  const marcar = async (i: ItemChecklist) => {
    if (!dados || i.automatico || !podeGravar) return;
    const periodo = mensal && dados.mensal ? dados.mensal.mes : dados.dia;
    try { await api.marcarChecklist(mensal ? "mes" : "dia", periodo, i.id, !i.feito); ler(); }
    catch (e) { avisar("erro", (e as Error).message); }
  };

  return (
    <div className="bloco checklist">
      <div className="bloco-cab">
        <span className="checklist-titulo">
          {lista?.titulo ?? "Checklist diário"}
          {dados?.mensal && (
            <button className="checklist-trocar" onClick={() => setMensal((m) => !m)}
                    title={mensal ? "Voltar ao checklist diário" : `Ver o ${dados.mensal.titulo.toLowerCase()}`}
                    aria-label={mensal ? "Voltar ao checklist diário" : `Ver o ${dados.mensal.titulo.toLowerCase()}`}>
              <ChevronsRight size={14} aria-hidden="true" className={mensal ? "virado" : ""} />
            </button>
          )}
        </span>
        {lista && <small className={lista.feitos === lista.total ? "checklist-ok" : ""}>{lista.feitos}/{lista.total}</small>}
      </div>
      {!dados && !erro && <div className="bloco-corpo"><Carregando texto="Montando o checklist…" /></div>}
      {erro && <div className="bloco-corpo"><p className="nota">Não foi possível montar o checklist: {erro}</p></div>}
      {lista && (
        <ol className="checklist-itens">
          {lista.itens.map((i) => (
            <li key={i.id} className={`checklist-item ${i.feito ? "feito" : ""}`}>
              {i.automatico ? (
                <span className={`checklist-marca auto ${i.feito ? "sim" : ""}`} title="Verificado pelo app" aria-label={i.feito ? "Feito (verificado pelo app)" : "Pendente (verificado pelo app)"}>
                  {i.feito && <Check size={12} strokeWidth={3} aria-hidden="true" />}
                </span>
              ) : (
                <button className={`checklist-marca ${i.feito ? "sim" : ""}`} onClick={() => marcar(i)} disabled={!podeGravar}
                        role="checkbox" aria-checked={i.feito} aria-label={i.titulo}>
                  {i.feito && <Check size={12} strokeWidth={3} aria-hidden="true" />}
                </button>
              )}
              <span className="checklist-texto"><span>{i.titulo}</span><small>{i.detalhe}</small></span>
              <button className="checklist-ir" onClick={() => ir(i.destino as Pagina)} aria-label={`Abrir: ${i.titulo}`} title="Abrir a tela">
                <ChevronRight size={15} aria-hidden="true" />
              </button>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
