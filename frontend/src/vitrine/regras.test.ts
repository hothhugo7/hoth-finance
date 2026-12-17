import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { chaveDe, responder, relogio, pendentes, MSG_NAO_GRAVADO, MSG_SO_LEITURA, type Manifesto } from "./regras.ts";

const exemplos: [string, string][] = JSON.parse(readFileSync(new URL("./chaves.exemplo.json", import.meta.url), "utf8"));
const m: Manifesto = {
  gerado_em: "2026-12-17T10:00:00",
  respostas: { "/api/dre": "a1.json", "/api/despesas?ate=2026-03&de=2026-01": "a2.json" },
};

test("chaveDe normaliza a query igual aos exemplos", () => {
  for (const [caminho, chave] of exemplos) assert.equal(chaveDe(caminho), chave, caminho);
});

test("GET gravado devolve o arquivo", () => {
  assert.deepEqual(responder(m, "GET", "/api/dre", null, {}), { tipo: "arquivo", arquivo: "a1.json" });
  assert.deepEqual(responder(m, "GET", "/api/despesas?de=2026-01&ate=2026-03", null, {}), { tipo: "arquivo", arquivo: "a2.json" });
});

test("GET sem gravação dá 404 com MSG_NAO_GRAVADO", () => {
  assert.deepEqual(responder(m, "GET", "/api/despesas?de=2026-02&ate=2026-03", null, {}),
    { tipo: "erro", status: 404, mensagem: MSG_NAO_GRAVADO });
});

test("POST, PUT, PATCH e DELETE dão 403 com MSG_SO_LEITURA", () => {
  for (const metodo of ["POST", "PUT", "PATCH", "DELETE", "post"])
    for (const caminho of ["/api/importacao/gravar", "/api/sessao/sair", "/api/dre"])
      assert.deepEqual(responder(m, metodo, caminho, {}, {}), { tipo: "erro", status: 403, mensagem: MSG_SO_LEITURA }, `${metodo} ${caminho}`);
});

test("sessão é o Visitante administrador", () => {
  const r = responder(m, "GET", "/api/sessao", null, {});
  assert.equal(r.tipo, "local");
  if (r.tipo !== "local") return;
  assert.equal(r.status, 200);
  const corpo = r.corpo as { ativo: boolean; precisa_criar_admin: boolean; usuario: unknown };
  assert.equal(corpo.ativo, true);
  assert.equal(corpo.precisa_criar_admin, false);
  assert.deepEqual(corpo.usuario, { nome: "Visitante", perfil: "admin", foto: false });
});

test("tema grava e volta nas preferências", () => {
  const prefs = {};
  const antes = responder(m, "GET", "/api/preferencias", null, prefs);
  assert.deepEqual(antes, { tipo: "local", status: 200, corpo: { tema: "escuro" } });
  assert.deepEqual(responder(m, "POST", "/api/preferencias", { tema: "claro" }, prefs), { tipo: "local", status: 200, corpo: { tema: "claro" } });
  assert.deepEqual(responder(m, "GET", "/api/preferencias", null, prefs), { tipo: "local", status: 200, corpo: { tema: "claro" } });
  assert.deepEqual(prefs, { tema: "claro" });
});

test("favorito responde ok sem gravar no banco", () => {
  const prefs = {};
  assert.deepEqual(responder(m, "POST", "/api/preferencias/favorito", { nome: "Visitante" }, prefs),
    { tipo: "local", status: 200, corpo: { favorito: "Visitante" } });
  const s = responder(m, "GET", "/api/sessao", null, prefs);
  assert.equal(s.tipo === "local" && (s.corpo as { favorito: string }).favorito, "Visitante");
});

test("relógio anda a partir da gravação", () => {
  assert.equal(relogio("2026-12-17T10:00:00", 1000, 61000), Date.parse("2026-12-17T10:00:00") + 60000);
});

test("pendentes: rota sem gravação entra; resposta gravada da mesma rota sai; outra rota não mexe", () => {
  const vazio = new Set<string>();
  const um = pendentes(vazio, "/api/lancamentos?busca=aluguel&pagina=1", false);
  assert.deepEqual([...um], ["/api/lancamentos"]);
  assert.equal(vazio.size, 0, "não muda o conjunto recebido");
  assert.deepEqual([...pendentes(um, "/api/dre", true)], ["/api/lancamentos"]);
  assert.deepEqual([...pendentes(um, "/api/lancamentos?pagina=1", true)], []);
  assert.deepEqual([...pendentes(um, "/api/lancamentos?busca=outra", false)], ["/api/lancamentos"]);
});
