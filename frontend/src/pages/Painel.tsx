import { useAcesso } from "../acesso";
import { useEffect, useState } from "react";
import { ChevronRight, ClipboardPaste, ExternalLink, FileUp, Rows3 } from "lucide-react";
import { api, dataBR, dinheiro, Estado, MESES_CURTOS, MESES_NOMES, percentual, Pendencias, Resultados, valorCurto } from "../api";
import { Grafico } from "../components/Grafico";
import { Fechamento } from "../components/Fechamento";
import { Carregando, Metrica, useAviso } from "../components/ui";
import type { Pagina } from "../App";

type Chave = "faturamento" | "cmv" | "ebitda" | "impostos";
const INDICADORES: { id: Chave; nome: string; maiorEhMelhor: boolean }[] = [
  { id: "faturamento", nome: "Faturamento", maiorEhMelhor: true },
  { id: "cmv", nome: "CMV", maiorEhMelhor: false },
  { id: "ebitda", nome: "EBITDA", maiorEhMelhor: true },
  { id: "impostos", nome: "Impostos", maiorEhMelhor: false },
];

export function Painel({ estado, pendencias, ir }: { estado: Estado | null; pendencias: Pendencias | null; ir: (p: Pagina) => void }) {
  const avisar = useAviso();
  const { podeGravar } = useAcesso();
  const [dados, setDados] = useState<Resultados | null>(null);
  const [indicador, setIndicador] = useState<Chave>("faturamento");
  const [mes, setMes] = useState<number | null>(null);
  const lancamentos = estado?.lancamentos;

  useEffect(() => {
    let vivo = true;
    api.resultados().then((r) => vivo && setDados(r)).catch((e) => avisar("erro", (e as Error).message));
    return () => { vivo = false; };
  }, [avisar, lancamentos]);

  if (!estado) return <Carregando texto="Calculando resultados…" />;
  const abrir = async () => {
    try { avisar("info", (await api.abrirPlanilha("oficial")).detalhe); } catch (e) { avisar("erro", (e as Error).message); }
  };
  const ult = estado.ultima_importacao;
  const meses = dados?.meses ?? [];
  const i = mes !== null && mes < meses.length ? mes : meses.length - 1;
  const atual = meses[i];
  const anterior = meses[i - 1];
  const valor = (m: Resultados["meses"][number], k: Chave) => (k === "cmv" || k === "impostos" ? Math.abs(m[k]) : m[k]);
  const rotulos = meses.map((m) => MESES_CURTOS[m.mes - 1]);
  const nomes = meses.map((m) => `${MESES_NOMES[m.mes - 1]} de ${dados!.ano}`);
  const sit = (s: string) => pendencias?.situacoes.find((x) => x.situacao === s);
  const fila: { qtd?: number; nome: string; detalhe: string; destino: Pagina; alerta?: boolean }[] = [
    { qtd: sit("vencido")?.quantidade ?? 0, nome: "Vencidos em aberto", detalhe: `R$ ${dinheiro(sit("vencido")?.valor ?? 0)}`, destino: "pagar", alerta: true },
    { qtd: sit("pago_provavel")?.quantidade ?? 0, nome: "Pagos prováveis para confirmar", detalhe: `R$ ${dinheiro(sit("pago_provavel")?.valor ?? 0)}`, destino: "pagar" },
    { qtd: pendencias?.para_ligar ?? 0, nome: "Linhas de malote para ligar", detalhe: "boletos sugeridos pelo RET", destino: "malote" },
    { qtd: sit("baixado_sem_prova")?.quantidade ?? 0, nome: "Baixados no RET sem prova", detalhe: `R$ ${dinheiro(sit("baixado_sem_prova")?.valor ?? 0)}`, destino: "pagar" },
  ];

  return (
    <section className="pagina">
      <header className="pagina-cab">
        <div className="pagina-titulo">
          <h1>Painel</h1>
          <p className="sub linha-planilha"><span>{estado.fonte === "banco" ? "Banco de dados:" : "Planilha em uso:"}</span> <code>{estado.planilha}</code>
            {podeGravar && estado.fonte !== "banco" && <button className="link" onClick={abrir}><ExternalLink size={12} aria-hidden="true" /> Abrir planilha</button>}</p>
        </div>
        {podeGravar && <button className="botao primario" onClick={() => ir("importar")}><FileUp size={16} /> Importar extrato</button>}
      </header>

      <div className="grade-metricas grade-painel">
        <Metrica rotulo="Lançamentos" valor={estado.lancamentos.toLocaleString("pt-BR")} detalhe={`ano ${estado.ano}`} />
        <Metrica rotulo="Sem classificação" valor={estado.pendentes} tom={estado.pendentes ? "alerta" : "ok"}
                 detalhe={`R$ ${dinheiro(estado.pendentes_valor)}`} />
        <Metrica rotulo="Última importação" valor={ult ? dataBR(ult[0]).slice(0, 10) : "—"} detalhe={ult ? ult[2] : "nenhuma ainda"} />
        <Metrica rotulo="Versões guardadas" valor={estado.backups} detalhe={estado.fonte === "banco" ? "espelho do banco" : "pasta BKP"} />
      </div>

      <Fechamento aoMudar={() => window.dispatchEvent(new Event("hoth:atualizar"))} />

      <div className="painel-principal">
        <div className="bloco">
          <div className="bloco-cab">Resultados do período
            {atual && <small>{MESES_NOMES[atual.mes - 1]}/{dados!.ano} · clique em um mês ou indicador</small>}</div>
          {!dados && <div className="bloco-corpo"><Carregando texto="Calculando os resultados…" /></div>}
          {atual && (
            <>
              <div className="indicadores">
                {INDICADORES.map((ind) => {
                  const a = valor(atual, ind.id);
                  const b = anterior ? valor(anterior, ind.id) : null;
                  const variacao = b ? (a - b) / Math.abs(b) : null;
                  const bom = variacao !== null && (ind.maiorEhMelhor ? variacao >= 0 : variacao <= 0);
                  return (
                    <button key={ind.id} className={indicador === ind.id ? "ativo" : ""} onClick={() => setIndicador(ind.id)}>
                      <span>{ind.nome}</span>
                      <strong>{valorCurto(a)}</strong>
                      <small>
                        {variacao !== null && <em className={bom ? "pos" : "neg"}>{variacao >= 0 ? "+" : "−"}{percentual(Math.abs(variacao))}</em>}
                        {ind.id === "faturamento" ? (variacao !== null ? ` sobre ${MESES_NOMES[anterior!.mes - 1].toLowerCase()}` : "primeiro mês") : `${variacao !== null ? " · " : ""}${percentual(a / atual.faturamento)} do fat.`}
                      </small>
                    </button>
                  );
                })}
              </div>
              <div className="bloco-grafico">
                <Grafico series={[{ nome: INDICADORES.find((x) => x.id === indicador)!.nome, valores: meses.map((m) => valor(m, indicador)), area: true }]}
                         rotulos={rotulos} nomes={nomes} selecionado={i} aoSelecionar={setMes} />
              </div>
            </>
          )}
        </div>
        <div className="bloco">
          <div className="bloco-cab">Precisa de você<small>hoje</small></div>
          {!pendencias && <div className="bloco-corpo"><Carregando texto="Verificando pendências…" /></div>}
          {pendencias && fila.map((f) => (
            <button key={f.nome} className="fila-item" onClick={() => ir(f.destino)}>
              <strong className={f.alerta && f.qtd ? "alerta" : ""}>{f.qtd}</strong>
              <span>{f.nome}<small>{f.detalhe}</small></span>
              <ChevronRight size={15} />
            </button>
          ))}
        </div>
      </div>

      <div className="duas-colunas painel-rodape">
        <div className="bloco">
          <div className="bloco-cab">Bancos</div>
          <table className="tabela">
            <thead><tr><th>Banco</th><th className="num">Lançamentos</th><th>Último lançamento</th></tr></thead>
            <tbody>
              {estado.bancos.map((b) => (
                <tr key={b.banco}><td>{b.banco}</td><td className="num">{b.lancamentos.toLocaleString("pt-BR")}</td>
                  <td>{dataBR(b.ultima_data)}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="bloco">
          <div className="bloco-cab">Atalhos</div>
          <button className="fila-item atalho-item" onClick={() => ir("lancamentos")}>
            <Rows3 size={16} /><span>Revisar sem classificação<small>{estado.pendentes} lançamentos aguardando conta</small></span><ChevronRight size={15} />
          </button>
          {podeGravar && <button className="fila-item atalho-item" onClick={() => ir("caixa")}>
            <ClipboardPaste size={16} /><span>Colar Caixa Loja<small>último lançamento: {dataBR(estado.bancos.find((b) => b.banco === "Caixa Loja")?.ultima_data)}</small></span><ChevronRight size={15} />
          </button>}
        </div>
      </div>
    </section>
  );
}
