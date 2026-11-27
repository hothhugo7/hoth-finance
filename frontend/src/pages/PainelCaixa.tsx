import { useEffect, useState } from "react";
import { api, bonito, dinheiro, MESES_CURTOS, MESES_NOMES, PainelCaixa as Dados, valorCurto, valorEixo } from "../api";
import { Grafico } from "../components/Grafico";
import { Colunas, ColunasEmpilhadas, ColunasLinha, Ranking, VariacaoLinha } from "../components/GraficoBarras";
import { Cascata, SaldoTendencia } from "../components/GraficoCaixa";
import { Carregando, Metrica, useAviso } from "../components/ui";
import { FiltroPeriodo, usePeriodo } from "../components/Periodo";

/** Painéis do Fluxo de Caixa. Realizado: a geração de caixa a partir da DFC (fecha com o total da aba DFC).
 *  Projetado: o que já está programado no RET, a tendência (média dos 3 últimos meses fechados) e o que falta provisionar. */
const reais = (v: number) => `R$ ${dinheiro(v)}`;
const curto = (v: number) => valorCurto(v).replace(" milhões", " mi").replace(" milhão", " mi");
const semRS = (v: number) => curto(v).replace("R$ ", "");
const pct = (v: number) => `${(v * 100).toFixed(1).replace(".", ",")}%`;
const soma = (xs: number[], de: number, ate: number) => xs.slice(de - 1, ate).reduce((s, x) => s + x, 0);
const nomeMeses = (ms: number[]) => (ms.length === 1 ? MESES_NOMES[ms[0] - 1] : `${MESES_CURTOS[ms[0] - 1]}–${MESES_CURTOS[ms[ms.length - 1] - 1]}`);

let cache: Promise<Dados> | null = null;
function usePainel() {
  const avisar = useAviso();
  const [d, setD] = useState<Dados | null>(null);
  useEffect(() => {
    cache = cache ?? api.caixaPainel();
    cache.then(setD).catch((e) => { cache = null; avisar("erro", (e as Error).message); });
    return () => { cache = null; };   // ao sair da tela, a próxima abertura busca de novo
  }, [avisar]);
  return d;
}

