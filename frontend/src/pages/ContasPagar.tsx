import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { CheckCircle2, ChevronDown, CircleAlert, FileUp, Printer, Save, Search } from "lucide-react";
import { api, CpDia, dataBR, dinheiro, PreviaRet, TituloDia } from "../api";
import { Carregando, Modal, useAviso } from "../components/ui";
import { FolhaImpressao } from "../components/FolhaImpressao";
import { MarcaImpressao } from "../components/MarcaImpressao";

/** Contas a pagar — assistente do dia, só com o RET. De manhã, importe o contas a pagar em aberto do RET: o que continua
 *  em aberto falta pagar; o que saiu do RET (baixado) foi pago. Sem conciliação, sem classificar nada. */
const nome = (f: string) => f.replace(/^\d{3,6} - /, "");
const periodo = (d: CpDia) => (d.de === d.ate ? dataBR(d.ate) : `${dataBR(d.de).slice(0, 5)} a ${dataBR(d.ate)}`);
const pagarPor = (b: string) => ({ SANTA: "Santander", CONTA: "Conta (boleto)", COFRE: "Cofre", CORA: "Cora" } as Record<string, string>)[b] ?? (b || "—");

export function ContasPagar() {
  const [d, setD] = useState<CpDia | null>(null);
  const [erro, setErro] = useState("");
  const [previa, setPrevia] = useState<PreviaRet | null>(null);
  const [ocupado, setOcupado] = useState("");
  const [busca, setBusca] = useState("");
  const [achados, setAchados] = useState<(TituloDia & { situacao: string })[] | null>(null);
  const [erroBusca, setErroBusca] = useState("");
  const entrada = useRef<HTMLInputElement>(null);
  const avisar = useAviso();

  const ler = useCallback(() => {
    api.cpDia().then((x) => { setD(x); setErro(""); }).catch((e) => setErro((e as Error).message));
  }, []);
  useEffect(() => { ler(); }, [ler]);
  useEffect(() => {
    if (!busca.trim()) { setAchados(null); setErroBusca(""); return; }
    const t = setTimeout(() => api.cpBuscar(busca)
      .then((r) => { setAchados(r.itens); setErroBusca(""); })
      .catch((e) => { setAchados(null); setErroBusca((e as Error).message); }), 250);
    return () => clearTimeout(t);
  }, [busca]);

  const enviar = async (arquivo: File) => {
    setOcupado("Lendo o relatório do RET…");
    try { setPrevia(await api.cpPrevia(arquivo)); }
    catch (e) { avisar("erro", (e as Error).message); }
    finally { setOcupado(""); }
  };
  const importar = async () => {
    if (!previa) return;
    const token = previa.token;
    setPrevia(null);
    setOcupado("Gravando…");
    try { avisar("ok", (await api.cpImportar(token)).detalhe); ler(); }
    catch (e) { avisar("erro", (e as Error).message); }
    finally { setOcupado(""); }
  };

  return (
    <section className="pagina cp-pagina">
      <header className="pagina-cab">
        <div>
          <h1>Contas a Pagar</h1>
          <p className="sub">Boletos do dia pelo RET: o que continua em aberto falta pagar; o que saiu do RET foi pago.
            {d?.ultima_importacao && <> Última importação: {dataBR(d.ultima_importacao)}.</>}</p>
        </div>
        <button className={`botao ${d && !d.importado_hoje ? "primario" : ""}`} disabled={!!ocupado} onClick={() => entrada.current?.click()}>
          <FileUp size={16} /> Importar RET em aberto
        </button>
        <input ref={entrada} type="file" accept=".xls" hidden
               onChange={(e) => { const f = e.target.files?.[0]; if (f) enviar(f); e.target.value = ""; }} />
      </header>

      {ocupado && <Carregando texto={ocupado} />}
      {erro && !d && <div className="cartao"><p>{erro}</p><p className="nota">No RET, exporte <strong>Contas a Pagar</strong> em aberto (.xls) e clique em <strong>Importar RET em aberto</strong>.</p></div>}
      {!d && !erro && !ocupado && <Carregando texto="Conferindo os boletos de hoje…" />}

      {d && (
        <div className="cp-hoje cp-simples">
          {!d.importado_hoje && (
            <p className="cp-linha-aviso cp-aviso-ret"><FileUp size={14} aria-hidden="true" />
              O RET ainda não foi importado hoje: a lista abaixo é a da última importação. Importe para ver o que já foi baixado.</p>
          )}

          <section className={`cp-resposta ${d.faltam.length ? "falta" : "ok"}`}>
            <div className="cp-resposta-texto">
              {d.faltam.length ? <CircleAlert size={28} aria-hidden="true" /> : <CheckCircle2 size={28} aria-hidden="true" />}
              <div>
                <h2>{d.quantidade === 0 ? "Nenhum boleto vence hoje."
                  : d.faltam.length === 0 ? "Tudo pago: nada em aberto hoje."
                  : `Falta${d.faltam.length > 1 ? "m" : ""} ${d.faltam.length} boleto${d.faltam.length > 1 ? "s" : ""} — R$ ${dinheiro(d.valor_faltam)}`}</h2>
                <p>{periodo(d)} · {d.quantidade} boleto(s) vencendo · R$ {dinheiro(d.total)} — <strong>{d.pagos.length} pago(s)</strong> · {d.faltam.length} em aberto</p>
              </div>
            </div>
            <button className="botao primario" onClick={() => window.print()}><Printer size={15} /> Imprimir / PDF</button>
          </section>

          <label className="campo-busca cp-busca"><Search size={15} />
            <input value={busca} placeholder="Procurar um boleto no RET: fornecedor, valor, documento, data…" onChange={(e) => setBusca(e.target.value)} />
          </label>
          {erroBusca && <div className="cartao"><p>{erroBusca}</p></div>}
          {achados && (
            <Grupo titulo={`Busca: ${achados.length} boleto(s)`} tom="meio" itens={achados} aberto vazio="Nenhum boleto encontrado."
                   detalhe={(t) => `venc. ${dataBR(t.vencimento)} · ${(t as { situacao?: string }).situacao ?? ""}`} />
          )}

          {!achados && !erroBusca && <>
            <Grupo titulo="Em aberto hoje — falta pagar" tom="falta" itens={d.faltam} valor={d.valor_faltam} aberto
                   vazio="Nada em aberto hoje." detalhe={(t) => `venc. ${dataBR(t.vencimento)} · pagar por: ${pagarPor(t.banco_ret)}`} />
            <Grupo titulo="Pagos hoje — saíram do RET" tom="ok" itens={d.pagos} valor={d.valor_pagos}
                   vazio="Nenhum boleto de hoje baixado no RET ainda." detalhe={(t) => `venc. ${dataBR(t.vencimento)}${t.baixa_ret ? ` · baixa ${dataBR(t.baixa_ret)}` : ""}`} />
            <Grupo titulo="Em atraso — venceram e continuam em aberto no RET" tom="meio" itens={d.atrasados} valor={d.valor_atrasados}
                   vazio="Nada em atraso." detalhe={(t) => `venceu em ${dataBR(t.vencimento)} · pagar por: ${pagarPor(t.banco_ret)}`} />
            <section className="bloco">
              <div className="bloco-cab"><span>Próximos dias</span><small>em aberto no RET</small></div>
              <ul className="cp-proximos">
                {d.proximos.map((p) => (
                  <li key={p.data}><span className="cp-dia">{p.dia} {dataBR(p.data).slice(0, 5)}</span>
                    <span className="cp-barra" aria-hidden="true"><i style={{ width: `${(p.valor / Math.max(1, ...d.proximos.map((x) => x.valor))) * 100}%` }} /></span>
                    <span className="num">{p.quantidade} · R$ {dinheiro(p.valor)}</span></li>
                ))}
              </ul>
            </section>
          </>}
          <Relatorio d={d} />
        </div>
      )}

      {previa && (
        <Modal titulo={previa.tipo === "pagas" ? "Importar contas pagas do RET" : "Importar contas em aberto do RET"} aoFechar={() => setPrevia(null)}
               acoes={<><button className="botao" onClick={() => setPrevia(null)}>Voltar</button>
                 <button className="botao primario" onClick={importar}><Save size={16} /> Gravar</button></>}>
          {previa.tipo === "pagas"
            ? <p><strong>{previa.lidos}</strong> contas pagas, R$ {dinheiro(previa.total)}, baixas de {dataBR(previa.de)} a {dataBR(previa.ate)}.</p>
            : <>
                <p><strong>{previa.lidos}</strong> boletos em aberto, R$ {dinheiro(previa.total)}, vencimentos de {dataBR(previa.de)} a {dataBR(previa.ate)}.</p>
                <ul className="lista-previa">
                  <li><strong>{previa.novos}</strong> novos</li>
                  <li><strong>{previa.mudaram.length}</strong> com valor ou vencimento alterado</li>
                  <li><strong>{previa.sairam.length}</strong> saíram do RET (baixados = pagos)</li>
                </ul>
              </>}
          <p className="nota">Antes de gravar é feito um backup. Nenhum título é apagado.</p>
        </Modal>
      )}
    </section>
  );
}

