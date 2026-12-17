import { StrictMode, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { ArrowLeft, X } from "lucide-react";
import { manifestoAtual } from "./index";
import "./vitrine.css";

const CHAVE_SUGESTOES = "hoth.vitrine.sugestoes";

const SUGESTOES = [
  { href: "#/dre", titulo: "Abra a DRE", texto: "Clique numa conta e veja de que lançamentos vem o valor." },
  { href: "#/pagar", titulo: "Contas a Pagar do dia", texto: "Os títulos de hoje, já conferidos com o extrato." },
  { href: "#/kpis/orcado", titulo: "Orçado × Realizado", texto: "Quanto do orçamento cada conta já usou no ano." },
];

function dataCurta(iso: string) {
  const [a, m, d] = iso.slice(0, 10).split("-");
  return `${d}/${m}/${a}`;
}

export function FaixaVitrine() {
  const { manifesto, carregou } = manifestoAtual();
  return (
    <div className="vitrine-faixa" role="note">
      <span className="vitrine-faixa-texto">
        <strong>Demonstração</strong>
        <span className="vitrine-faixa-detalhe">
          {carregou ? ` · dados fictícios de ${dataCurta(manifesto.gerado_em)}` : " · dados fictícios"}
        </span>
        {" · somente leitura"}
      </span>
      <a className="vitrine-voltar" href="../"><ArrowLeft size={14} aria-hidden="true" /> voltar ao site</a>
    </div>
  );
}

export function SugestoesVitrine() {
  const [aberto, setAberto] = useState(() => { try { return localStorage.getItem(CHAVE_SUGESTOES) !== "fechado"; } catch { return true; } });
  const fechar = useRef<HTMLButtonElement>(null);
  const sair = () => {
    setAberto(false);
    try { localStorage.setItem(CHAVE_SUGESTOES, "fechado"); } catch { /* vale nesta visita */ }
  };
  useEffect(() => {
    if (!aberto) return;
    const tecla = (e: KeyboardEvent) => { if (e.key === "Escape" && document.querySelector(".vitrine-sugestoes:focus-within")) sair(); };
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, [aberto]);
  if (!aberto) return null;
  return (
    <aside className="vitrine-sugestoes" aria-labelledby="vitrine-sugestoes-titulo">
      <div className="vitrine-sugestoes-topo">
        <h2 id="vitrine-sugestoes-titulo">Experimente</h2>
        <button ref={fechar} type="button" className="vitrine-fechar" onClick={sair} aria-label="Fechar sugestões"><X size={16} /></button>
      </div>
      <ol>
        {SUGESTOES.map((s) => (
          <li key={s.href}><a href={s.href}><strong>{s.titulo}</strong><span>{s.texto}</span></a></li>
        ))}
      </ol>
    </aside>
  );
}

/** A faixa e as sugestões ficam numa raiz própria, antes do app: nada do app muda de lugar. */
export function montarVitrine() {
  document.body.classList.add("vitrine");
  const lugar = document.createElement("div");
  lugar.id = "vitrine";
  document.body.insertBefore(lugar, document.getElementById("root"));
  createRoot(lugar).render(<StrictMode><FaixaVitrine /><SugestoesVitrine /></StrictMode>);
}
