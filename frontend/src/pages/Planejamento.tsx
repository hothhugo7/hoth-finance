import { BarChart3, NotebookPen, PencilRuler, Target } from "lucide-react";
import { AjustesDre } from "./AjustesDre";
import { Orcamento } from "./Orcamento";
import { OrcamentoPainel } from "./OrcamentoPainel";
import { DreManual } from "./DreManual";

export type SecaoPlanejamento = "painel" | "orcamento" | "ajustes" | "manual";

export const SECOES_PLANEJAMENTO: { id: SecaoPlanejamento; rotulo: string; dica: string; icone: typeof Target }[] = [
  { id: "painel", rotulo: "Orçado × realizado", dica: "Desvios, execução e projeção do ano sobre a DRE oficial.", icone: BarChart3 },
  { id: "orcamento", rotulo: "Orçamento (previsto)", dica: "Quanto se planeja receber e gastar. Não muda o realizado.", icone: Target },
  { id: "manual", rotulo: "DRE Manual", dica: "Valores de competência digitados: Curva ABC, CPV, copa, taxas, pró-labore.", icone: NotebookPen },
  { id: "ajustes", rotulo: "Ajustes DRE (realizado)", dica: "Acertos de competência no realizado. Mudam EBITDA e lucro.", icone: PencilRuler },
];

/** Módulo Planejamento DRE: Orçamento e Ajustes DRE lado a lado, mas em abas e tabelas separadas na planilha. */
export function Planejamento({ secao, ir }: { secao: SecaoPlanejamento; ir: (s: SecaoPlanejamento) => void }) {
  return (
    <section className="pagina">
      <header className="pagina-cab"><div><h1>Planejamento DRE</h1></div></header>
      <div className="config-abas" role="tablist">
        {SECOES_PLANEJAMENTO.map(({ id, rotulo, dica, icone: Icone }) => (
          <button key={id} role="tab" title={dica} aria-selected={secao === id} className={`config-aba ${secao === id ? "ativa" : ""}`} onClick={() => ir(id)}>
            <Icone size={15} /> {rotulo}
          </button>
        ))}
      </div>
      <div className="config-conteudo">
        {secao === "painel" && <OrcamentoPainel />}
        {secao === "orcamento" && <Orcamento />}
        {secao === "ajustes" && <AjustesDre />}
        {secao === "manual" && <DreManual />}
      </div>
    </section>
  );
}
