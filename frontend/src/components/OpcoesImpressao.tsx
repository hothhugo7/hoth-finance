import { Dispatch, SetStateAction } from "react";
import { Printer } from "lucide-react";
import { Modal } from "./ui";

/** Opções de impressão dos demonstrativos (DRE, DFC): Comparado mês a mês ou Acumulado; Analítico ou Sintético. */
export type OpcoesRelatorio = { modo: "mensal" | "acumulado"; nivel: "analitico" | "sintetico" };

export function OpcoesImpressao({ titulo, periodo, valor, aoMudar, aoImprimir, aoFechar, acumulado }: {
  titulo: string; periodo: string; valor: OpcoesRelatorio; aoMudar: Dispatch<SetStateAction<OpcoesRelatorio>>; aoImprimir: () => void; aoFechar: () => void;
  acumulado: string;   // o que o acumulado traz (ex.: "com anterior e orçado")
}) {
  return (
    <Modal titulo={titulo} aoFechar={aoFechar}
           acoes={<><button className="botao" onClick={aoFechar}>Voltar</button>
             <button className="botao primario" onClick={aoImprimir}><Printer size={14} /> Imprimir</button></>}>
      <p className="nota">{periodo} · preto e branco, A4 paisagem. Na janela do Windows, escolha a impressora ou "Salvar como PDF".</p>
      <div className="impressao-opcoes">
        <span>Visão</span>
        <div className="segmentos">
          <button className={valor.modo === "mensal" ? "ativo" : ""} onClick={() => aoMudar((x) => ({ ...x, modo: "mensal" }))}>Comparado mês a mês</button>
          <button className={valor.modo === "acumulado" ? "ativo" : ""} onClick={() => aoMudar((x) => ({ ...x, modo: "acumulado" }))}>Acumulado</button>
        </div>
        <small className="mudo">{valor.modo === "mensal" ? "Uma coluna por mês; zero fora do padrão marcado com ○ para conferir." : `Período somado, ${acumulado}.`}</small>
        <span>Detalhe</span>
        <div className="segmentos">
          <button className={valor.nivel === "analitico" ? "ativo" : ""} onClick={() => aoMudar((x) => ({ ...x, nivel: "analitico" }))}>Analítico</button>
          <button className={valor.nivel === "sintetico" ? "ativo" : ""} onClick={() => aoMudar((x) => ({ ...x, nivel: "sintetico" }))}>Sintético</button>
        </div>
        <small className="mudo">{valor.nivel === "analitico" ? "Grupos abertos com todas as contas." : "Só grupos e totais, sem as contas."}</small>
      </div>
    </Modal>
  );
}
