import { useEffect, useState } from "react";
import { api, bonito, ContasDespesas as Dados, dataBR, dinheiro, MESES_CURTOS, MESES_NOMES, percentual, valorCurto, valorEixo } from "../api";
import { ColunasEmpilhadas, Ranking, Rosca } from "../components/GraficoBarras";
import { Carregando, Metrica, useAviso } from "../components/ui";
import { FiltroPeriodo, usePeriodo } from "../components/Periodo";

/** Contas e Despesas: o que saiu do caixa no período (por categoria, sem transferências entre contas próprias) e o
 *  que falta pagar (títulos do RET em aberto, por vencimento). Regras de cada categoria escritas no rodapé. */
const COR: Record<string, string> = {
  "Fornecedores": "var(--cor-1)", "Pessoal": "var(--cor-5)", "Tributos": "var(--cor-4)", "Despesas operacionais": "var(--cor-3)",
  "Despesas financeiras": "var(--cor-6)", "Retiradas dos sócios": "var(--cor-2)", "Investimentos": "var(--cor-8)",
  "Repasses": "var(--cor-7)", "Outros desembolsos": "var(--mudo)",
};
const FAIXAS: Record<string, string> = { "vencidas": "Vencidas", "7 dias": "Próximos 7 dias", "15 dias": "8 a 15 dias", "30 dias": "16 a 30 dias", "depois": "Depois de 30 dias" };
const SITUACAO_FORA: Record<string, string> = { no_malote: "No malote (já enviados)", aguardando_fatura: "Aguardando fatura do cartão", baixado_sem_prova: "Baixados no RET sem prova" };
type Aba = "categorias" | "fornecedores" | "lancamentos";
const reais = (v: number) => `R$ ${dinheiro(v)}`;
const pct = (v: number) => `${(v * 100).toFixed(1).replace(".", ",")}%`;
/** "00014 - FORNECEDOR GERAL" -> código à parte, nome legível. */
const fornecedor = (t: string) => { const m = /^(\d{3,6})\s*-\s*(.+)$/.exec(t.trim()); return m ? { codigo: m[1], nome: bonito(m[2]) } : { codigo: "", nome: bonito(t) }; };

/** Gasto: subiu = "+" vermelho; caiu = "−" verde. */
const Var = ({ a, b }: { a: number; b: number }) => {
  if (!b) return <span className="mudo">—</span>;
  const x = a / b - 1;
  return Math.abs(x) < 0.0005 ? <span className="mudo">=</span> : <em className={x > 0 ? "neg" : "pos"}>{x > 0 ? "+" : "−"}{percentual(Math.abs(x))}</em>;
};

