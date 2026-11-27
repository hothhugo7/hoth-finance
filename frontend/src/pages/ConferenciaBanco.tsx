import { useCallback, useEffect, useState } from "react";
import { CircleCheck, CircleX, Database, FileCheck2, FlaskConical, RefreshCw, ScanSearch } from "lucide-react";
import { ListaRelatorios, RelatorioAberto } from "./RelatorioValidacao";
import { TrocaBanco } from "./TrocaBanco";
import { api, CenariosBanco, ConferenciaBanco as Resultado, GeracaoBanco, RelatorioValidacao, ResumoRelatorio } from "../api";
import { Carregando, useAviso } from "../components/ui";

/** Validação da migração (Plano 1): gerar o banco a partir da planilha (só leitura) e conferir os dois — dados campo a
 *  campo, regras de classificação e indicadores mês a mês. A planilha continua oficial; o banco é só para validar. */
const GRUPOS: [string, string][] = [["dados", "Dados"], ["regras", "Regras"], ["indicadores", "Indicadores"]];
const NOMES: Record<string, string> = {
  empresa: "Capa", grupo: "Grupos", conta: "Plano de contas", banco: "Bancos", lancamento: "Lançamentos", saldo_informado: "Saldos informados",
  ajuste_dre: "Ajustes DRE", orcamento: "Orçamento", dre_manual: "DRE Manual", regra_fixa: "Regras fixas", auditoria_planilha: "Histórico da planilha",
};

