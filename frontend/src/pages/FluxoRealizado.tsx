import { Fragment, useEffect, useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import { api, Dfc, dinheiro, MESES_CURTOS, MESES_NOMES } from "../api";
import { Carregando, Metrica, useAviso } from "../components/ui";
import { FiltroPeriodo, usePeriodo } from "../components/Periodo";

const sinal = (v: number) => (Math.abs(v) < 0.005 ? "" : `${v < 0 ? "−" : ""}${dinheiro(Math.abs(v))}`);
const nomeGrupo = (n: string) => n.replace(/\s*\(\s*[=+\-]\s*\)\s*$/, "");

/** Fluxo de caixa realizado: a DFC da planilha (pela data do pagamento), mês a mês, com saldo por banco. */
export function FluxoRealizado() {
  const avisar = useAviso();
  const [dados, setDados] = useState<Dfc | null>(null);
  const [abertos, setAbertos] = useState<Set<string>>(new Set());

  useEffect(() => {
    api.dfc().then(setDados).catch((e) => avisar("erro", (e as Error).message));
  }, [avisar]);
  const { de, ate } = usePeriodo(12, 12);   // o painel acima define o padrão (até o último mês fechado)
  if (!dados) return <Carregando texto="Calculando a DFC…" />;

  const meses = Array.from({ length: ate - de + 1 }, (_, i) => de + i);
  const soma = (v: number[]) => meses.reduce((s, m) => s + v[m - 1], 0);
  const operacionais = dados.grupos.filter((g) => g.natureza !== "Movimentação");
  const entradas = meses.map((m) => operacionais.filter((g) => g.natureza === "Entrada").reduce((s, g) => s + g.valores[m - 1], 0));
  const saidas = meses.map((m) => operacionais.filter((g) => g.natureza === "Saída").reduce((s, g) => s + g.valores[m - 1], 0));
  const totEnt = entradas.reduce((s, v) => s + v, 0), totSai = saidas.reduce((s, v) => s + v, 0);
  const saldoFinal = dados.bancos.reduce((s, b) => s + b.final[ate - 1], 0);
  const saldoInicial = dados.bancos.reduce((s, b) => s + b.inicial[de - 1], 0);
  const controle = soma(dados.sem_classificacao) + soma(dados.conta_invalida);
  const alternar = (c: string) => setAbertos((a) => { const n = new Set(a); if (n.has(c)) n.delete(c); else n.add(c); return n; });
  const celulas = (v: number[], cls = "") => (
    <>{meses.map((m) => <td key={m} className={`num ${cls}`}>{sinal(v[m - 1])}</td>)}<td className={`num ${cls}`}><strong>{sinal(soma(v))}</strong></td></>
  );

  return (
    <>
      <div className="barra-caixa">
        <span className="nota">Mesmo período do painel acima ({MESES_NOMES[de - 1]}{de !== ate ? ` a ${MESES_NOMES[ate - 1].toLowerCase()}` : ""}).</span>
        <span className="nota">Lançamentos até {MESES_NOMES[(dados.ultimo_mes || 1) - 1].toLowerCase()} de {dados.ano}{dados.ultimo_mes && ate >= dados.ultimo_mes ? " (mês em andamento)" : ""}</span>
      </div>

      <div className="grade-metricas">
        <Metrica rotulo="Entradas operacionais" valor={dinheiro(totEnt)} tom="ok" detalhe={`${meses.length} ${meses.length > 1 ? "meses" : "mês"}`} />
        <Metrica rotulo="Saídas" valor={dinheiro(Math.abs(totSai))} tom="alerta" detalhe="sem transferências entre contas" />
        <Metrica rotulo="Geração de caixa" valor={sinal(totEnt + totSai) || "0,00"} tom={totEnt + totSai < 0 ? "alerta" : "ok"} detalhe="entradas − saídas" />
        <Metrica rotulo="Saldo dos bancos" valor={dinheiro(saldoFinal)} detalhe={`início do período: ${dinheiro(saldoInicial)}`} />
      </div>
      {Math.abs(controle) > 0.005 && <p className="mini alerta">R$ {sinal(controle)} no período sem classificação ou com conta inválida — corrija em Lançamentos.</p>}

      <div className="bloco">
        <div className="bloco-cab">DFC — por grupo e conta<small>clique no grupo para abrir as contas</small></div>
        <div className="tabela-rolagem">
          <table className="tabela tabela-dfc">
            <thead><tr><th>Grupo / conta</th>{meses.map((m) => <th key={m} className="num">{MESES_CURTOS[m - 1]}</th>)}<th className="num">Total</th></tr></thead>
            <tbody>
              {dados.grupos.map((g) => (
                <Fragment key={g.codigo}>
                  <tr className="linha-grupo clicavel" onClick={() => alternar(g.codigo)}>
                    <td>{abertos.has(g.codigo) ? <ChevronDown size={14} /> : <ChevronRight size={14} />} <strong>{nomeGrupo(g.nome)}</strong></td>
                    {celulas(g.valores)}
                  </tr>
                  {abertos.has(g.codigo) && g.contas.map((c) => (
                    <tr key={c.codigo}><td className="conta-ajuste"><span>{c.conta}</span><small>{c.codigo}</small></td>{celulas(c.valores, "mudo")}</tr>
                  ))}
                </Fragment>
              ))}
              {dados.sem_classificacao.some((v) => v) && <tr><td>Sem classificação</td>{celulas(dados.sem_classificacao, "erro")}</tr>}
              {dados.conta_invalida.some((v) => v) && <tr><td>Conta inválida</td>{celulas(dados.conta_invalida, "erro")}</tr>}
              <tr className="linha-grupo"><td><strong>Variação do caixa (todos os bancos)</strong></td>{celulas(dados.total)}</tr>
            </tbody>
          </table>
        </div>
      </div>

      <div className="bloco">
        <div className="bloco-cab">Saldo por banco<small>saldo inicial do ano + movimento; informado = saldo do extrato</small></div>
        <div className="tabela-rolagem">
          <table className="tabela">
            <thead><tr><th>Banco</th><th className="num">Início de {MESES_CURTOS[de - 1]}</th><th className="num">Movimento</th><th className="num">Fim de {MESES_CURTOS[ate - 1]}</th><th className="num">Informado (início do mês seguinte)</th></tr></thead>
            <tbody>
              {dados.bancos.map((b) => {
                const info = ate < 12 ? b.informado[ate] : null;
                const dif = info !== null && info !== undefined ? info - b.final[ate - 1] : null;
                return (
                  <tr key={b.banco}>
                    <td>{b.banco} <span className="mudo">· {b.tipo}</span></td>
                    <td className="num">{dinheiro(b.inicial[de - 1])}</td>
                    <td className="num">{sinal(soma(b.movimento)) || "0,00"}</td>
                    <td className="num"><strong>{dinheiro(b.final[ate - 1])}</strong></td>
                    <td className={`num ${dif !== null && Math.abs(dif) > 0.005 ? "erro" : ""}`}>
                      {info !== null && info !== undefined ? <>{dinheiro(info)}{dif !== null && Math.abs(dif) > 0.005 && <small> (dif. {sinal(dif)})</small>}</> : <span className="mudo">—</span>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}
