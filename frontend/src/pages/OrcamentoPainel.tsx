import { useEffect, useState } from "react";
import { api, bonito, dinheiro, Dre, LinhaDre, MESES_CURTOS, MESES_NOMES, valorCurto, valorEixo } from "../api";
import { Grafico } from "../components/Grafico";
import { Colunas, Ranking, VariacaoLinha } from "../components/GraficoBarras";
import { Carregando, Metrica, useAviso } from "../components/ui";
import { FiltroPeriodo, usePeriodo } from "../components/Periodo";

/** Painel do orçamento: orçado × realizado sobre a DRE oficial (/api/dre), sem cálculo novo.
 *  Desvio = realizado − orçado, com sinal: como despesa é negativa, desvio positivo é SEMPRE favorável
 *  (vendeu mais ou gastou menos). Projeção do ano = realizado dos meses fechados + orçado dos meses que faltam. */
type Grupo = Extract<LinhaDre, { tipo: "grupo" }>;
type Resultado = Extract<LinhaDre, { tipo: "resultado" }>;
const reais = (v: number) => `R$ ${dinheiro(v)}`;
const curto = (v: number) => valorCurto(v).replace(" milhões", " mi").replace(" milhão", " mi");
const semRS = (v: number) => curto(v).replace("R$ ", "");
const pct = (v: number) => `${(v * 100).toFixed(1).replace(".", ",")}%`;
const soma = (xs: number[], de: number, ate: number) => xs.slice(de - 1, ate).reduce((s, x) => s + x, 0);
const media = (xs: number[], ms: number[]) => (ms.length ? ms.reduce((s, m) => s + xs[m - 1], 0) / ms.length : 0);

/** Desvio com cor: positivo = favorável (verde), negativo = desfavorável (vermelho). */
function Desvio({ real, orc, so }: { real: number; orc: number; so?: "pct" | "valor" }) {
  const d = real - orc;
  if (!orc && !real) return <span className="mudo">—</span>;
  const cls = Math.abs(d) < 0.005 ? "mudo" : d > 0 ? "pos" : "neg";
  const p = orc && Math.sign(orc) === Math.sign(real) ? d / Math.abs(orc) : null;   // sinais opostos: % não tem sentido
  if (so === "pct" && p === null) so = "valor";
  return (
    <em className={cls}>
      {so !== "pct" && <>{d > 0 ? "+" : d < 0 ? "−" : ""}{curto(Math.abs(d)).replace("R$ ", "")}</>}
      {so !== "valor" && p !== null && <>{so ? "" : " · "}{p > 0 ? "+" : p < 0 ? "−" : ""}{pct(Math.abs(p))}</>}
    </em>
  );
}

