import { ArrowLeft, BarChart3, ChartLine, ChartPie, LucideIcon, Store, TrendingUp, Wallet } from "lucide-react";
import { ContasDespesas } from "./ContasDespesas";
import { EvolucaoFinanceira } from "./EvolucaoFinanceira";
import { OrcamentoPainel } from "./OrcamentoPainel";
import { PainelProjetado, PainelRealizado } from "./PainelCaixa";
import { Setores } from "./Setores";

/** "Ver KPI's": central dos dashboards de leitura. Cada um só mostra; o manuseio fica nas telas do menu
 *  (DFC, Cash Flow Forecasting, Contas a Pagar…). */
export type IdKpi = "setores" | "evolucao" | "orcado" | "despesas" | "caixa" | "forecast";
export const KPIS: { id: IdKpi; rotulo: string; descricao: string; icone: LucideIcon }[] = [
  { id: "evolucao", rotulo: "Evolução Financeira", descricao: "Faturamento, EBITDA e despesas mês a mês, com tendência e orçado", icone: ChartLine },
  { id: "orcado", rotulo: "Orçado × Realizado", descricao: "Desvios do orçamento, execução e projeção do ano sobre a DRE oficial", icone: BarChart3 },
  { id: "despesas", rotulo: "Contas e Despesas", descricao: "Para onde foi o dinheiro, maiores pagamentos e contas a pagar por vencimento", icone: Wallet },
  { id: "caixa", rotulo: "Caixa", descricao: "Geração de caixa: da operação ao saldo dos bancos, mês a mês", icone: ChartPie },
  { id: "forecast", rotulo: "Cash Flow Forecasting", descricao: "Próximas semanas, tendência do saldo e o que falta provisionar", icone: TrendingUp },
  { id: "setores", rotulo: "Desempenho por Setor", descricao: "Curva ABC do RET: setores, produtos, alertas e variação", icone: Store },
];

export function Kpis({ id, ir, aoVoltar }: { id: IdKpi | null; ir: (id: IdKpi | null) => void; aoVoltar: () => void }) {
  const barra = (
    <div className="kpi-barra" role="navigation" aria-label="Indicadores">
      <button className="voltar-dashboard" onClick={aoVoltar}><ArrowLeft size={13} strokeWidth={1.8} /> Visão Executiva</button>
      <div className="kpi-abas">
        {KPIS.map(({ id: k, rotulo, icone: Icone }) => (
          <button key={k} className={`kpi-aba ${id === k ? "ativa" : ""}`} onClick={() => ir(k)}><Icone size={14} strokeWidth={1.7} /> {rotulo}</button>
        ))}
      </div>
    </div>
  );
  if (!id) {
    return (
      <section className="pagina">
        <header className="pagina-cab"><div className="pagina-titulo"><h1>KPIs</h1><p className="sub">Escolha o indicador que quer ver. Todos usam o mesmo período.</p></div>
          <button className="voltar-dashboard" onClick={aoVoltar}><ArrowLeft size={13} strokeWidth={1.8} /> Visão Executiva</button></header>
        <div className="kpi-grade">
          {KPIS.map(({ id: k, rotulo, descricao, icone: Icone }, i) => (
            <button key={k} className="kpi-cartao" style={{ animationDelay: `${i * 50}ms` }} onClick={() => ir(k)}>
              <span className="kpi-icone"><Icone size={18} strokeWidth={1.6} /></span>
              <strong>{rotulo}</strong><small>{descricao}</small>
            </button>
          ))}
        </div>
      </section>
    );
  }
  return (
    <>
      {barra}
      {id === "setores" && <Setores aoVoltar={aoVoltar} />}
      {id === "evolucao" && <EvolucaoFinanceira />}
      {id === "orcado" && (
        <section className="pagina">
          <header className="pagina-cab"><div className="pagina-titulo"><h1>Orçado × Realizado</h1><p className="sub">Desvios, execução e projeção do ano sobre a DRE oficial — para editar o orçamento, use Controladoria no menu</p></div></header>
          <OrcamentoPainel />
        </section>
      )}
      {id === "despesas" && <ContasDespesas />}
      {id === "caixa" && (
        <section className="pagina">
          <header className="pagina-cab"><div className="pagina-titulo"><h1>Caixa</h1><p className="sub">Geração de caixa a partir da DFC: da operação ao saldo dos bancos</p></div></header>
          <PainelRealizado />
        </section>
      )}
      {id === "forecast" && (
        <section className="pagina">
          <header className="pagina-cab"><div className="pagina-titulo"><h1>Cash Flow Forecasting</h1><p className="sub">Próximas semanas, tendência do saldo e provisões — para lançar e classificar, use Cash Flow Forecasting no menu</p></div></header>
          <PainelProjetado />
        </section>
      )}
    </>
  );
}
