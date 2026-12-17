/** Modo demonstração (só no build `vitrine`): o app real lê as respostas gravadas em `dados/` e nunca grava. */
import { pendentes, relogio, responder, type Manifesto, type Prefs } from "./regras";
import { montarVitrine } from "./Vitrine";

const CHAVE_PREFS = "hoth.vitrine.prefs";
let manifesto: Manifesto = { gerado_em: new Date().toISOString(), respostas: {} };
let carregou = false;
let prefs: Prefs = {};
const arquivos = new Map<string, Promise<string>>();
let faltando = new Set<string>();

/** Avisa o aviso fixo da demonstração quando passa a haver (ou deixa de haver) filtro sem gravação na tela. */
function marcarFaltando(novo: Set<string>) {
  const antes = faltando.size > 0;
  faltando = novo;
  if ((faltando.size > 0) !== antes) window.dispatchEvent(new CustomEvent("vitrine:nao-gravado", { detail: faltando.size > 0 }));
}
export const temFiltroNaoGravado = () => faltando.size > 0;

const lerPrefs = (): Prefs => { try { return JSON.parse(localStorage.getItem(CHAVE_PREFS) || "{}") as Prefs; } catch { return {}; } };
const guardarPrefs = () => { try { localStorage.setItem(CHAVE_PREFS, JSON.stringify(prefs)); } catch { /* sem armazenamento: vale nesta visita */ } };

const json = (status: number, corpo: unknown) =>
  new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } });

/** "Hoje" é o dia da gravação: anda só o tempo desde que a demonstração abriu. */
function pararRelogio(geradoEm: string) {
  const Real = Date;
  const abertoEm = Real.now();
  const agora = () => relogio(geradoEm, abertoEm, Real.now());
  class DataDaVitrine extends Real {
    constructor(...a: [] | [string | number | Date]) {
      if (a.length === 0) super(agora());
      else super(...(a as [string | number | Date]));
    }
    static now() { return agora(); }
  }
  globalThis.Date = DataDaVitrine as DateConstructor;
}

export function manifestoAtual(): { manifesto: Manifesto; carregou: boolean } {
  return { manifesto, carregou };
}

/** Antes do app: lê o manifesto, para o relógio, aplica o tema guardado e mostra a faixa e as sugestões. */
export async function ativar(): Promise<void> {
  prefs = lerPrefs();
  try {
    const r = await fetch("dados/manifesto.json", { cache: "no-store" });
    if (r.ok) { manifesto = (await r.json()) as Manifesto; carregou = true; }
  } catch { /* sem dados: cada tela mostra o aviso de erro dela */ }
  pararRelogio(manifesto.gerado_em);
  if (prefs.tema === "claro" || prefs.tema === "escuro") document.documentElement.dataset.tema = prefs.tema;
  window.addEventListener("hashchange", () => marcarFaltando(new Set()));   // outra tela: os pedidos dela decidem
  montarVitrine();
}

/** No lugar do fetch do app: mesma interface (devolve um Response). */
export async function pedir(caminho: string, opcoes: RequestInit): Promise<Response> {
  let corpo: unknown = null;
  if (typeof opcoes.body === "string") { try { corpo = JSON.parse(opcoes.body); } catch { /* corpo que não é JSON */ } }
  const r = responder(manifesto, opcoes.method ?? "GET", caminho, corpo, prefs);
  if ((opcoes.method ?? "GET").toUpperCase() === "GET" && r.tipo !== "local") marcarFaltando(pendentes(faltando, caminho, r.tipo === "arquivo"));
  if (r.tipo === "local") { guardarPrefs(); return json(r.status, r.corpo); }
  if (r.tipo === "erro") return json(r.status, { detail: r.mensagem });
  let texto = arquivos.get(r.arquivo);
  if (!texto) {
    texto = fetch(`dados/${r.arquivo}`).then((x) => { if (!x.ok) throw new Error(String(x.status)); return x.text(); });
    arquivos.set(r.arquivo, texto);
  }
  try {
    return new Response(await texto, { status: 200, headers: { "Content-Type": "application/json" } });
  } catch {
    arquivos.delete(r.arquivo);
    return json(503, { detail: "Não consegui carregar este dado da demonstração. Verifique a conexão e tente de novo." });
  }
}