export function ContasDespesas() {
  const avisar = useAviso();
  const [mf, setMf] = useState(0);
  const [d, setD] = useState<Dados | null>(null);
  const [erro, setErro] = useState("");
  const [aba, setAba] = useState<Aba>("categorias");
  const { de, ate } = usePeriodo(mf || 12, 12);
  const [ativo, setAtivo] = useState<number | null>(null);

  useEffect(() => {
    if (!mf) {   // primeira carga: o servidor diz quantos meses estão fechados
      api.despesas(1, 1).then((x) => setMf(x.meses_fechados)).catch((e) => avisar("erro", (e as Error).message));
      return;
    }
    setD(null);
    setErro("");
    api.despesas(de, ate).then(setD).catch((e) => setErro((e as Error).message));
  }, [mf, de, ate, avisar]);

  const barra = <div className="barra-caixa">{mf ? <FiltroPeriodo padrao={mf} limite={12} /> : null}</div>;
  const cab = (
    <header className="pagina-cab"><div className="pagina-titulo"><h1>Contas e Despesas</h1>
      <p className="sub">{d ? `${MESES_NOMES[d.meses[0] - 1]}${d.meses.length > 1 ? ` a ${MESES_NOMES[d.meses[d.meses.length - 1] - 1].toLowerCase()}` : ""} de ${d.ano} · ` : ""}o que saiu do caixa (pela data do pagamento) e o que falta pagar</p></div></header>
  );
  if (!d) return <section className="pagina">{cab}{barra}{erro ? <div className="cartao"><p>{erro}</p></div> : <Carregando texto="Somando os pagamentos…" />}</section>;

  const cat = Object.fromEntries(d.categorias.map((c) => [c.categoria, c]));
  const nomePer = (ms: number[]) => (ms.length === 1 ? MESES_NOMES[ms[0] - 1] : `${MESES_CURTOS[ms[0] - 1]}–${MESES_CURTOS[ms[ms.length - 1] - 1]}`);
  const ant = d.anteriores.length > 0;
  const card = (rotulo: string, c: string) => (
    <Metrica rotulo={rotulo} valor={valorCurto(cat[c]?.valor ?? 0)}
             detalhe={<>{d.total_pago ? pct((cat[c]?.valor ?? 0) / d.total_pago) : "—"} do pago{ant ? <> · <Var a={cat[c]?.valor ?? 0} b={cat[c]?.anterior ?? 0} /></> : null}</>} />
  );
  const vencidas = d.a_pagar.faixas.find((f) => f.faixa === "vencidas");
  const partes = d.categorias.filter((c) => c.valor || c.anterior).map((c) => ({ nome: c.categoria, atual: c.valor, anterior: c.anterior, cor: COR[c.categoria] }));
  const mesesGraf = Array.from({ length: Math.max(...d.meses) }, (_, i) => i + 1);
  const maiorFaixa = Math.max(...d.a_pagar.faixas.map((f) => f.valor), 1);

  return (
    <section className="pagina">
      {cab}{barra}
      <div className="grade-metricas grade-quatro">
        <Metrica rotulo="Total pago" valor={valorCurto(d.total_pago)}
                 detalhe={<>{ant ? <><Var a={d.total_pago} b={d.total_anterior} /> vs {nomePer(d.anteriores)} · </> : null}sem {valorCurto(d.transferencias_fora)} de transferências</>} />
        {card("Fornecedores", "Fornecedores")}
        {card("Tributos", "Tributos")}
        {card("Pessoal", "Pessoal")}
        {card("Despesas operacionais", "Despesas operacionais")}
        <Metrica rotulo="Contas a pagar" valor={valorCurto(d.a_pagar.total)} detalhe={`${d.a_pagar.faixas.reduce((s, f) => s + f.quantidade, 0)} boletos em aberto no RET`} />
        <Metrica rotulo="Vencidas" valor={valorCurto(vencidas?.valor ?? 0)} tom={vencidas?.valor ? "erro" : "ok"} detalhe={`${vencidas?.quantidade ?? 0} boletos em aberto vencidos`} />
        {card("Retiradas dos sócios", "Retiradas dos sócios")}
      </div>

      <div className="bloco"><div className="bloco-cab">Para onde foi o dinheiro<small>{nomePer(d.meses)}{ant ? ` · anel de dentro: ${nomePer(d.anteriores)}` : ""}</small></div>
        <div className="composicao composicao-unica" key={`${de}-${ate}`}>
          <Rosca partes={partes} ativo={ativo} aoAtivar={setAtivo} tamanho={210}
                 centro={{ rotulo: "pago no período", valor: valorCurto(d.total_pago).replace(" milhões", " mi").replace(" milhão", " mi"), detalhe: ant ? <><Var a={d.total_pago} b={d.total_anterior} /> <span className="mudo">vs {nomePer(d.anteriores)}</span></> : null }}
                 formato={(p, q, qa) => [valorCurto(p.atual), `${pct(q)} do pago`, ant ? `antes ${valorCurto(p.anterior)} (${pct(qa)})` : ""]} />
          <div className="composicao-lista">
            <div className="composicao-cab despesa-linha"><span>Categoria</span><span className="num">{nomePer(d.meses)}</span><span>Participação</span><span className="num">{ant ? `vs ${nomePer(d.anteriores)}` : ""}</span></div>
            {partes.map((p, i) => (
              <div key={p.nome} className={`composicao-item despesa-linha ${ativo === i ? "ativo" : ""}`} title={d.regras[p.nome]}
                   onMouseEnter={() => setAtivo(i)} onMouseLeave={() => setAtivo(null)}>
                <span className="composicao-nome"><i style={{ background: p.cor }} />{p.nome}</span>
                <span className="num">{reais(p.atual)}</span>
                <span className="despesa-part"><span className="fio"><i style={{ width: `${d.total_pago ? (p.atual / d.total_pago) * 100 : 0}%`, background: p.cor, animationDelay: `${i * 40}ms` }} /></span><small className="num">{d.total_pago ? pct(p.atual / d.total_pago) : "—"}</small></span>
                <span className="num">{ant ? <Var a={p.atual} b={p.anterior} /> : ""}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="grade-despesas">
        <div className="bloco"><div className="bloco-cab">Pagamentos mês a mês<small>total pago por mês{d.meses.length < mesesGraf.length ? " · período em destaque" : ""}</small></div>
          <div className="bloco-grafico">
            <ColunasEmpilhadas categorias={mesesGraf.map((m) => MESES_CURTOS[m - 1])} nomes={mesesGraf.map((m) => `${MESES_NOMES[m - 1]} de ${d.ano}`)} altura={280}
                               formato={reais} eixo={valorEixo} rotulo={(v) => valorCurto(v).replace("R$ ", "").replace(" milhões", " mi").replace(" milhão", " mi")}
                               destaque={d.meses.length < mesesGraf.length ? d.meses.map((m) => m - 1) : undefined}
                               partes={d.categorias.map((c) => ({ nome: c.categoria, cor: COR[c.categoria], valores: mesesGraf.map((m) => d.por_mes[m - 1]?.[c.categoria] ?? 0) }))} />
          </div>
          <div className="legenda legenda-bloco">{d.categorias.map((c) => <span key={c.categoria}><i className="quadrado" style={{ background: COR[c.categoria] }} />{c.categoria}</span>)}</div>
        </div>
        <div className="bloco"><div className="bloco-cab">Maiores
          <div className="segmentos segmentos-pequenos">
            <button className={aba === "categorias" ? "ativo" : ""} onClick={() => setAba("categorias")}>Contas</button>
            <button className={aba === "fornecedores" ? "ativo" : ""} onClick={() => setAba("fornecedores")}>Fornecedores</button>
            <button className={aba === "lancamentos" ? "ativo" : ""} onClick={() => setAba("lancamentos")}>Lançamentos</button>
          </div></div>
          <div key={aba} className="ranking-despesas">
            {aba === "categorias" && <Ranking formato={valorCurto} itens={d.contas.slice(0, 10).map((c) => ({ nome: bonito(c.conta), detalhe: pct(c.valor / d.total_pago), valor: c.valor, cor: COR[c.categoria] }))} />}
            {aba === "fornecedores" && <Ranking formato={valorCurto} itens={d.fornecedores.slice(0, 10).map((f) => ({ nome: f.fornecedor.startsWith("TÍTULOS SANTANDER") ? "Títulos Santander sem favorecido" : fornecedor(f.fornecedor).nome, detalhe: `${f.boletos} pgto${f.boletos > 1 ? "s" : ""}`, valor: f.valor, cor: COR.Fornecedores }))} />}
            {aba === "lancamentos" && <Ranking formato={valorCurto} itens={d.maiores.slice(0, 10).map((l) => ({ nome: bonito(l.descricao), detalhe: `${dataBR(l.data).slice(0, 5)} · ${l.banco}`, valor: l.valor, cor: COR[l.categoria] }))} />}
          </div>
          <p className="nota form-nota">{aba === "fornecedores" ? "Categoria Fornecedores, pelo nome do comprovante ou da descrição." : aba === "categorias" ? "Contas do plano que mais saíram do caixa; % sobre o pago." : "Maiores saídas individuais do período."}</p>
        </div>
      </div>

      <div className="grade-dash">
        <div className="bloco"><div className="bloco-cab">Contas a pagar por vencimento<small>boletos em aberto no RET · hoje {dataBR(d.hoje)}</small></div>
          <div className="vencimentos">
            {d.a_pagar.faixas.map((f, i) => (
              <div key={f.faixa} className="vencimento-linha">
                <span>{FAIXAS[f.faixa]}</span>
                <span className="fio"><i style={{ width: `${(f.valor / maiorFaixa) * 100}%`, background: f.faixa === "vencidas" ? "var(--erro)" : "var(--serie)", opacity: f.faixa === "vencidas" ? 0.8 : 0.85 - i * 0.12, animationDelay: `${i * 60}ms` }} /></span>
                <span className="num mudo">{f.quantidade}</span>
                <span className={`num ${f.faixa === "vencidas" && f.valor ? "neg" : ""}`}>{reais(f.valor)}</span>
              </div>
            ))}
            <div className="vencimento-linha vencimento-total"><span>Total em aberto</span><span /><span className="num">{d.a_pagar.faixas.reduce((s, f) => s + f.quantidade, 0)}</span><span className="num">{reais(d.a_pagar.total)}</span></div>
          </div>
          {d.a_pagar.fora.length > 0 && (
            <div className="vencimentos-fora"><small className="mudo">Fora do "a pagar" (situação própria no Contas a Pagar)</small>
              {d.a_pagar.fora.map((o) => <div key={o.situacao}><span>{SITUACAO_FORA[o.situacao] ?? o.situacao}</span><span className="num mudo">{o.quantidade}</span><span className="num">{reais(o.valor)}</span></div>)}
            </div>
          )}
        </div>
        <div className="bloco"><div className="bloco-cab">Próximos vencimentos<small>em aberto, do mais antigo</small></div>
          <div className="proximos">
            {d.a_pagar.proximos.slice(0, 40).map((p, i) => {
              const f = fornecedor(p.fornecedor);
              return (
                <div key={i} className="proximo">
                  <span className="proximo-data"><strong>{dataBR(p.vencimento).slice(0, 5)}</strong>
                    <small className={p.dias < 0 ? "neg" : "mudo"}>{p.dias < 0 ? `há ${Math.abs(p.dias)} d` : p.dias === 0 ? "hoje" : `em ${p.dias} d`}</small></span>
                  <span className="proximo-nome" title={p.fornecedor}>{f.nome}{f.codigo && <small> · {f.codigo}</small>}</span>
                  <span className="num">{reais(p.valor)}</span>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      <details className="regras-despesas">
        <summary>Como cada categoria é formada</summary>
        <ul>{Object.entries(d.regras).map(([k, v]) => <li key={k}><strong>{k}:</strong> {v}</li>)}
          <li><strong>Fora do total:</strong> grupo 12 (transferências entre contas próprias e aplicações) — {reais(d.transferencias_fora)} no período.</li></ul>
      </details>
    </section>
  );
}
