import { ArrowRight } from "lucide-react";
import { useEffect, useState } from "react";
import { api, dinheiro, MESES_CURTOS, MESES_NOMES, Pendencias, percentual, Resultados, valorCurto } from "../api";
import { Grafico } from "../components/Grafico";
import { Carregando, useAviso } from "../components/ui";
import { FiltroPeriodo, usePeriodo } from "../components/Periodo";

const SITUACOES: { id: string; nome: string; tom: string }[] = [
  { id: "pago_conferido", nome: "Pagos e conferidos", tom: "ok" },
  { id: "pago_provavel", nome: "Pagos prováveis", tom: "alerta" },
  { id: "a_vencer", nome: "A vencer", tom: "" },
  { id: "baixado_sem_prova", nome: "Baixados sem prova", tom: "alerta" },
  { id: "no_malote", nome: "No malote", tom: "" },
  { id: "vencido", nome: "Vencidos", tom: "erro" },
];
const SOMAVEIS = ["faturamento", "impostos", "cmv", "margem", "despesas", "ebitda", "lucro"] as const;

/** "SALÁRIOS (CLT)" -> "Salários (CLT)". */
const nomeConta = (nome: string) => nome.toLowerCase()
  .replace(/\(([^)]*)\)/g, (t) => t.toUpperCase())
  .replace(/(^|\s)([a-zà-ú]{3,})/g, (_, e, p) => e + p[0].toUpperCase() + p.slice(1))
  .replace(/\b(Inss|Fgts|Iptu|Irrf|Irpj|Csll|Icms|Cofins|Das|Epi)\b/g, (s) => s.toUpperCase());

function Linha({ nome, valor, base, tipo = "", escala }: { nome: string; valor: number; base: number; tipo?: string; escala?: number }) {
  const parte = base ? Math.abs(valor) / base : 0;
  const barra = escala ? Math.abs(valor) / escala : parte;
  return (
    <div className={`linha-dre ${tipo}`}>
      <span title={nome}>{nome}</span>
      <span className="fio"><i style={{ width: `${Math.min(100, barra * 100)}%` }} /></span>
      <span className="num">{valor < 0 ? "−" : ""}R$ {dinheiro(Math.abs(valor))}</span>
      <span className="num mudo">{percentual(parte)}</span>
    </div>
  );
}

