/** Regras da demonstração (build `vitrine`): o app real responde com o que foi gravado do servidor, nunca grava.
 *  Sem import nenhum: roda no Node (teste) e no Vite. A chave segue a mesma regra de `scripts/gravar_demo_app.py`
 *  (exemplos em `chaves.exemplo.json`, conferidos dos dois lados). */

export const MSG_SO_LEITURA = "Demonstração: somente leitura — no app instalado esta ação grava no banco.";
export const MSG_NAO_GRAVADO = "Na demonstração este filtro não foi gravado. No app instalado ele consulta o banco.";

/** gerado_em: data e hora da gravação (ISO); respostas: chave → arquivo em `dados/`. */
export type Manifesto = { gerado_em: string; respostas: Record<string, string> };

export type Resposta =
  | { tipo: "arquivo"; arquivo: string }
  | { tipo: "local"; status: number; corpo: unknown }
  | { tipo: "erro"; status: number; mensagem: string };

/** Preferências que a demonstração guarda no navegador (as do app instalado ficam no servidor). */
export type Prefs = { tema?: string; favorito?: string };

const VISITANTE = { nome: "Visitante", perfil: "admin", foto: false };

/** Caminho sem a origem; parâmetros vazios saem; ordem por nome (estável); serializado como URLSearchParams. */
export function chaveDe(caminho: string): string {
  const u = new URL(caminho, "http://vitrine.invalid");
  const pares = [...u.searchParams].filter(([, v]) => v !== "").sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
  const q = new URLSearchParams(pares).toString();
  return q ? `${u.pathname}?${q}` : u.pathname;
}

/** O que a demonstração responde. Muda `prefs` quando a ação é uma preferência (quem chama guarda no navegador). */
export function responder(m: Manifesto, metodo: string, caminho: string, corpo: unknown, prefs: Prefs): Resposta {
  const verbo = metodo.toUpperCase();
  const rota = chaveDe(caminho).split("?")[0];
  const dados = (corpo ?? {}) as Record<string, unknown>;

  if (rota === "/api/preferencias" && verbo === "GET") return { tipo: "local", status: 200, corpo: { tema: prefs.tema ?? "escuro" } };
  if (rota === "/api/preferencias" && verbo === "POST" && (dados.tema === "claro" || dados.tema === "escuro")) {
    prefs.tema = dados.tema;
    return { tipo: "local", status: 200, corpo: { tema: prefs.tema } };
  }
  if (rota === "/api/preferencias/favorito" && verbo === "POST" && typeof dados.nome === "string") {
    prefs.favorito = dados.nome.trim();
    return { tipo: "local", status: 200, corpo: { favorito: prefs.favorito } };
  }
  if (rota === "/api/sessao" && verbo === "GET") {
    return { tipo: "local", status: 200, corpo: { ativo: true, precisa_criar_admin: false, usuario: VISITANTE,
      ultimo_usuario: VISITANTE.nome, usuarios: [], favorito: prefs.favorito ?? "" } };
  }
  if (verbo !== "GET") return { tipo: "erro", status: 403, mensagem: MSG_SO_LEITURA };

  const arquivo = m.respostas[chaveDe(caminho)];
  return arquivo ? { tipo: "arquivo", arquivo } : { tipo: "erro", status: 404, mensagem: MSG_NAO_GRAVADO };
}

/** Rotas cujo último pedido GET não estava gravado: entra a rota sem gravação, sai quando a mesma rota responde com
 *  algo gravado. Enquanto houver alguma, a demonstração avisa que o que está na tela pode ser do filtro anterior. */
export function pendentes(atual: ReadonlySet<string>, caminho: string, gravado: boolean): Set<string> {
  const rota = chaveDe(caminho).split("?")[0];
  const novo = new Set(atual);
  if (gravado) novo.delete(rota);
  else novo.add(rota);
  return novo;
}

/** Relógio parado na gravação: anda só o tempo que passou desde que a demonstração abriu. */
export function relogio(geradoEm: string, abertoEm: number, agora: number): number {
  return Date.parse(geradoEm) + (agora - abertoEm);
}
