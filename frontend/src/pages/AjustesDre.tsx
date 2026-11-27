import { useCallback, useEffect, useMemo, useState } from "react";
import { Plus, Save, Trash2, Undo2 } from "lucide-react";
import { AjusteDre, api, dinheiro, MESES_CURTOS, MESES_NOMES, PainelAjustes, valorBR } from "../api";
import { Carregando, Modal, useAviso } from "../components/ui";

type Tipo = "SOMA" | "SUBSTITUI";
const chaveAjuste = (a: { mes: number; conta: string; tipo: string }) => `${a.conta}|${a.mes}|${a.tipo}`;
const comSinal = (v: number) => `${v < 0 ? "−" : v > 0 ? "+" : ""}${dinheiro(Math.abs(v))}`;
/** Na grade: sem centavos quando o valor é redondo, para caber o ano inteiro. */
const curto = (v: number) => `${v < 0 ? "−" : v > 0 ? "+" : ""}${Math.abs(v) % 1 ? dinheiro(Math.abs(v)) : Math.abs(v).toLocaleString("pt-BR")}`;

export function AjustesDre() {
  const avisar = useAviso();
  const [dados, setDados] = useState<PainelAjustes | null>(null);
  const [lista, setLista] = useState<AjusteDre[]>([]);
  const [ocupado, setOcupado] = useState("");
  const [grupo, setGrupo] = useState("");
  const [conta, setConta] = useState("");
  const [tipo, setTipo] = useState<Tipo>("SOMA");
  const [valor, setValor] = useState("");
  const [estorno, setEstorno] = useState(false);
  const [de, setDe] = useState(1);
  const [ate, setAte] = useState(12);
  const [motivo, setMotivo] = useState("");
  const [filtro, setFiltro] = useState("");
  const [editando, setEditando] = useState<{ conta: string; mes: number } | null>(null);
  const [revisando, setRevisando] = useState(false);
  const [conferido, setConferido] = useState(false);

  const carregar = useCallback(async () => {
    try {
      const d = await api.ajustes();
      setDados(d);
      setLista(d.ajustes);
    } catch (e) {
      avisar("erro", (e as Error).message);
    }
  }, [avisar]);
  useEffect(() => { carregar(); }, [carregar]);

  const contas = dados?.contas ?? [];
  const porNome = useMemo(() => Object.fromEntries(contas.map((c) => [c.nome, c])), [contas]);
  const grupos = useMemo(() => [...new Map(contas.map((c) => [c.grupo, c.grupo_nome])).entries()]
    .sort((a, b) => a[1].localeCompare(b[1], "pt-BR")), [contas]);
  const contasOrdem = useMemo(() => [...contas].sort((a, b) => a.nome.localeCompare(b.nome, "pt-BR")), [contas]);

  // o que mudou em relação à planilha
  const mudancas = useMemo(() => {
    if (!dados) return { novos: 0, alterados: 0, removidos: 0, linhas: [] as string[] };
    const antes = new Map(dados.ajustes.map((a) => [chaveAjuste(a), a]));
    const agora = new Map(lista.map((a) => [chaveAjuste(a), a]));
    const linhas: string[] = [];
    let novos = 0, alterados = 0, removidos = 0;
    for (const [k, a] of agora) {
      const b = antes.get(k);
      if (!b) { novos++; linhas.push(`Entra: ${a.conta} · ${MESES_NOMES[a.mes - 1]} · ${a.tipo === "SOMA" ? "soma" : "substitui"} ${comSinal(a.valor)}`); }
      else if (b.valor !== a.valor || (b.motivo || "") !== (a.motivo || "")) {
        alterados++; linhas.push(`Muda: ${a.conta} · ${MESES_NOMES[a.mes - 1]} · ${comSinal(b.valor)} → ${comSinal(a.valor)}`);
      }
    }
    for (const [k, b] of antes) if (!agora.has(k)) { removidos++; linhas.push(`Sai: ${b.conta} · ${MESES_NOMES[b.mes - 1]} · ${comSinal(b.valor)}`); }
    return { novos, alterados, removidos, linhas };
  }, [dados, lista]);
  const pendentes = mudancas.novos + mudancas.alterados + mudancas.removidos;
  const mudou = (a: AjusteDre) => {
    const b = dados?.ajustes.find((x) => chaveAjuste(x) === chaveAjuste(a));
    return !b || b.valor !== a.valor || (b.motivo || "") !== (a.motivo || "");
  };

  if (!dados) return <section className="pagina"><Carregando texto="Carregando os ajustes…" /></section>;

  const contaSel = porNome[conta];
  const sinal = (nome: string, v: number) => ((porNome[nome]?.saida ?? true) ? -1 : 1) * (estorno ? -1 : 1) * Math.abs(v);
  const adicionar = () => {
    const v = valorBR(valor);
    if (!contaSel) { avisar("erro", "Escolha a conta."); return; }
    if (v === null || v === 0) { avisar("erro", "Digite o valor."); return; }
    const novos: AjusteDre[] = [];
    for (let m = de; m <= ate; m++) novos.push({ ano: dados.ano, mes: m, conta, tipo, valor: Math.round(sinal(conta, v) * 100) / 100, motivo });
    const chaves = new Set(novos.map(chaveAjuste));
    const trocados = lista.filter((a) => chaves.has(chaveAjuste(a))).length;
    setLista((l) => [...l.filter((a) => !chaves.has(chaveAjuste(a))), ...novos]);
    avisar("ok", `${novos.length} ${novos.length > 1 ? "meses" : "mês"} em ${conta}${trocados ? ` (${trocados} substituído${trocados > 1 ? "s" : ""})` : ""}. Grave para valer.`);
    setValor("");
  };

  const linhasGrade = [...new Set(lista.map((a) => a.conta))]
    .filter((c) => !filtro || porNome[c]?.grupo === filtro)
    .sort((a, b) => a.localeCompare(b, "pt-BR"));
  const celula = (c: string, m: number) => lista.filter((a) => a.conta === c && a.mes === m);
  const efeito = (c: string, m: number, l = lista) => {
    const base = dados.bases[c]?.[m - 1] ?? 0;
    const doMes = l.filter((a) => a.conta === c && a.mes === m);
    const subs = doMes.filter((a) => a.tipo === "SUBSTITUI");
    return (subs.length ? subs.reduce((s, a) => s + a.valor, 0) : base) + doMes.filter((a) => a.tipo === "SOMA").reduce((s, a) => s + a.valor, 0);
  };

  const gravar = async () => {
    setRevisando(false);
    setOcupado("Gravando os ajustes…");
    try {
      const resumo = [mudancas.novos && `${mudancas.novos} novos`, mudancas.alterados && `${mudancas.alterados} alterados`,
        mudancas.removidos && `${mudancas.removidos} removidos`].filter(Boolean).join(", ");
      avisar("ok", (await api.gravarAjustes(lista, dados.assinatura, resumo)).detalhe);
      await carregar();
    } catch (e) {
      avisar("erro", (e as Error).message);
    } finally {
      setOcupado("");
    }
  };

  const edit = editando ? celula(editando.conta, editando.mes) : [];
  const trocar = (a: AjusteDre, campo: Partial<AjusteDre>) =>
    setLista((l) => l.map((x) => (chaveAjuste(x) === chaveAjuste(a) ? { ...x, ...campo } : x)));
  const opcoesMes = MESES_NOMES.map((n, i) => <option key={n} value={i + 1}>{n}</option>);

  return (
    <section className="pagina">
      <header className="pagina-cab">
        <div className="pagina-titulo">
          <h1>Ajustes DRE</h1>
          <p className="sub">Acertos no <strong>realizado</strong> da DRE (competência), conta por conta e mês a mês: mudam o EBITDA e o lucro. Ficam na aba Ajustes DRE. Para valores previstos, use Orçamento.</p>
        </div>
        <div className="acoes-cab">
          {pendentes > 0 && <button className="botao" onClick={() => setLista(dados.ajustes)}><Undo2 size={15} /> Descartar</button>}
          <button className="botao primario" disabled={!pendentes || !!ocupado} onClick={() => { setConferido(false); setRevisando(true); }}>
            <Save size={16} /> Gravar ajustes{pendentes ? ` (${pendentes})` : ""}
          </button>
        </div>
      </header>
      {ocupado && <Carregando texto={ocupado} />}

      <div className="bloco">
        <div className="bloco-cab">Novo lançamento<small>ex.: aluguel de R$ 7.000 de janeiro a dezembro</small></div>
        <div className="form-projecao">
          <label>Grupo
            <select className="campo" value={grupo} onChange={(e) => { setGrupo(e.target.value); setConta(""); }}>
              <option value="">Todos</option>
              {grupos.map(([g, n]) => <option key={g} value={g}>{n}</option>)}
            </select>
          </label>
          <label className="largo">Conta
            <select className="campo" value={conta} onChange={(e) => setConta(e.target.value)}>
              <option value="">Escolha a conta…</option>
              {contasOrdem.filter((c) => !grupo || c.grupo === grupo).map((c) => <option key={c.nome} value={c.nome}>{c.nome} · {c.codigo}</option>)}
            </select>
          </label>
          <label>Como entra
            <div className="segmentos">
              <button className={tipo === "SOMA" ? "ativo" : ""} onClick={() => setTipo("SOMA")}>Somar ao mês</button>
              <button className={tipo === "SUBSTITUI" ? "ativo" : ""} onClick={() => setTipo("SUBSTITUI")}>Substituir o mês</button>
            </div>
          </label>
          <label>Valor (R$)
            <input className="campo campo-valor" value={valor} placeholder="7.000,00" inputMode="decimal"
                   onChange={(e) => setValor(e.target.value)} onKeyDown={(e) => e.key === "Enter" && adicionar()} />
          </label>
          <label>De<select className="campo" value={de} onChange={(e) => { const v = +e.target.value; setDe(v); if (v > ate) setAte(v); }}>{opcoesMes}</select></label>
          <label>até<select className="campo" value={ate} onChange={(e) => { const v = +e.target.value; setAte(v); if (v < de) setDe(v); }}>{opcoesMes}</select></label>
          <label className="largo">Motivo
            <input className="campo" value={motivo} placeholder="Ex.: aluguel do mês (competência)" onChange={(e) => setMotivo(e.target.value)} />
          </label>
          <button className="botao primario" onClick={adicionar}><Plus size={15} /> Adicionar</button>
        </div>
        <p className="nota form-nota">
          {contaSel ? <>Entra como <strong>{(contaSel.saida ? !estorno : estorno) ? "despesa (−)" : "receita (+)"}</strong> na DRE. </> : null}
          <button className="link" onClick={() => setEstorno(!estorno)}>{estorno ? "usar o sinal normal da conta" : "inverter o sinal (estorno)"}</button>
          {" · "}“Somar” acrescenta ao que já está no mês; “Substituir” ignora os lançamentos da conta naquele mês.
        </p>
      </div>

      <div className="bloco">
        <div className="bloco-cab">Ajustes por conta e mês
          <select className="campo filtro-grupo" value={filtro} onChange={(e) => setFiltro(e.target.value)}>
            <option value="">Todos os grupos</option>
            {grupos.map(([g, n]) => <option key={g} value={g}>{n}</option>)}
          </select>
        </div>
        {linhasGrade.length === 0 ? <p className="nota vazio">Nenhum ajuste{filtro ? " neste grupo" : ""}. Use o formulário acima.</p> : (
          <div className="tabela-rolagem grade-ajustes">
            <table className="tabela">
              <thead><tr><th>Conta</th>{MESES_CURTOS.map((m) => <th key={m} className="num">{m}</th>)}<th className="num">Total</th></tr></thead>
              <tbody>
                {linhasGrade.map((c) => (
                  <tr key={c}>
                    <td className="conta-ajuste"><span>{c}</span><small>{porNome[c]?.grupo_nome}</small></td>
                    {MESES_CURTOS.map((_, i) => {
                      const itens = celula(c, i + 1);
                      return (
                        <td key={i} className={`num celula-ajuste ${itens.some(mudou) ? "mudou" : ""}`} onClick={() => setEditando({ conta: c, mes: i + 1 })}
                            title={itens.map((a) => `${a.tipo === "SOMA" ? "soma" : "substitui"} ${comSinal(a.valor)}${a.motivo ? ` · ${a.motivo}` : ""}`).join("\n") || "clique para lançar"}>
                          {itens.map((a) => <div key={a.tipo}>{a.tipo === "SUBSTITUI" ? "= " : ""}{curto(a.valor)}</div>)}
                        </td>
                      );
                    })}
                    <td className="num">{curto(lista.filter((a) => a.conta === c && a.tipo === "SOMA").reduce((s, a) => s + a.valor, 0))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="nota form-nota">Clique num mês para mudar o valor ou tirar o ajuste. “=” indica que o ajuste substitui o mês. O ponto mostra o que ainda não foi gravado.</p>
      </div>

      {editando && (
        <Modal titulo={`${editando.conta} · ${MESES_NOMES[editando.mes - 1]}`} aoFechar={() => setEditando(null)}
               acoes={<button className="botao primario" onClick={() => setEditando(null)}>Pronto</button>}>
          <p className="nota">Na DRE de {MESES_NOMES[editando.mes - 1].toLowerCase()}: sem ajustes R$ {comSinal(dados.bases[editando.conta]?.[editando.mes - 1] ?? 0)} →
            com ajustes <strong>R$ {comSinal(efeito(editando.conta, editando.mes))}</strong></p>
          {edit.length === 0 && <p>Nenhum ajuste neste mês. Use o formulário “Novo lançamento”.</p>}
          {edit.map((a) => (
            <div key={a.tipo} className="edicao-ajuste">
              <strong>{a.tipo === "SOMA" ? "Soma ao mês" : "Substitui o mês"}</strong>
              <input className="campo campo-valor" defaultValue={dinheiro(a.valor)}
                     onBlur={(e) => { const v = valorBR(e.target.value); if (v !== null) trocar(a, { valor: Math.round(v * 100) / 100 }); }} />
              <input className="campo" defaultValue={a.motivo} placeholder="Motivo" onBlur={(e) => trocar(a, { motivo: e.target.value })} />
              <button className="icone" aria-label="Tirar ajuste" title="Tirar ajuste"
                      onClick={() => setLista((l) => l.filter((x) => chaveAjuste(x) !== chaveAjuste(a)))}><Trash2 size={15} /></button>
            </div>
          ))}
        </Modal>
      )}

      {revisando && (
        <Modal titulo="Gravar os ajustes" aoFechar={() => setRevisando(false)}
               acoes={<><button className="botao" onClick={() => setRevisando(false)}>Voltar</button>
                 <button className="botao primario" disabled={!conferido} onClick={gravar}>Confirmar e gravar</button></>}>
          <ul className="lista-mudancas">{mudancas.linhas.slice(0, 40).map((t, i) => <li key={i}>{t}</li>)}</ul>
          {mudancas.linhas.length > 40 && <p className="nota">e mais {mudancas.linhas.length - 40}.</p>}
          <p className="nota">Antes de gravar é feito um backup; a alteração fica no histórico (Configurações → Histórico de alterações).</p>
          <label className="confirma-malote"><input type="checkbox" checked={conferido} onChange={(e) => setConferido(e.target.checked)} /> Conferi os ajustes</label>
        </Modal>
      )}
    </section>
  );
}