export function PainelRealizado() {
  const d = usePainel();
  const per = usePeriodo(d?.realizado.meses_fechados || 12, 12);
  if (!d) return <Carregando texto="Montando a geração de caixa…" />;
  const r = d.realizado, mf = r.meses_fechados || r.ultimo_mes;
  const { de, ate } = per;
  const fim = Math.max(ate, mf);
  const meses = Array.from({ length: fim }, (_, i) => i + 1);
  const rot = meses.map((m) => MESES_CURTOS[m - 1]);
  const nomes = meses.map((m) => `${MESES_NOMES[m - 1]} de ${r.ano}${m > mf ? " (em aberto)" : ""}`);
  const s = (k: keyof Dados["realizado"]) => soma(r[k] as number[], de, ate);
  const pago = -(s("saidas_operacionais") + s("repasses") + s("retiradas") + s("investimentos") + Math.min(0, s("outros")));
  const saldoIni = de === 1 ? r.saldo_inicial : r.saldo_final[de - 2];
  const saldoFim = r.saldo_final[ate - 1];
  const ger = s("geracao_caixa"), op = s("geracao_operacional"), rec = s("recebimentos");
  const pagoMes = meses.map((m) => -(r.saidas_operacionais[m - 1] + r.repasses[m - 1] + r.retiradas[m - 1] + r.investimentos[m - 1] + Math.min(0, r.outros[m - 1])));

  return (
    <div className="painel-caixa">
      <div className="barra-caixa"><FiltroPeriodo padrao={mf} limite={12} /></div>

      <div className="grade-metricas grade-cinco">
        <Metrica rotulo="Recebido" valor={curto(rec)} detalhe="entradas dos bancos, inclui trocas de cartão" />
        <Metrica rotulo="Pago" valor={curto(pago)} detalhe="sem transferências e aplicações" />
        <Metrica rotulo="Geração operacional" valor={curto(op)} tom={op < 0 ? "erro" : undefined} detalhe={`${rec ? pct(op / rec) : "—"} do recebido`} />
        <Metrica rotulo="Geração de caixa" valor={curto(ger)} tom={ger < 0 ? "erro" : "ok"} detalhe="depois de repasses, retiradas e investimentos" />
        <Metrica rotulo="Saldo nos bancos" valor={curto(saldoFim)} tom={saldoFim < 0 ? "erro" : undefined}
                 detalhe={<>{saldoFim - saldoIni >= 0 ? "+" : "−"}{curto(Math.abs(saldoFim - saldoIni))} no período</>} />
      </div>

      <div className="bloco"><div className="bloco-cab">Da geração operacional ao saldo<small>{nomeMeses(Array.from({ length: ate - de + 1 }, (_, i) => de + i))} · pela data do pagamento, fecha com a DFC</small></div>
        <div className="bloco-grafico" key={`${de}-${ate}`}>
          <Cascata formato={valorEixo} rotulo={semRS} altura={300} passos={[
            { nome: "Geração operacional", valor: op, total: true },
            { nome: "Repasses", valor: s("repasses") },
            { nome: "Retiradas", valor: s("retiradas") },
            { nome: "Investimentos", valor: s("investimentos") },
            { nome: "Outros", valor: s("outros") },
            { nome: "Geração de caixa", valor: ger, total: true },
            { nome: "Mov. bancárias", valor: s("movimentacoes") },
            { nome: "Variação do saldo", valor: s("variacao"), total: true },
          ]} />
        </div>
        <p className="nota form-nota">Geração operacional = recebido {curto(rec)} − saídas operacionais {curto(-s("saidas_operacionais"))} (fornecedores, pessoal, tributos, despesas operacionais e financeiras). Repasses: troca de cartão, devolução e troco
          (a entrada da troca já está no recebido). Mov. bancárias: grupo 12 (aplicação, resgate, ajuste de saldo).</p>
      </div>

      <div className="grade-dash">
        <div className="bloco"><div className="bloco-cab">Geração de caixa mês a mês<small>positivo: sobrou caixa · negativo: consumiu</small></div>
          <div className="bloco-grafico">
            <VariacaoLinha categorias={rot} nomes={nomes} altura={240} valores={meses.map((m) => r.geracao_caixa[m - 1])} formato={reais} eixo={valorEixo} rotulo={semRS}
                           detalhes={meses.map((m) => `operacional ${curto(r.geracao_operacional[m - 1])}`)} />
          </div>
        </div>
        <div className="bloco"><div className="bloco-cab">Saldo nos bancos<small>fim de cada mês, pelo sistema</small></div>
          <div className="bloco-grafico">
            <Grafico altura={240} rotulos={rot} nomes={nomes} marcadores rotuloFinal={curto} faixa={[de - 1, ate - 1]}
                     series={[{ nome: "Saldo", valores: meses.map((m) => r.saldo_final[m - 1]), area: true }]} />
          </div>
        </div>
      </div>

      <div className="grade-dash">
        <div className="bloco"><div className="bloco-cab">Recebido × pago<span className="legenda"><span><i />Recebido</span><span><i className="tracejada" />Pago</span></span></div>
          <div className="bloco-grafico">
            <Grafico altura={240} rotulos={rot} nomes={nomes} faixa={[de - 1, ate - 1]} formato={reais}
                     series={[{ nome: "Recebido", valores: meses.map((m) => r.recebimentos[m - 1]), area: true }, { nome: "Pago", valores: pagoMes, tracejada: true, cor: "var(--cor-2)" }]} />
          </div>
        </div>
        <div className="bloco"><div className="bloco-cab">Geração operacional<small>colunas: R$ · linha: % do recebido</small></div>
          <div className="bloco-grafico">
            <ColunasLinha categorias={rot} nomes={nomes} altura={240} formatoColuna={reais} eixoColuna={valorEixo} formatoLinha={pct}
                          colunas={{ nome: "Geração operacional", valores: meses.map((m) => r.geracao_operacional[m - 1]), cor: "var(--serie)" }}
                          linha={{ nome: "% do recebido", valores: meses.map((m) => (r.recebimentos[m - 1] ? r.geracao_operacional[m - 1] / r.recebimentos[m - 1] : 0)), cor: "var(--cor-3)" }} />
          </div>
        </div>
      </div>
    </div>
  );
}

