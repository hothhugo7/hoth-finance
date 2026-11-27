import { createContext, ReactNode, useCallback, useContext, useState } from "react";
import { Link2 } from "lucide-react";
import { MESES_NOMES } from "../api";

/** Período global (Etapa 1): um só De/até para as telas de análise (Dashboard, DRE Gerencial, Evolução, Contas e
 *  Despesas, Fluxo realizado, Orçado × realizado). Trocar numa tela vale para as outras e fica guardado neste PC.
 *  `null` = padrão: o ano até o último mês fechado. Meses de 1 a 12. */
type Valor = [number, number] | null;
const CHAVE = "hoth.periodo";
const Ctx = createContext<{ valor: Valor; definir: (v: Valor) => void }>({ valor: null, definir: () => {} });

function ler(): Valor {
  try {
    const v = JSON.parse(localStorage.getItem(CHAVE) || "null");
    return Array.isArray(v) && v.length === 2 && v.every((x) => Number.isInteger(x) && x >= 1 && x <= 12) && v[0] <= v[1] ? [v[0], v[1]] : null;
  } catch { return null; }
}

export function PeriodoProvider({ children }: { children: ReactNode }) {
  const [valor, setValor] = useState<Valor>(ler);
  const definir = useCallback((v: Valor) => {
    setValor(v);
    try { if (v) localStorage.setItem(CHAVE, JSON.stringify(v)); else localStorage.removeItem(CHAVE); } catch { /* sem armazenamento: vale só nesta sessão */ }
  }, []);
  return <Ctx.Provider value={{ valor, definir }}>{children}</Ctx.Provider>;
}

/** `padrao` = último mês do padrão (normalmente o último fechado); `limite` = último mês que a tela aceita. */
export function usePeriodo(padrao: number, limite = padrao) {
  const { valor, definir } = useContext(Ctx);
  const max = Math.max(1, Math.min(12, limite));
  let [de, ate] = valor ?? [1, Math.max(1, Math.min(padrao, max))];
  ate = Math.min(ate, max);
  de = Math.min(de, ate);
  const mudar = useCallback((a: number, b: number) => definir([Math.min(a, b), Math.max(a, b)]), [definir]);
  return { de, ate, mudar, padrao: valor === null, restaurar: () => definir(null) };
}

const ATALHOS: [string, number, number][] = [["1º tri", 1, 3], ["2º tri", 4, 6], ["3º tri", 7, 9], ["4º tri", 10, 12], ["1º sem", 1, 6], ["2º sem", 7, 12]];

/** Barra De/até + atalhos. `fechados` marca os meses seguintes como "(em aberto)"; atalhos além do limite somem. */
export function FiltroPeriodo({ padrao, limite = padrao, fechados = padrao, compacto }: { padrao: number; limite?: number; fechados?: number; compacto?: boolean }) {
  const { de, ate, mudar } = usePeriodo(padrao, limite);
  const max = Math.max(1, Math.min(12, limite));
  const opcoes = MESES_NOMES.slice(0, max).map((n, i) => <option key={n} value={i + 1}>{n}{i + 1 > fechados ? " (em aberto)" : ""}</option>);
  const atalhos: [string, number, number][] = [["Último mês", fechados, fechados], ...ATALHOS.filter(([, , f]) => f <= Math.min(max, fechados)), ["Ano", 1, Math.min(max, fechados)]];
  return (
    <div className={`filtro-global ${compacto ? "compacto" : ""}`}>
      <label className="nota">De <select className="campo" value={de} onChange={(e) => { const x = +e.target.value; mudar(x, Math.max(x, ate)); }}>{opcoes}</select></label>
      <label className="nota">até <select className="campo" value={ate} onChange={(e) => { const x = +e.target.value; mudar(Math.min(de, x), x); }}>{opcoes}</select></label>
      <div className="segmentos">
        {atalhos.map(([t, a, f]) => <button key={t} className={de === a && ate === f ? "ativo" : ""} onClick={() => mudar(a, f)}>{t}</button>)}
      </div>
      <span className="filtro-global-selo" title="O período vale para todas as telas de análise e fica guardado neste computador"><Link2 size={12} /> todas as telas</span>
    </div>
  );
}