function Grupo({ titulo, tom, itens, valor, vazio, detalhe, aberto = false }: {
  titulo: string; tom: "falta" | "meio" | "ok"; itens: TituloDia[]; valor?: number; vazio: string;
  detalhe: (t: TituloDia) => string; aberto?: boolean;
}) {
  return (
    <details className={`bloco cp-grupo ${tom}`} open={aberto}>
      <summary className="bloco-cab">
        <span>{titulo} <small>({itens.length})</small></span>
        <span className="cp-cab-acoes">{valor !== undefined && <strong>R$ {dinheiro(valor)}</strong>}<ChevronDown size={15} className="cp-seta" aria-hidden="true" /></span>
      </summary>
      {itens.length === 0 ? <div className="bloco-corpo"><p className="nota">{vazio}</p></div> : (
        <ul className="cp-lista">
          {itens.map((t) => (
            <li key={t.id}>
              <div><strong>{nome(t.fornecedor)}</strong><small>{detalhe(t)}{t.documento ? ` · doc. ${t.documento}` : ""}</small></div>
              <span className="num">R$ {dinheiro(t.valor)}</span>
            </li>
          ))}
        </ul>
      )}
    </details>
  );
}

/** Folha impressa (ou "Salvar como PDF"): o que está em aberto hoje e o que está em atraso. */
function Relatorio({ d }: { d: CpDia }) {
  const secoes: [string, TituloDia[], number][] = [["Em aberto hoje — falta pagar", d.faltam, d.valor_faltam],
                                                   ["Em atraso (venceram e continuam em aberto no RET)", d.atrasados, d.valor_atrasados]];
  return (
    <div className="relatorio-impressao rel-cp-dia"><FolhaImpressao>
      <header className="ri-cab">
        <MarcaImpressao />
        <div className="ri-titulo">
          <h1>Contas a pagar — boletos do dia</h1>
          <p>{periodo(d)} · {d.quantidade} vencendo · {d.pagos.length} pago(s) · {d.faltam.length} em aberto · pelo RET importado em {dataBR(d.ultima_importacao)}</p>
        </div>
        <div className="ri-emissao">
          <span>Emitido em {new Date().toLocaleDateString("pt-BR")} {new Date().toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}</span>
          <span>Em aberto hoje: R$ {dinheiro(d.valor_faltam)}</span>
        </div>
      </header>
      <table className="ri-tabela">
        <thead><tr><th>FORNECEDOR</th><th>DOCUMENTO</th><th>VENCIMENTO</th><th>PAGAR POR</th><th>VALOR</th><th>OK</th></tr></thead>
        <tbody>
          {secoes.map(([titulo, itens, total]) => (
            <Fragment key={titulo}>
              <tr className="ri-grupo"><td colSpan={4}>{titulo} ({itens.length})</td><td>{dinheiro(total)}</td><td /></tr>
              {itens.length === 0 && <tr className="ri-conta"><td colSpan={6}>Nada.</td></tr>}
              {itens.map((t) => (
                <tr key={t.id} className="ri-conta">
                  <td>{t.fornecedor}</td><td>{t.documento}</td><td>{dataBR(t.vencimento)}</td><td>{pagarPor(t.banco_ret)}</td>
                  <td>{dinheiro(t.valor)}</td><td className="rel-check">☐</td>
                </tr>
              ))}
            </Fragment>
          ))}
        </tbody>
      </table>
      <footer className="ri-rodape"><span>Hoth Finance · Hoth Solutions</span><span>Conferido por: ____________________</span></footer>
    </FolhaImpressao></div>
  );
}
