import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api, EstadoSessao } from "./api";
import { useAviso } from "./components/ui";
import { Entrada } from "./pages/Entrada";

/** Acesso ao app (só quando a fonte é o banco): sem sessão mostra a entrada; com o perfil Consulta, `podeGravar`
 *  fica falso e as telas escondem os botões de gravar (o servidor recusa de qualquer jeito). */
type Acesso = { ativo: boolean; usuario: { nome: string; perfil: string; foto: boolean } | null; podeGravar: boolean; admin: boolean; sair: () => void; recarregar: () => void; versaoFoto: number };
const Ctx = createContext<Acesso>({ ativo: false, usuario: null, podeGravar: true, admin: true, sair: () => {}, recarregar: () => {}, versaoFoto: 0 });
export const useAcesso = () => useContext(Ctx);

/** Some com a tela de abertura (index.html) esmaecendo; fica ~0,7 s desde que a janela abriu, para não piscar. */
export function fecharAbertura() {
  const el = document.getElementById("abertura");
  if (!el || el.classList.contains("saindo")) return;
  const espera = Math.max(0, 700 - performance.now());
  setTimeout(() => {
    el.classList.add("saindo");
    setTimeout(() => { el.remove(); clearInterval((window as unknown as { __abertura?: number }).__abertura); }, 400);
  }, espera);
}

export function Portao({ children }: { children: ReactNode }) {
  const [s, setS] = useState<EstadoSessao | null>(null);
  const [erro, setErro] = useState("");
  const [versaoFoto, setVersaoFoto] = useState(0);

  const ler = useCallback(() => {
    api.sessao().then((x) => { setS(x); setErro(""); }).catch((e) => setErro((e as Error).message));
  }, []);
  useEffect(() => { ler(); }, [ler]);
  // qualquer 401 de uma chamada (sessão vencida, usuário desativado) volta para a entrada
  useEffect(() => {
    const f = () => setS((x) => (x ? { ...x, usuario: null } : x));
    window.addEventListener("hoth:sem-sessao", f);
    return () => window.removeEventListener("hoth:sem-sessao", f);
  }, []);
  const avisar = useAviso();
  const sair = useCallback(() => {
    api.sair().then(() => setS((x) => (x ? { ...x, usuario: null } : x))).catch((e) => avisar("erro", (e as Error).message));
  }, [avisar]);

  if (erro) {
    fecharAbertura();
    return <div className="entrada"><div className="entrada-cartao"><p>Não foi possível abrir o app: {erro}</p>
      <button className="botao" onClick={ler}>Tentar de novo</button></div></div>;
  }
  if (!s) return null;   // a abertura continua na tela
  if (s.ativo && !s.usuario) {
    fecharAbertura();
    return <Entrada sessao={s} aoEntrar={ler} />;
  }
  const perfil = s.usuario?.perfil;
  const recarregar = () => { setVersaoFoto((v) => v + 1); ler(); };
  const valor: Acesso = { ativo: s.ativo, usuario: s.usuario, podeGravar: !s.ativo || perfil === "admin", admin: !s.ativo || perfil === "admin", sair, recarregar, versaoFoto };
  return <Ctx.Provider value={valor}>{children}</Ctx.Provider>;
}
