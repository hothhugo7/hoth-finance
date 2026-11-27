import { useCallback, useEffect, useMemo, useState } from "react";
import { Save, Undo2, Wand2 } from "lucide-react";
import { api, dinheiro, LinhaOrcamento, MESES_CURTOS, MESES_NOMES, PainelOrcamento, valorBR } from "../api";
import { Carregando, Modal, useAviso } from "../components/ui";

type Grade = Record<string, number>; // "conta|mes" -> valor com sinal (despesa negativa, como na planilha)
type Visao = "previsto" | "comparar";
type Ferramenta = "copiar" | "reajuste" | "anual";

const k = (conta: string, mes: number) => `${conta}|${mes}`;
const sinalTexto = (v: number) => `${v < 0 ? "−" : ""}${Math.abs(v) % 1 ? dinheiro(Math.abs(v)) : Math.abs(v).toLocaleString("pt-BR")}`;
const centavos = (v: number) => Math.round(v * 100) / 100;

function paraGrade(linhas: LinhaOrcamento[]): Grade {
  const g: Grade = {};
  for (const l of linhas) g[k(l.conta, l.mes)] = (g[k(l.conta, l.mes)] ?? 0) + l.valor;
  return g;
}
// Se a planilha tiver a mesma conta/mês repetida, a grade soma as duas (como a DRE faz) e grava numa linha só.