export function Dashboard({ pendencias, aoVerKpis }: { pendencias: Pendencias | null; aoVerKpis: () => void }) {
  const avisar = useAviso();
  const [dados, setDados] = useState<Resultados | null>(null);

  useEffect(() => {
    api.resultados().then(setDados).catch((e) => avisar("erro", (e as Error).message));
  }, [avisar]);

  const per = usePeriodo(dados?.meses.length || 12);
  if (!dados) return <section className="pagina"><Carregando texto="Calculando os resultados…" /></section>;
  const meses = dados.meses;
  const fim = meses.length - 1;
  const de = per.de - 1, ate = per.ate - 1;
  const faixa = meses.slice(de, ate + 1);
  const n = faixa.length;
  const soma = Object.fromEntries(SOMAVEIS.map((k) => [k, faixa.reduce((s, m) => s + m[k], 0)])) as Record<(typeof SOMAVEIS)[number], number>;
  const fat = soma.faturamento;
  const fatia = (v: number) => (fat ? percentual(Math.abs(v) / fat) : "—");
  const despesas = dados.despesas_contas
    .map((c) => ({ conta: c.conta, valor: c.valores.slice(de, ate + 1).reduce((s, v) => s + v, 0) }))
    .filter((c) => c.valor < 0).sort((a, b) => a.valor - b.valor).slice(0, 6);
  const rotulos = meses.map((m) => MESES_CURTOS[m.mes - 1]);
  const nomes = meses.map((m) => `${MESES_NOMES[m.mes - 1]} de ${dados.ano}`);
  const temOrcado = meses.some((m) => m.orcado);
  const situacoes = SITUACOES.map((s) => ({ ...s, ...pendencias?.situacoes.find((x) => x.situacao === s.id) })).filter((s) => s.quantidade);
  const totalContas = situacoes.reduce((s, x) => s + (x.valor ?? 0), 0);
  const texto = `${de === ate ? MESES_NOMES[meses[de].mes - 1] : `${MESES_NOMES[meses[de].mes - 1]} a ${MESES_NOMES[meses[ate].mes - 1].toLowerCase()}`} de ${dados.ano} · ${n} ${n > 1 ? "meses" : "mês"}`;

  return (
    <section className="pagina">
      <header className="pagina-cab">
        <div className="pagina-titulo"><h1>Visão Executiva</h1><p className="sub">{texto}</p></div>
        <button className="botao-kpi" onClick={aoVerKpis} title="Desempenho por setor (Curva ABC do RET)">Ver KPIs <ArrowRight size={13} strokeWidth={1.8} /></button>
        <div className="filtro-periodo">
          <FiltroPeriodo padrao={meses.length} compacto />
        </div>
      </header>

      <div className="grade-metricas grade-cinco">
        {[["Faturamento", fat, `${n} ${n > 1 ? "meses somados" : "mês"}`], ["CMV", -soma.cmv, `${fatia(soma.cmv)} do faturamento`],
          ["Impostos", -soma.impostos, `${fatia(soma.impostos)} do faturamento`], ["EBITDA", soma.ebitda, `margem ${fatia(soma.ebitda)}`],
          ["Lucro líquido", soma.lucro, `margem ${fatia(soma.lucro)}`]].map(([t, v, d]) => (
          <div className="metrica" key={t as string}><span className="metrica-rotulo">{t}</span>
            <strong className="metrica-valor">{valorCurto(v as number)}</strong><span className="metrica-detalhe">{d}</span></div>
        ))}
      </div>

      <div className="grade-dupla">
        <div className="bloco"><div className="bloco-cab">Do faturamento ao EBITDA<small>% do faturamento</small></div>
          <Linha nome="Faturamento bruto" valor={fat} base={fat} />
          <Linha nome="Impostos" valor={soma.impostos} base={fat} />
          <Linha nome="CMV" valor={soma.cmv} base={fat} />
          <Linha nome="Margem bruta" valor={soma.margem} base={fat} tipo="subtotal" />
          <Linha nome="Despesas operacionais" valor={soma.despesas} base={fat} />
          <Linha nome="EBITDA" valor={soma.ebitda} base={fat} tipo="total" />
        </div>
        <div className="bloco"><div className="bloco-cab">Maiores despesas<small>% do faturamento</small></div>
          {despesas.map((d) => <Linha key={d.conta} nome={nomeConta(d.conta)} valor={-Math.abs(d.valor)} base={fat} escala={Math.abs(soma.despesas)} />)}
          {!despesas.length && <p className="nota vazio">Nenhuma despesa no período.</p>}
        </div>
      </div>

      <div className="grade-dash">
        <div className="bloco"><div className="bloco-cab">Faturamento e orçamento
          {temOrcado && <span className="legenda"><span><i />Realizado</span><span><i className="tracejada" />Orçado</span></span>}</div>
          <div className="bloco-grafico">
            <Grafico altura={200} rotulos={rotulos} nomes={nomes} faixa={[de, ate]}
                     series={[{ nome: "Realizado", valores: meses.map((m) => m.faturamento), area: true }, ...(temOrcado ? [{ nome: "Orçado", valores: meses.map((m) => m.orcado), tracejada: true }] : [])]} />
          </div>
        </div>
        <div className="bloco"><div className="bloco-cab">Contas a pagar<small>posição de hoje</small></div>
          {!pendencias && <div className="bloco-corpo"><Carregando texto="Conferindo as contas…" /></div>}
          {situacoes.map((s) => (
            <div className="linha-dre linha-contas" key={s.id}>
              <span><span className={`ponto ${s.tom}`} />{s.nome} <span className="mudo">· {s.quantidade}</span></span>
              <span className="fio"><i style={{ width: `${totalContas ? ((s.valor ?? 0) / totalContas) * 100 : 0}%` }} /></span>
              <span className="num">R$ {dinheiro(s.valor ?? 0)}</span>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
