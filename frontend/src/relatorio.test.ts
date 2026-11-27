import { test } from "node:test";
import assert from "node:assert/strict";
import { zeradosAnomalos } from "./relatorio.ts";

const ano = (pares: [number, number][]) => { const v = Array(12).fill(0); for (const [m, x] of pares) v[m - 1] = x; return v; };

test("zero num mês em que a conta costuma ter valor é marcado", () => {
  assert.deepEqual([...zeradosAnomalos(ano([[7, 102], [8, 102], [9, 0], [10, 102]]), [7, 8, 9, 10])], [9]);
});

test("conta eventual (valor na minoria dos meses) não marca nada", () => {
  assert.deepEqual([...zeradosAnomalos(ano([[10, 102]]), [7, 8, 9, 10])], []);
});

test("um mês só não tem com o que comparar", () => {
  assert.deepEqual([...zeradosAnomalos(ano([]), [10])], []);
});

test("conta que só tem valor em metade dos meses (ex.: começou no meio do ano) não é marcada", () => {
  assert.deepEqual([...zeradosAnomalos(ano([[6, 500], [7, 500], [8, 500], [9, 500]]), [1, 2, 3, 4, 5, 6, 7, 8, 9])], []);
});
