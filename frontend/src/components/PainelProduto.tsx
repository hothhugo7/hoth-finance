import { useEffect, useState } from "react";
import { TriangleAlert, X } from "lucide-react";
import { api, bonito, dinheiro, HistoricoProduto, MESES_CURTOS, MESES_NOMES } from "../api";
import { CORES_SETOR } from "./GraficoBarras";
import { Carregando, useAviso } from "./ui";

/** Etapa 7: painel lateral do produto nos Setores. Clique num produto (rankings, tabela, alertas) e abre aqui:
 *  os números do mês, a posição no setor e o histórico em todos os meses importados. Tudo vem dos relatórios do RET
 *  já conferidos (resultado.json); preço e custo médios = venda ÷ qtde e CMV ÷ qtde. */
export const abrirProduto = (codigo: string) => window.dispatchEvent(new CustomEvent("hoth:produto", { detail: codigo }));
export function useProdutoAberto(): [string | null, () => void] {
  const [c, setC] = useState<string | null>(null);
  useEffect(() => {
    const f = (e: Event) => setC(String((e as CustomEvent).detail));
    window.addEventListener("hoth:produto", f);
    return () => window.removeEventListener("hoth:produto", f);
  }, []);
  return [c, () => setC(null)];
}

const reais = (v: number) => `${v < 0 ? "−" : ""}R$ ${dinheiro(Math.abs(v))}`;
const num = (v: number) => `${v < 0 ? "−" : ""}${dinheiro(Math.abs(v))}`;
const pct = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${v < 0 ? "−" : ""}${Math.abs(v * 100).toFixed(1).replace(".", ",")}%`);
const qtd = (v: number) => v.toLocaleString("pt-BR", { maximumFractionDigits: 3 });
const nomePer = (p: string) => { const [a, m] = p.split("-").map(Number); return `${MESES_CURTOS[m - 1]}/${String(a).slice(2)}`; };
const nomePerLongo = (p: string) => { const [a, m] = p.split("-").map(Number); return `${MESES_NOMES[m - 1]} de ${a}`; };

/** Variação contra o mês anterior, sobre o |anterior| (prejuízo que diminui = melhora). `menor` = cair é bom (custo). */
function Var({ a, b, pp, menor }: { a: number | null; b: number | null; pp?: boolean; menor?: boolean }) {
  if (a === null || b === null || (!pp && !b)) return <span className="mudo">—</span>;
  const x = pp ? (a - b) * 100 : (a - b) / Math.abs(b);
  if (Math.abs(x) < (pp ? 0.05 : 0.0005)) return <span className="mudo">=</span>;
  const txt = pp ? `${Math.abs(x).toFixed(1).replace(".", ",")} p.p.` : pct(Math.abs(x));
  return <em className={(x > 0) !== !!menor ? "pos" : "neg"}>{x > 0 ? "+" : "−"}{txt}</em>;
}

export function PainelProduto({ codigo, periodo, aoFechar }: { codigo: string; periodo: string; aoFechar: () => void }) {
  const avisar = useAviso();
  const [h, setH] = useState<HistoricoProduto[] | null>(null);
  useEffect(() => {
    setH(null);
    api.setoresProduto(codigo).then((r) => setH(r.historico)).catch((e) => avisar("erro", (e as Error).message));
  }, [codigo, avisar]);
  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === "Escape" && aoFechar();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [aoFechar]);

  const i = h ? h.findIndex((x) => x.periodo === periodo) : -1;
  const p = h && i >= 0 ? h[i] : h?.[h.length - 1];
  const ant = h && i > 0 ? h[i - 1] : null;
  const maiorVenda = h ? Math.max(...h.map((x) => x.venda), 1) : 1;
  const maiorLucro = h ? Math.max(...h.map((x) => Math.abs(x.lucro)), 1) : 1;
  const medio = (v: number | null, q: number) => (v === null || !q ? null : v / q);

  return (
    <>
      <div className="gaveta-fundo" onClick={aoFechar} />
      <aside className="gaveta" role="dialog" aria-label={`Produto ${codigo}`}>
        <div className="gaveta-cab">
          <div>
            <small className="mudo">{codigo}{p ? ` · ${p.setor} · ${p.un} · classe ${p.classe}` : ""}</small>
            <h3>{p ? bonito(p.produto) : "Produto"}</h3>
          </div>
          <button className="icone" aria-label="Fechar" onClick={aoFechar}><X size={16} /></button>
        </div>
        {!h ? <Carregando texto="Buscando o histórico do produto…" /> : !p ? <p className="nota vazio">Produto não encontrado nos meses importados.</p> : (
          <div className="gaveta-corpo">
            {p.periodo !== periodo && <p className="mini alerta">Não aparece em {nomePerLongo(periodo)}; mostrando {nomePerLongo(p.periodo)}.</p>}
            {p.regras.length > 0 && (
              <div className="produto-alerta"><TriangleAlert size={14} /><div><strong>Alerta em {nomePerLongo(p.periodo).toLowerCase()}</strong><span>{p.regras.join(" · ")} — explicar na reunião</span></div></div>
            )}

            <div className="produto-metricas">
              {([
                ["Venda", reais(p.venda), <Var a={p.venda} b={ant?.venda ?? null} />],
                ["Quantidade", `${qtd(p.qtde)} ${p.un}`, <Var a={p.qtde} b={ant?.qtde ?? null} />],
                ["Lucro RET", <span className={p.lucro < 0 ? "erro" : ""}>{reais(p.lucro)}</span>, <Var a={p.lucro} b={ant?.lucro ?? null} />],
                ["Margem", pct(p.margem), <Var a={p.margem} b={ant?.margem ?? null} pp />],
                ["Preço médio", medio(p.venda, p.qtde) === null ? "—" : reais(medio(p.venda, p.qtde)!), <Var a={medio(p.venda, p.qtde)} b={ant ? medio(ant.venda, ant.qtde) : null} />],
                ["Custo médio", medio(p.cmv, p.qtde) === null ? "—" : reais(medio(p.cmv, p.qtde)!), <Var a={medio(p.cmv, p.qtde)} b={ant ? medio(ant.cmv, ant.qtde) : null} menor />],
              ] as [string, React.ReactNode, React.ReactNode][]).map(([r, v, x]) => (
                <div key={r} className="produto-metrica"><span>{r}</span><strong>{v}</strong><small>{ant ? <>{x} <span className="mudo">vs {nomePer(ant.periodo)}</span></> : <span className="mudo">sem mês anterior</span>}</small></div>
              ))}
            </div>

            <div className="produto-posicao">
              <div><span className="mudo">Posição no {p.setor}</span><strong>{p.posicao_setor}º</strong><small className="mudo">de {p.produtos_setor} produtos</small></div>
              <div><span className="mudo">Da venda do setor</span><strong>{pct(p.part_setor)}</strong>
                <span className="fio"><i style={{ width: `${Math.min(100, (p.part_setor ?? 0) * 100 * 4)}%`, background: CORES_SETOR[p.setor] ?? "var(--serie)" }} /></span></div>
              <div><span className="mudo">Da venda da loja</span><strong>{pct(p.part_loja)}</strong>
                <span className="fio"><i style={{ width: `${Math.min(100, (p.part_loja ?? 0) * 100 * 10)}%`, background: "var(--serie)" }} /></span></div>
            </div>

            <div>
              <div className="gaveta-mes-titulo"><span>Histórico</span><small className="mudo">{h.length} {h.length > 1 ? "meses importados" : "mês importado"}</small></div>
              <div className="produto-historico">
                <div className="produto-hist-linha produto-hist-cab"><span>Mês</span><span /><span className="num">Venda</span><span className="num">Lucro</span><span className="num">Margem</span><span>ABC</span></div>
                {h.map((x, n) => (
                  <div key={x.periodo} className={`produto-hist-linha ${x.periodo === p.periodo ? "ativo" : ""}`}>
                    <span>{nomePer(x.periodo)}{x.regras.length > 0 && <span className="selo-alerta">!</span>}</span>
                    <span className="fio"><i style={{ width: `${(x.venda / maiorVenda) * 100}%`, background: CORES_SETOR[x.setor] ?? "var(--serie)", animationDelay: `${n * 50}ms` }} /></span>
                    <span className="num">{reais(x.venda)}</span>
                    <span className={`num ${x.lucro < 0 ? "erro" : ""}`} title={`lucro ${reais(x.lucro)}`}>
                      <span className="produto-lucro" style={{ opacity: 0.35 + 0.65 * Math.abs(x.lucro) / maiorLucro }}>{num(x.lucro)}</span></span>
                    <span className="num mudo">{pct(x.margem)}</span>
                    <span>{x.classe}</span>
                  </div>
                ))}
              </div>
            </div>
            <p className="nota">Números do relatório Curva ABC do RET, mês a mês. Preço médio = venda ÷ quantidade; custo médio = CMV ÷ quantidade.</p>
          </div>
        )}
      </aside>
    </>
  );
}
