import { test } from "node:test";
import assert from "node:assert/strict";
import { contagem } from "./texto.ts";

test("contagem: singular só quando é 1", () => {
  assert.equal(contagem(1, "dia", "dias"), "1 dia");
  assert.equal(contagem(1, "boleto", "boletos"), "1 boleto");
  assert.equal(contagem(0, "dia", "dias"), "0 dias");
  assert.equal(contagem(7, "boleto", "boletos"), "7 boletos");
});