export function ConferenciaBanco() {
  const avisar = useAviso();
  const [g, setG] = useState<GeracaoBanco | null>(null);
  const [r, setR] = useState<Resultado | null>(null);
  const [ocupado, setOcupado] = useState("");
  const [aberto, setAberto] = useState<string | null>(null);
  const [cen, setCen] = useState<CenariosBanco | null>(null);
  const [relatorios, setRelatorios] = useState<ResumoRelatorio[]>([]);
  const [rel, setRel] = useState<RelatorioValidacao | null>(null);
  const listar = useCallback(() => { api.bancoRelatorios().then(setRelatorios).catch(() => setRelatorios([])); }, []);
  useEffect(() => { listar(); }, [listar]);

  const rodar = async (texto: string, f: () => Promise<void>) => {
    setOcupado(texto);
    try { await f(); } catch (e) { avisar("erro", (e as Error).message); } finally { setOcupado(""); }
  };
  const gerar = () => rodar("Lendo a planilha e gerando o banco…", async () => { setR(null); setG(await api.bancoImportar()); });
  const cenarios = () => rodar("Rodando os cenários numa cópia da planilha e num banco gerado dela (alguns minutos — o Excel grava a cópia a cada cenário)…", async () => setCen(await api.bancoCenarios()));
  const relatorio = () => rodar("Gerando o relatório de validação: importação, conferência dos 12 meses e todos os cenários, só em cópias (alguns minutos)…",
    async () => { const r = await api.bancoRelatorio(); setRel(r); listar(); });
  const abrirRelatorio = (a: string) => { api.bancoRelatorioLer(a).then(setRel).catch((e) => avisar("erro", (e as Error).message)); };
  const conferir = () => rodar("Conferindo planilha × banco…", async () => setR(await api.bancoConferencia()));
  const falhas = r ? r.itens.filter((i) => !i.ok).length : 0;

  return (
    <section className="pagina validacao-pagina">
      <header className="pagina-cab">
        <div className="pagina-titulo"><h1>Banco de dados · validação</h1>
          <p className="sub">Gera o banco a partir da planilha (que só é lida) e confere os dois. A planilha continua oficial até a sua aprovação.</p></div>
        <div className="acoes-cab">
          <button className="botao" disabled={!!ocupado} onClick={gerar}><Database size={15} /> Gerar banco a partir da planilha</button>
          <button className="botao primario" disabled={!!ocupado} onClick={conferir}><ScanSearch size={15} /> Conferir</button>
          <button className="botao" disabled={!!ocupado} onClick={cenarios} title="Cada operação do app feita na planilha-cópia e no banco-cópia, e comparada"><FlaskConical size={15} /> Testar cenários</button>
        </div>
      </header>
      {ocupado && <Carregando texto={ocupado} />}

      <div className="bloco nao-imprimir">
        <div className="bloco-cab">Relatório de validação<small>o documento para aprovar a troca · fica arquivado</small></div>
        <div className="relatorio-acoes">
          <button className="botao primario" disabled={!!ocupado} onClick={relatorio}><FileCheck2 size={15} aria-hidden="true" /> Gerar relatório de validação</button>
          <span className="nota">Roda tudo em cópias; a planilha oficial só é lida.</span>
        </div>
        <ListaRelatorios lista={relatorios} aberto={rel?.arquivo ?? null} abrir={abrirRelatorio} />
      </div>
      {rel && <RelatorioAberto r={rel} />}
      <TrocaBanco atualizado={relatorios.length} />

      {g && (
        <div className="bloco"><div className="bloco-cab">Banco gerado<small>{g.importado_em?.replace("T", " ")} · leitura: planilha {g.segundos_leitura_planilha}s × banco {g.segundos_leitura_banco}s</small></div>
          <div className="banco-quantidades">
            {Object.entries(g.quantidades).map(([t, n]) => <div key={t}><span>{NOMES[t] ?? t}</span><strong>{n.toLocaleString("pt-BR")}</strong></div>)}
          </div>
          <p className="nota form-nota">Arquivo: <code>{g.caminho}</code> · impressão digital da planilha: <code>{g.hash_planilha.slice(0, 16)}…</code></p>
        </div>
      )}

      {r && (
        <div className="bloco">
          <div className={`banco-veredito ${r.ok ? "ok" : "falha"}`}>
            {r.ok ? <CircleCheck size={20} /> : <CircleX size={20} />}
            <div><strong>{r.aviso ? "Não conferido" : r.ok ? "Banco igual à planilha" : `${falhas} item(ns) com diferença`}</strong>
              <span>{r.aviso ?? `${r.itens.length} itens conferidos · dados campo a campo, regras e indicadores dos 12 meses`}</span></div>
            {r.aviso && <button className="botao pequeno" onClick={gerar}><RefreshCw size={13} /> Gerar de novo</button>}
          </div>
          {GRUPOS.map(([id, rotulo]) => {
            const itens = r.itens.filter((i) => i.grupo === id);
            if (!itens.length) return null;
            return (
              <div key={id} className="banco-grupo">
                <div className="banco-grupo-cab">{rotulo}<small>{itens.filter((i) => i.ok).length}/{itens.length} ✓</small></div>
                {itens.map((i) => (
                  <div key={i.nome} className={`banco-item ${i.ok ? "" : "falha"}`}>
                    <button className="banco-item-linha" disabled={i.ok} onClick={() => setAberto(aberto === i.nome ? null : i.nome)}>
                      {i.ok ? <CircleCheck size={14} className="pos" /> : <CircleX size={14} className="neg" />}
                      <span>{i.nome}</span><small className="mudo">{i.obtido}</small>
                    </button>
                    {!i.ok && aberto === i.nome && <ul className="banco-difs">{i.diferencas.map((d, n) => <li key={n}><code>{d}</code></li>)}</ul>}
                  </div>
                ))}
              </div>
            );
          })}
        </div>
      )}
      {cen && (
        <div className="bloco">
          <div className={`banco-veredito ${cen.ok ? "ok" : "falha"}`}>
            {cen.ok ? <CircleCheck size={20} /> : <CircleX size={20} />}
            <div><strong>{cen.ok ? "Todos os cenários iguais" : `${cen.cenarios.filter((c) => !c.ok).length} cenário(s) com diferença`}</strong>
              <span>{cen.cenarios.length} cenários · cada operação feita na planilha-cópia e no banco-cópia e comparada campo a campo · {cen.quando.replace("T", " ")}</span></div>
          </div>
          {cen.cenarios.map((c) => (
            <div key={c.nome} className={`banco-item ${c.ok ? "" : "falha"}`}>
              <button className="banco-item-linha" disabled={c.ok} onClick={() => setAberto(aberto === c.nome ? null : c.nome)}>
                {c.ok ? <CircleCheck size={14} className="pos" /> : <CircleX size={14} className="neg" />}<span>{c.nome}</span><small className="mudo">{c.ok ? "igual" : "diferente"}</small>
              </button>
              {!c.ok && aberto === c.nome && <ul className="banco-difs">{c.diferencas.map((d, n) => <li key={n}><code>{d}</code></li>)}</ul>}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
