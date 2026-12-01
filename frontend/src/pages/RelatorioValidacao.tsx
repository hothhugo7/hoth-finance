import { FolhaImpressao } from "../components/FolhaImpressao";
import { CircleCheck, CircleX, FileCheck2, Printer } from "lucide-react";
import { RelatorioValidacao as Relatorio, ResumoRelatorio } from "../api";
import { MarcaImpressao } from "../components/MarcaImpressao";

/** Relatório de validação da migração: tela (lista dos arquivados + o aberto) e folha para imprimir/PDF. */
const quando = (q: string) => `${q.slice(8, 10)}/${q.slice(5, 7)}/${q.slice(0, 4)} ${q.slice(11, 16)}`;
const GRUPOS: [string, string][] = [["dados", "Importação fiel (dados campo a campo)"], ["regras", "Mesmas regras de classificação"],
  ["indicadores", "Mesmos indicadores (DRE, DFC, saldos, resultados — 12 meses)"]];

function secoes(r: Relatorio) {
  const s = GRUPOS.map(([g, titulo]) => ({ titulo, itens: r.conferencia.itens.filter((i) => i.grupo === g).map((i) => ({ nome: i.nome, ok: i.ok, detalhe: i.obtido, difs: i.diferencas })) }));
  s.push({ titulo: "Cenários (cada operação na planilha-cópia e no banco-cópia, comparadas)", itens: r.cenarios.map((c) => ({ nome: c.nome, ok: c.ok, detalhe: c.ok ? "igual" : "diferente", difs: c.diferencas })) });
  s.push({ titulo: "Planilha oficial intocada", itens: [{ nome: "Impressão digital igual antes e depois", ok: r.hash_igual_depois, detalhe: r.hash_planilha.slice(0, 16) + "…", difs: [] }] });
  return s.filter((x) => x.itens.length);
}

export function ListaRelatorios({ lista, aberto, abrir }: { lista: ResumoRelatorio[]; aberto: string | null; abrir: (a: string) => void }) {
  if (!lista.length) return <p className="nota">Nenhum relatório gerado ainda.</p>;
  return (
    <div className="relatorios-lista" role="list">
      {lista.map((r) => (
        <button key={r.arquivo} role="listitem" className={`relatorio-linha ${aberto === r.arquivo ? "ativo" : ""}`} onClick={() => abrir(r.arquivo)}>
          {r.ok ? <CircleCheck size={15} className="pos" aria-hidden="true" /> : <CircleX size={15} className="neg" aria-hidden="true" />}
          <span>{quando(r.quando)}</span>
          <small className="mudo">conferência {r.conferencia} · cenários {r.cenarios}</small>
          <small className={r.ok ? "pos" : "neg"}>{r.ok ? "aprovável" : "com diferença"}</small>
        </button>
      ))}
    </div>
  );
}

export function RelatorioAberto({ r }: { r: Relatorio }) {
  const s = secoes(r);
  const total = s.reduce((n, x) => n + x.itens.length, 0), certos = s.reduce((n, x) => n + x.itens.filter((i) => i.ok).length, 0);
  return (
    <>
      <div className="bloco nao-imprimir">
        <div className={`banco-veredito ${r.ok ? "ok" : "falha"}`}>
          {r.ok ? <FileCheck2 size={20} aria-hidden="true" /> : <CircleX size={20} aria-hidden="true" />}
          <div><strong>{r.ok ? "Planilha e banco iguais em tudo" : "Há diferenças — não troque ainda"}</strong>
            <span>{certos}/{total} itens ✓ · {quando(r.quando)} · {r.planilha.split(/[\\/]/).pop()}</span></div>
          <button className="botao pequeno" onClick={() => setTimeout(() => window.print(), 50)}><Printer size={13} aria-hidden="true" /> Imprimir / PDF</button>
        </div>
        {s.map((x) => (
          <div key={x.titulo} className="banco-grupo">
            <div className="banco-grupo-cab">{x.titulo}<small>{x.itens.filter((i) => i.ok).length}/{x.itens.length} ✓</small></div>
            {x.itens.map((i) => (
              <div key={i.nome} className={`banco-item ${i.ok ? "" : "falha"}`}>
                <div className="banco-item-linha">{i.ok ? <CircleCheck size={14} className="pos" aria-hidden="true" /> : <CircleX size={14} className="neg" aria-hidden="true" />}
                  <span>{i.nome}</span><small className="mudo">{i.detalhe}</small></div>
                {!i.ok && <ul className="banco-difs">{i.difs.slice(0, 8).map((d, n) => <li key={n}><code>{d}</code></li>)}</ul>}
              </div>
            ))}
          </div>
        ))}
      </div>

      <div className="relatorio-impressao rv"><FolhaImpressao>
        <header className="ri-cab">
          <MarcaImpressao />
          <div className="ri-titulo"><h1>Relatório de validação da migração para o banco de dados</h1>
            <p>Planilha <strong>{r.planilha.split(/[\\/]/).pop()}</strong> × banco gerado dela · executado em {quando(r.quando)}</p></div>
          <div className="ri-emissao"><span>Emitido em {new Date().toLocaleDateString("pt-BR")}</span><span>Impressão digital: {r.hash_planilha.slice(0, 16)}…</span></div>
        </header>
        <p className="rv-veredito"><strong>{r.ok ? "RESULTADO: APROVÁVEL" : "RESULTADO: COM DIFERENÇAS"}</strong> — {certos} de {total} itens conferidos sem diferença.</p>
        {s.map((x) => (
          <table key={x.titulo} className="ri-tabela rv-tabela">
            <thead><tr><th>{x.titulo}</th><th>Resultado</th><th>Situação</th></tr></thead>
            <tbody>
              {x.itens.map((i) => (
                <tr key={i.nome}><td>{i.nome}{!i.ok && i.difs.length > 0 && <div className="rv-difs">{i.difs.slice(0, 3).join(" · ")}</div>}</td>
                  <td>{i.detalhe}</td><td><strong>{i.ok ? "✓" : "✗"}</strong></td></tr>
              ))}
            </tbody>
          </table>
        ))}
        <p className="rv-assinatura">Conferido e aprovado por: ______________________________ &nbsp; Data: ____/____/______</p>
      </FolhaImpressao></div>
    </>
  );
}