export function Orcamento() {
  const avisar = useAviso();
  const [dados, setDados] = useState<PainelOrcamento | null>(null);
  const [grade, setGrade] = useState<Grade>({});
  const [visao, setVisao] = useState<Visao>("previsto");
  const [filtro, setFiltro] = useState("");
  const [todas, setTodas] = useState(false);
  const [editando, setEditando] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState("");
  const [revisando, setRevisando] = useState(false);
  const [conferido, setConferido] = useState(false);
  const [ferr, setFerr] = useState<Ferramenta>("copiar");
  const [alvo, setAlvo] = useState("");           // conta ou "grupo:<código>"
  const [origem, setOrigem] = useState(1);
  const [de, setDe] = useState(1);
  const [ate, setAte] = useState(12);
  const [numero, setNumero] = useState("");

  const carregar = useCallback(async () => {
    try {
      const d = await api.orcamento();
      setDados(d);
      setGrade(paraGrade(d.orcamento));
    } catch (e) {
      avisar("erro", (e as Error).message);
    }
  }, [avisar]);
  useEffect(() => { carregar(); }, [carregar]);

  const original = useMemo(() => (dados ? paraGrade(dados.orcamento) : {}), [dados]);
  const mudancas = useMemo(() => {
    const chaves = new Set([...Object.keys(original), ...Object.keys(grade)]);
    return [...chaves].filter((c) => centavos(original[c] ?? 0) !== centavos(grade[c] ?? 0)).sort();
  }, [original, grade]);

  if (!dados) return <section className="pagina"><Carregando texto="Carregando o orçamento…" /></section>;

  const contas = dados.contas;
  const porNome = Object.fromEntries(contas.map((c) => [c.nome, c]));
  const grupos = [...new Map(contas.map((c) => [c.grupo, c.grupo_nome])).entries()].sort((a, b) => a[0].localeCompare(b[0]));
  const valor = (conta: string, mes: number) => grade[k(conta, mes)] ?? 0;
  const temOrcamento = (conta: string) => MESES_CURTOS.some((_, i) => valor(conta, i + 1));
  const visiveis = contas.filter((c) => (!filtro || c.grupo === filtro) && (todas || temOrcamento(c.nome)));
  const fechados = dados.meses_fechados;
  const real = (conta: string, mes: number) => dados.realizado[conta]?.[mes - 1] ?? 0;

  const definir = (conta: string, mes: number, v: number) => setGrade((g) => {
    const n = { ...g };
    if (v) n[k(conta, mes)] = centavos(v); else delete n[k(conta, mes)];
    return n;
  });
  const comSinal = (conta: string, v: number) => (porNome[conta]?.saida ? -1 : 1) * Math.abs(v);
  const contasDoAlvo = () => (alvo.startsWith("grupo:") ? contas.filter((c) => c.grupo === alvo.slice(6)).map((c) => c.nome) : alvo ? [alvo] : []);

  const aplicarFerramenta = () => {
    const alvoContas = contasDoAlvo();
    if (!alvoContas.length) { avisar("erro", "Escolha a conta ou o grupo."); return; }
    const n = valorBR(numero);
    if (ferr !== "copiar" && n === null) { avisar("erro", "Digite o número."); return; }
    setGrade((g0) => {
      const g = { ...g0 };
      const por = (conta: string, mes: number, v: number) => { if (v) g[k(conta, mes)] = centavos(v); else delete g[k(conta, mes)]; };
      for (const conta of alvoContas) {
        for (let m = de; m <= ate; m++) {
          if (ferr === "copiar" && m !== origem) por(conta, m, g0[k(conta, origem)] ?? 0);
          if (ferr === "reajuste" && n !== null) por(conta, m, (g0[k(conta, m)] ?? 0) * (1 + n / 100));
          if (ferr === "anual" && n !== null) por(conta, m, comSinal(conta, n) / (ate - de + 1));
        }
      }
      return g;
    });
    avisar("ok", `Aplicado em ${alvoContas.length} conta(s), ${MESES_NOMES[de - 1]} a ${MESES_NOMES[ate - 1].toLowerCase()}. Grave para valer.`);
  };

  const gravar = async () => {
    setRevisando(false);
    setOcupado("Gravando o orçamento…");
    try {
      // Linhas que já existiam ficam (mesmo com 0) e, se não foram editadas, com o valor exato da planilha.
      const chaves = new Set([...Object.keys(original), ...Object.keys(grade).filter((c) => grade[c])]);
      const linhas: LinhaOrcamento[] = [...chaves].map((c) => {
        const [conta, mes] = c.split("|");
        const igual = centavos(original[c] ?? 0) === centavos(grade[c] ?? 0);
        return { ano: dados.ano, mes: +mes, conta, valor: igual ? original[c] ?? 0 : grade[c] ?? 0 };
      });
      const contasMudadas = new Set(mudancas.map((c) => c.split("|")[0])).size;
      avisar("ok", (await api.gravarOrcamento(linhas, dados.assinatura, `${mudancas.length} meses alterados em ${contasMudadas} conta(s)`)).detalhe);
      await carregar();
    } catch (e) {
      avisar("erro", (e as Error).message);
    } finally {
      setOcupado("");
    }
  };

  const opcoesMes = MESES_NOMES.map((n, i) => <option key={n} value={i + 1}>{n}</option>);
  const [eConta, eMes] = editando ? [editando.split("|")[0], +editando.split("|")[1]] : ["", 0];
  const somaGrupo = (g: string, mes: number, f: (c: string, m: number) => number) =>
    visiveis.filter((c) => c.grupo === g).reduce((s, c) => s + f(c.nome, mes), 0);

  return (
    <section className="pagina">
      <header className="pagina-cab">
        <div className="pagina-titulo">
          <h1>Orçamento</h1>
          <p className="sub">Valores <strong>previstos</strong> por conta e mês (aba Orçamento, coluna PREV da DRE). Não mudam o realizado — para acertar o realizado use Ajustes DRE.</p>
        </div>
        <div className="acoes-cab">
          {mudancas.length > 0 && <button className="botao" onClick={() => setGrade(original)}><Undo2 size={15} /> Descartar</button>}
          <button className="botao primario" disabled={!mudancas.length || !!ocupado} onClick={() => { setConferido(false); setRevisando(true); }}>
            <Save size={16} /> Gravar orçamento{mudancas.length ? ` (${mudancas.length})` : ""}
          </button>
        </div>
      </header>
      {ocupado && <Carregando texto={ocupado} />}

      <div className="bloco">
        <div className="bloco-cab">Preencher vários meses<small>o resultado aparece na grade antes de gravar</small></div>
        <div className="form-projecao">
          <label>Ferramenta
            <div className="segmentos">
              <button className={ferr === "copiar" ? "ativo" : ""} onClick={() => setFerr("copiar")}>Copiar mês</button>
              <button className={ferr === "reajuste" ? "ativo" : ""} onClick={() => setFerr("reajuste")}>Reajuste %</button>
              <button className={ferr === "anual" ? "ativo" : ""} onClick={() => setFerr("anual")}>Distribuir valor</button>
            </div>
          </label>
          <label className="largo">Conta ou grupo
            <select className="campo" value={alvo} onChange={(e) => setAlvo(e.target.value)}>
              <option value="">Escolha…</option>
              {grupos.map(([g, n]) => (
                <optgroup key={g} label={n}>
                  <option value={`grupo:${g}`}>Todas as contas de {n}</option>
                  {contas.filter((c) => c.grupo === g).map((c) => <option key={c.nome} value={c.nome}>{c.nome} · {c.codigo}</option>)}
                </optgroup>
              ))}
            </select>
          </label>
          {ferr === "copiar" && <label>Copiar de<select className="campo" value={origem} onChange={(e) => setOrigem(+e.target.value)}>{opcoesMes}</select></label>}
          {ferr !== "copiar" && (
            <label>{ferr === "reajuste" ? "Reajuste (%)" : "Total do período (R$)"}
              <input className="campo campo-valor" value={numero} inputMode="decimal" placeholder={ferr === "reajuste" ? "5" : "84.000,00"}
                     onChange={(e) => setNumero(e.target.value)} onKeyDown={(e) => e.key === "Enter" && aplicarFerramenta()} />
            </label>
          )}
          <label>{ferr === "copiar" ? "Para" : "De"}<select className="campo" value={de} onChange={(e) => { const v = +e.target.value; setDe(v); if (v > ate) setAte(v); }}>{opcoesMes}</select></label>
          <label>até<select className="campo" value={ate} onChange={(e) => { const v = +e.target.value; setAte(v); if (v < de) setDe(v); }}>{opcoesMes}</select></label>
          <button className="botao primario" onClick={aplicarFerramenta}><Wand2 size={15} /> Aplicar</button>
        </div>
        <p className="nota form-nota">
          {ferr === "copiar" && "Repete o valor do mês escolhido nos meses do intervalo."}
          {ferr === "reajuste" && "Multiplica o valor de cada mês do intervalo (ex.: 5 = +5%, −3 = −3%)."}
          {ferr === "anual" && "Divide o total igualmente entre os meses do intervalo. O sinal segue a conta (despesa entra negativa)."}
          {" "}Para valores diferentes em cada mês, clique na célula da grade.
        </p>
      </div>

      <div className="bloco">
        <div className="bloco-cab">
          <div className="segmentos">
            <button className={visao === "previsto" ? "ativo" : ""} onClick={() => setVisao("previsto")}>Previsto</button>
            <button className={visao === "comparar" ? "ativo" : ""} onClick={() => setVisao("comparar")}>Previsto × realizado</button>
          </div>
          <span className="acoes-cab">
            <label className="nota"><input type="checkbox" checked={todas} onChange={(e) => setTodas(e.target.checked)} /> mostrar contas sem orçamento</label>
            <select className="campo filtro-grupo" value={filtro} onChange={(e) => setFiltro(e.target.value)}>
              <option value="">Todos os grupos</option>
              {grupos.map(([g, n]) => <option key={g} value={g}>{n}</option>)}
            </select>
          </span>
        </div>

        {visao === "previsto" ? (
          <div className="tabela-rolagem grade-ajustes">
            <table className="tabela">
              <thead><tr><th>Conta</th>{MESES_CURTOS.map((m) => <th key={m} className="num">{m}</th>)}<th className="num">Ano</th></tr></thead>
              <tbody>
                {grupos.filter(([g]) => visiveis.some((c) => c.grupo === g)).map(([g, nome]) => (
                  <GrupoLinhas key={g} nome={nome}
                               totais={MESES_CURTOS.map((_, i) => somaGrupo(g, i + 1, valor))}>
                    {visiveis.filter((c) => c.grupo === g).map((c) => (
                      <tr key={c.nome}>
                        <td className="conta-ajuste"><span>{c.nome}</span><small>{c.codigo}</small></td>
                        {MESES_CURTOS.map((_, i) => {
                          const chave = k(c.nome, i + 1);
                          const mudou = centavos(original[chave] ?? 0) !== centavos(grade[chave] ?? 0);
                          return (
                            <td key={i} className={`num celula-ajuste ${mudou ? "mudou" : ""}`} onClick={() => setEditando(chave)} title="clique para mudar">
                              {valor(c.nome, i + 1) ? sinalTexto(valor(c.nome, i + 1)) : <span className="mudo">·</span>}
                            </td>
                          );
                        })}
                        <td className="num">{sinalTexto(MESES_CURTOS.reduce((s, _, i) => s + valor(c.nome, i + 1), 0))}</td>
                      </tr>
                    ))}
                  </GrupoLinhas>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Comparacao contas={visiveis.map((c) => c.nome)} grupos={grupos} porGrupo={(nome) => porNome[nome]?.grupo}
                      fechados={fechados} previsto={valor} real={real} />
        )}
        {!visiveis.length && <p className="nota vazio">Nenhuma conta com orçamento{filtro ? " neste grupo" : ""}. Marque “mostrar contas sem orçamento” para preencher.</p>}
        <p className="nota form-nota">Despesas aparecem negativas, como na DRE. O ponto marca o que ainda não foi gravado.</p>
      </div>

      {editando && (
        <Modal titulo={`${eConta} · ${MESES_NOMES[eMes - 1]}`} aoFechar={() => setEditando(null)}
               acoes={<button className="botao primario" onClick={() => setEditando(null)}>Pronto</button>}>
          <label className="nota">Previsto (R$) — digite sem sinal; {porNome[eConta]?.saida ? "entra como despesa (−)" : "entra como receita (+)"}
            <input className="campo campo-valor" autoFocus defaultValue={valor(eConta, eMes) ? dinheiro(Math.abs(valor(eConta, eMes))) : ""}
                   onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
                   onBlur={(e) => { const v = valorBR(e.target.value || "0"); if (v !== null) definir(eConta, eMes, comSinal(eConta, v)); }} />
          </label>
          {eMes <= fechados && <p className="nota">Realizado no mês: R$ {sinalTexto(real(eConta, eMes))}</p>}
        </Modal>
      )}

      {revisando && (
        <Modal titulo="Gravar o orçamento" aoFechar={() => setRevisando(false)}
               acoes={<><button className="botao" onClick={() => setRevisando(false)}>Voltar</button>
                 <button className="botao primario" disabled={!conferido} onClick={gravar}>Confirmar e gravar</button></>}>
          <ul className="lista-mudancas">
            {mudancas.slice(0, 40).map((c) => {
              const [conta, mes] = c.split("|");
              return <li key={c}>{conta} · {MESES_NOMES[+mes - 1]}: {sinalTexto(original[c] ?? 0)} → {sinalTexto(grade[c] ?? 0)}</li>;
            })}
          </ul>
          {mudancas.length > 40 && <p className="nota">e mais {mudancas.length - 40}.</p>}
          <p className="nota">Antes de gravar é feito um backup; a alteração fica no histórico (Configurações → Histórico de alterações).</p>
          <label className="confirma-malote"><input type="checkbox" checked={conferido} onChange={(e) => setConferido(e.target.checked)} /> Conferi o orçamento</label>
        </Modal>
      )}
    </section>
  );
}

function GrupoLinhas({ nome, totais, children }: { nome: string; totais: number[]; children: React.ReactNode }) {
  return (
    <>
      <tr className="linha-grupo"><td><strong>{nome}</strong></td>
        {totais.map((t, i) => <td key={i} className="num"><strong>{t ? sinalTexto(t) : ""}</strong></td>)}
        <td className="num"><strong>{sinalTexto(totais.reduce((s, v) => s + v, 0))}</strong></td></tr>
      {children}
    </>
  );
}

/** Previsto × realizado nos meses fechados. Com o sinal da DRE, diferença negativa é sempre desfavorável:
 *  receita abaixo do previsto ou despesa acima do previsto. */
function Comparacao({ contas, grupos, porGrupo, fechados, previsto, real }: {
  contas: string[]; grupos: [string, string][]; porGrupo: (c: string) => string | undefined; fechados: number;
  previsto: (c: string, m: number) => number; real: (c: string, m: number) => number;
}) {
  const [mes, setMes] = useState(0); // 0 = acumulado dos meses fechados
  const meses = mes ? [mes] : Array.from({ length: fechados }, (_, i) => i + 1);
  const soma = (f: (c: string, m: number) => number, c: string) => meses.reduce((s, m) => s + f(c, m), 0);
  const linha = (nome: string, p: number, r: number, forte = false) => {
    const d = r - p;
    const status = !p && !r ? "" : Math.abs(d) < 0.005 ? "no previsto" : d > 0 ? "favorável" : "desfavorável";
    const Tag = forte ? "strong" : "span";
    return (
      <tr key={nome} className={forte ? "linha-grupo" : ""}>
        <td><Tag>{nome}</Tag></td>
        <td className="num"><Tag>{sinalTexto(p)}</Tag></td><td className="num"><Tag>{sinalTexto(r)}</Tag></td>
        <td className={`num ${d < -0.005 ? "erro" : d > 0.005 ? "ok" : ""}`}><Tag>{sinalTexto(d)}</Tag></td>
        <td className="num mudo">{p ? `${((d / Math.abs(p)) * 100).toFixed(1).replace(".", ",")}%` : "—"}</td>
        <td><span className={`ponto ${status === "desfavorável" ? "erro" : status === "favorável" ? "ok" : ""}`} />{status}</td>
      </tr>
    );
  };
  return (
    <>
      <div className="barra-caixa">
        <label className="nota">Mês <select className="campo" value={mes} onChange={(e) => setMes(+e.target.value)}>
          <option value={0}>Acumulado (meses fechados: {fechados})</option>
          {Array.from({ length: fechados }, (_, i) => <option key={i} value={i + 1}>{MESES_NOMES[i]}</option>)}
        </select></label>
      </div>
      <div className="tabela-rolagem">
        <table className="tabela">
          <thead><tr><th>Conta</th><th className="num">Previsto</th><th className="num">Realizado</th><th className="num">Diferença R$</th><th className="num">Diferença %</th><th>Status</th></tr></thead>
          <tbody>
            {grupos.filter(([g]) => contas.some((c) => porGrupo(c) === g)).map(([g, nome]) => {
              const doGrupo = contas.filter((c) => porGrupo(c) === g);
              return [
                linha(nome, doGrupo.reduce((s, c) => s + soma(previsto, c), 0), doGrupo.reduce((s, c) => s + soma(real, c), 0), true),
                ...doGrupo.map((c) => linha(c, soma(previsto, c), soma(real, c))),
              ];
            })}
          </tbody>
        </table>
      </div>
      <p className="nota form-nota">Realizado = DRE do app (lançamentos, DRE Manual e Ajustes DRE), só nos meses fechados. Diferença = realizado − previsto.
        Receita abaixo ou despesa acima do previsto aparece como desfavorável.</p>
    </>
  );
}