export function PainelProjetado() {
  const d = usePainel();
  if (!d) return <Carregando texto="Calculando a tendência…" />;
  const r = d.realizado, p = d.projetado;
  const base = p.meses_base.length ? nomeMeses(p.meses_base) : "—";
  const prox4 = p.semanas.slice(0, 4);
  const prog30 = prox4.reduce((x, w) => x + w.programado, 0), tit30 = prox4.reduce((x, w) => x + w.titulos, 0);
  const est30 = prox4.reduce((x, w) => x + w.recebimento_estimado + w.entradas_lancadas, 0);
  const mesRot = (a: number, m: number) => `${MESES_CURTOS[m - 1]}${a !== r.ano ? `/${String(a).slice(2)}` : ""}`;
  const ult = p.mes_saldo || r.ultimo_mes;
  const rotSaldo = [...Array.from({ length: ult }, (_, i) => MESES_CURTOS[i]),
    ...p.tendencia_saldo.map((_, i) => { return MESES_CURTOS[(ult + i) % 12]; })];
  const nomesSaldo = rotSaldo.map((x, i) => (i < ult ? `${MESES_NOMES[i]} de ${r.ano}${i === ult - 1 ? " (até hoje)" : ""}` : `${x} · média de ${base}`));
  const dia = (iso: string) => iso.slice(8, 10) + "/" + iso.slice(5, 7);

  return (
    <div className="painel-caixa">
      <div className="grade-metricas grade-cinco">
        <Metrica rotulo="Saldo hoje" valor={curto(p.saldo_atual)} tom={p.saldo_atual < 0 ? "erro" : undefined} detalhe={`bancos pelo sistema, lançamentos até ${MESES_NOMES[ult - 1].toLowerCase()}`} />
        <Metrica rotulo="Vencidos em aberto" valor={curto(p.vencidos.valor)} tom={p.vencidos.valor ? "erro" : "ok"} detalhe={`${p.vencidos.quantidade} boletos do RET`} />
        <Metrica rotulo="Programado 30 dias" valor={curto(prog30)} detalhe={`${tit30} boletos, com os vencidos`} />
        <Metrica rotulo="Recebimento 30 dias" valor={curto(est30)} detalhe="estimado: média recente por dia da semana" />
        <Metrica rotulo="Tendência mensal" valor={curto(p.media.geracao_caixa)} tom={p.media.geracao_caixa < 0 ? "erro" : "ok"} detalhe={`geração de caixa, média de ${base}`} />
      </div>

      <div className="grade-dash">
        <div className="bloco"><div className="bloco-cab">Próximas 5 semanas
          <span className="legenda"><span><i className="quadrado" style={{ background: "var(--cor-3)" }} />Recebimento estimado</span><span><i className="quadrado" style={{ background: "var(--serie)" }} />Programado no RET</span></span></div>
          <div className="bloco-grafico">
            <Colunas categorias={p.semanas.map((w) => `${dia(w.inicio)}`)} formato={reais} eixo={valorEixo} rotulo={semRS} altura={250} titulo="Semana"
                     series={[{ nome: "Recebimento estimado", valores: p.semanas.map((w) => w.recebimento_estimado + w.entradas_lancadas), cor: "var(--cor-3)" },
                       { nome: "Programado no RET", valores: p.semanas.map((w) => w.programado), cor: "var(--serie)" }]} />
          </div>
          <p className="nota form-nota">Semana que começa no dia indicado. A primeira inclui os {p.vencidos.quantidade} vencidos em aberto. O recebimento é estimativa (vendas
            médias por dia da semana) somada às entradas que você lançou.</p>
        </div>
        <div className="bloco"><div className="bloco-cab">Tendência do saldo<small>realizado e, tracejado, a média de geração de {base}</small></div>
          <div className="bloco-grafico">
            <SaldoTendencia rotulos={rotSaldo} nomes={nomesSaldo} realizado={r.saldo_final.slice(0, ult)} tendencia={p.tendencia_saldo} formato={reais} eixo={valorEixo} />
          </div>
          <p className="nota form-nota">Se a geração de caixa continuar como na média de {base}, o saldo segue a linha tracejada. É tendência, não previsão.</p>
        </div>
      </div>

      <div className="grade-despesas">
        <div className="bloco"><div className="bloco-cab">Provisão das saídas operacionais<small>média de {base}: {curto(-p.media.saidas_operacionais)} por mês</small></div>
          <div className="bloco-grafico">
            <ColunasEmpilhadas categorias={p.meses.map((m) => mesRot(m.ano, m.mes))} nomes={p.meses.map((m) => `${MESES_NOMES[m.mes - 1]} de ${m.ano}`)} altura={250}
                               formato={reais} eixo={valorEixo} rotulo={semRS}
                               partes={[{ nome: "Já pago", cor: "var(--cor-1)", valores: p.meses.map((m) => m.ja_pago) },
                                 { nome: "Programado no RET", cor: "var(--serie)", valores: p.meses.map((m) => m.programado) },
                                 { nome: "A provisionar (estimado)", cor: "var(--cor-8)", valores: p.meses.map((m) => m.a_provisionar) }]} />
          </div>
          <div className="legenda legenda-bloco"><span><i className="quadrado" style={{ background: "var(--cor-1)" }} />Já pago no mês</span>
            <span><i className="quadrado" style={{ background: "var(--serie)" }} />Programado no RET</span>
            <span><i className="quadrado" style={{ background: "var(--cor-8)" }} />A provisionar: média menos o que já existe</span></div>
          <div className="provisao-tabela">
            <div className="provisao-linha provisao-cab"><span>Mês</span><span className="num">Média</span><span className="num">Já pago</span><span className="num">Programado</span><span className="num">A provisionar</span></div>
            {p.meses.map((m) => (
              <div key={`${m.ano}-${m.mes}`} className="provisao-linha">
                <span>{MESES_NOMES[m.mes - 1]}{m.ano !== r.ano ? ` ${m.ano}` : ""}{m.corrente && <small className="mudo"> · mês atual</small>}</span>
                <span className="num mudo">{reais(m.saida_media)}</span><span className="num">{m.ja_pago ? reais(m.ja_pago) : "—"}</span>
                <span className="num">{reais(m.programado)}</span><span className="num"><strong>{reais(m.a_provisionar)}</strong></span>
              </div>
            ))}
          </div>
        </div>
        <div className="bloco"><div className="bloco-cab">Obrigações recorrentes<small>média mensal de {base}</small></div>
          <div className="ranking-despesas">
            <Ranking formato={curto} itens={p.provisoes.slice(0, 10).map((x) => ({ nome: bonito(x.conta), detalhe: x.categoria, valor: x.media,
              cor: x.categoria === "Pessoal" ? "var(--cor-5)" : "var(--cor-4)" }))} />
          </div>
          <p className="nota form-nota">Folha e impostos não costumam vir como boleto do RET, então quase sempre fazem parte do "a provisionar".
            Total: {curto(p.provisoes.reduce((x, i) => x + i.media, 0))} por mês.</p>
        </div>
      </div>
    </div>
  );
}