export function OrcamentoPainel() {
  const avisar = useAviso();
  const [d, setD] = useState<Dre | null>(null);
  const [lado, setLado] = useState<"estouros" | "economias">("estouros");
  const per = usePeriodo(d?.meses_fechados || 12);
  useEffect(() => { api.dre().then(setD).catch((e) => avisar("erro", (e as Error).message)); }, [avisar]);
  if (!d) return <Carregando texto="Comparando orçado e realizado…" />;

  const mf = d.meses_fechados || 1;
  const { de, ate } = per;
  const grupos = d.linhas.filter((l): l is Grupo => l.tipo === "grupo");
  const resultados = d.linhas.filter((l): l is Resultado => l.tipo === "resultado");
  const fat = grupos.find((g) => g.base) ?? grupos[0];
  const ebitda = resultados.find((r) => r.nome.toUpperCase().includes("EBITDA")) ?? resultados[0];
  const lucro = resultados[resultados.length - 1];
  const temOrc = grupos.some((g) => g.orcado.some((x) => x));
  const base3 = Array.from({ length: Math.min(3, mf) }, (_, i) => mf - i).reverse();
  const meses = Array.from({ length: 12 }, (_, i) => i + 1);
  const rot = meses.map((m) => MESES_CURTOS[m - 1]);
  const nomes = meses.map((m) => `${MESES_NOMES[m - 1]} de ${d.ano}${m > mf ? " (orçado)" : ""}`);

  // projeção do ano: realizado até o último mês fechado + orçado dos meses seguintes (e a leitura pela tendência)
  const proj = (real: number[], orc: number[]) => soma(real, 1, mf) + soma(orc, mf + 1, 12);
  const projTend = (real: number[]) => soma(real, 1, mf) + media(real, base3) * (12 - mf);
  const acum = (xs: number[]) => xs.reduce<number[]>((a, x, i) => [...a, (a[i - 1] ?? 0) + x], []);
  const ebReal = ebitda.valores, ebOrc = ebitda.orcado;
  const ebProjSerie = acum(meses.map((m) => (m <= mf ? ebReal[m - 1] : ebOrc[m - 1])));

  const contas = grupos.flatMap((g) => g.contas.map((c) => ({ ...c, grupo: g.nome, real: soma(c.valores, de, ate), orc: soma(c.orcado, de, ate) })))
    .filter((c) => c.orc || c.real);
  const desvios = contas.map((c) => ({ ...c, d: c.real - c.orc })).filter((c) => c.orc);
  const lista = lado === "estouros" ? desvios.filter((c) => c.d < -0.005).sort((a, b) => a.d - b.d) : desvios.filter((c) => c.d > 0.005).sort((a, b) => b.d - a.d);
  const semOrc = contas.filter((c) => !c.orc && Math.abs(c.real) > 0.005).sort((a, b) => Math.abs(b.real) - Math.abs(a.real));
  const nomePer = de === ate ? MESES_NOMES[de - 1] : `${MESES_CURTOS[de - 1]}–${MESES_CURTOS[ate - 1]}`;

  if (!temOrc) return <p className="nota vazio">Não há orçamento lançado para {d.ano}. Preencha na aba Orçamento (previsto).</p>;
  const card = (rotulo: string, real: number[], orc: number[]) => (
    <Metrica rotulo={rotulo} valor={curto(soma(real, de, ate))} detalhe={<>orçado {curto(soma(orc, de, ate))} · <Desvio real={soma(real, de, ate)} orc={soma(orc, de, ate)} so="pct" /></>} />
  );

  return (
    <div className="painel-caixa">
      <div className="barra-caixa"><FiltroPeriodo padrao={mf} limite={mf} /><span className="nota">só meses fechados</span></div>

      <div className="grade-metricas grade-cinco">
        {card("Faturamento", fat.valores, fat.orcado)}
        {card("EBITDA", ebReal, ebOrc)}
        {card("Lucro líquido", lucro.valores, lucro.orcado)}
        <Metrica rotulo="EBITDA projetado no ano" valor={curto(proj(ebReal, ebOrc))}
                 detalhe={<>orçado {curto(soma(ebOrc, 1, 12))} · <Desvio real={proj(ebReal, ebOrc)} orc={soma(ebOrc, 1, 12)} so="pct" /></>} />
        <Metrica rotulo="Pela tendência" valor={curto(projTend(ebReal))}
                 detalhe={`EBITDA se ${MESES_CURTOS[base3[0] - 1].toLowerCase()}–${MESES_CURTOS[mf - 1].toLowerCase()} se repetir (estimativa)`} />
      </div>

      <div className="grade-dash">
        <div className="bloco"><div className="bloco-cab">Faturamento: orçado × realizado
          <span className="legenda"><span><i className="quadrado" style={{ background: "var(--mudo)" }} />Orçado</span><span><i className="quadrado" style={{ background: "var(--serie)" }} />Realizado</span></span></div>
          <div className="bloco-grafico">
            <Colunas categorias={rot.slice(0, mf)} formato={reais} eixo={valorEixo} rotulo={semRS} altura={250} titulo="Mês"
                     series={[{ nome: "Orçado", valores: fat.orcado.slice(0, mf), tom: "anterior" }, { nome: "Realizado", valores: fat.valores.slice(0, mf), cor: "var(--serie)" }]} />
          </div>
        </div>
        <div className="bloco"><div className="bloco-cab">Desvio do EBITDA mês a mês<small>realizado − orçado · acima de zero: melhor que o plano</small></div>
          <div className="bloco-grafico">
            <VariacaoLinha categorias={rot.slice(0, mf)} nomes={nomes.slice(0, mf)} altura={250} formato={reais} eixo={valorEixo} rotulo={semRS}
                           valores={meses.slice(0, mf).map((m) => ebReal[m - 1] - ebOrc[m - 1])}
                           detalhes={meses.slice(0, mf).map((m) => `realizado ${curto(ebReal[m - 1])} · orçado ${curto(ebOrc[m - 1])}`)} />
          </div>
        </div>
      </div>

      <div className="bloco"><div className="bloco-cab">EBITDA acumulado no ano
        <span className="legenda"><span><i />Realizado até {MESES_CURTOS[mf - 1].toLowerCase()}, depois orçado</span><span><i className="tracejada" />Orçado</span></span></div>
        <div className="bloco-grafico">
          <Grafico altura={250} rotulos={rot} nomes={nomes} formato={reais} marcadores rotuloFinal={curto} faixa={[0, mf - 1]}
                   series={[{ nome: "Projeção", valores: ebProjSerie, area: true }, { nome: "Orçado", valores: acum(ebOrc), tracejada: true }]} />
        </div>
        <p className="nota form-nota">Faixa em destaque: meses fechados (realizado). Daí em diante a linha segue o orçado de cada mês, e o fim dela é o EBITDA projetado no ano.</p>
      </div>

      <div className="bloco"><div className="bloco-cab">Orçado × realizado por grupo<small>{nomePer} · e projeção do ano</small></div>
        <div className="tabela-rolagem tabela-sem-borda">
          <table className="tabela tabela-orc">
            <thead><tr><th>Grupo</th><th className="num">Orçado</th><th className="num">Realizado</th><th className="num">Desvio</th><th className="orc-barra-cab">Execução</th>
              <th className="num">Projeção do ano</th><th className="num">Orçado no ano</th><th className="num">Diferença</th></tr></thead>
            <tbody>
              {d.linhas.map((l, i) => {
                const real = soma(l.valores, de, ate), orc = soma(l.orcado, de, ate);
                const pAno = proj(l.valores, l.orcado), oAno = soma(l.orcado, 1, 12);
                const exec = orc && Math.sign(orc) === Math.sign(real) ? real / orc : null;
                if (l.tipo === "grupo" && !orc && !real && !oAno) return null;
                return (
                  <tr key={i} className={l.tipo === "resultado" ? "linha-resultado" : ""}>
                    <td>{l.tipo === "resultado" ? l.nome.replace(/\s*\(\s*=\s*\)\s*/, "") : bonito(l.nome.replace(/\s*\(\s*[=+-]\s*\)\s*/, ""))}</td>
                    <td className="num mudo">{reais(orc)}</td><td className="num">{reais(real)}</td>
                    <td className="num"><Desvio real={real} orc={orc} /></td>
                    <td><span className="orc-exec"><span className="fio"><i style={{ width: `${exec === null ? 0 : Math.min(100, Math.abs(exec) * 100)}%`, background: real - orc >= 0 ? "var(--ok)" : "var(--erro)", opacity: 0.7 }} /></span>
                      <small>{exec === null ? "—" : pct(Math.abs(exec))}</small></span></td>
                    <td className="num">{reais(pAno)}</td><td className="num mudo">{reais(oAno)}</td>
                    <td className="num"><Desvio real={pAno} orc={oAno} so="valor" /></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="nota form-nota">Execução: realizado ÷ orçado (sem % quando orçado e realizado têm sinais opostos, ex.: EBITDA orçado negativo). Desvio em verde = melhor que o plano (vendeu mais ou gastou menos); vermelho = pior. Projeção do ano = realizado até {MESES_NOMES[mf - 1].toLowerCase()} + orçado de {mf < 12 ? MESES_NOMES[mf].toLowerCase() : "—"} a dezembro.</p>
      </div>

      <div className="grade-despesas">
        <div className="bloco"><div className="bloco-cab">{lado === "estouros" ? "Maiores estouros" : "Maiores economias"}<small>{nomePer}</small>
          <div className="segmentos segmentos-pequenos">
            <button className={lado === "estouros" ? "ativo" : ""} onClick={() => setLado("estouros")}>Estouros</button>
            <button className={lado === "economias" ? "ativo" : ""} onClick={() => setLado("economias")}>Economias</button>
          </div></div>
          <div className="ranking-despesas" key={lado}>
            <Ranking formato={(v) => curto(Math.abs(v))} vazio={lado === "estouros" ? "Nenhuma conta acima do orçado." : "Nenhuma conta abaixo do orçado."}
                     itens={lista.slice(0, 10).map((c) => ({ nome: bonito(c.conta), detalhe: `orçado ${curto(Math.abs(c.orc))}${c.orc ? ` · ${pct(Math.abs(c.d / c.orc))}` : ""}`,
                       valor: Math.abs(c.d), cor: lado === "estouros" ? "var(--erro)" : "var(--ok)" }))} />
          </div>
          <p className="nota form-nota">Diferença entre o realizado e o orçado de cada conta. Estouro: receita abaixo ou despesa acima do plano.</p>
        </div>
        <div className="bloco"><div className="bloco-cab">Realizado sem orçamento<small>{semOrc.length} contas</small></div>
          <div className="ranking-despesas">
            <Ranking formato={(v) => curto(Math.abs(v))} vazio="Toda conta com valor tem orçamento."
                     itens={semOrc.slice(0, 10).map((c) => ({ nome: bonito(c.conta), detalhe: bonito(c.grupo.replace(/\s*\(\s*[=+-]\s*\)\s*/, "")), valor: Math.abs(c.real), cor: "var(--mudo)" }))} />
          </div>
          <p className="nota form-nota">Contas que tiveram valor no período mas não têm orçado — candidatas a entrar no próximo orçamento.</p>
        </div>
      </div>
    </div>
  );
}
