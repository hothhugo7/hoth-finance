/** Regras do relatório impresso da DRE (sem React, testável com `node --test`). */

/** Meses do período em que a conta está zerada embora costume ter valor: tem valor ≠ 0 em pelo menos 3/4 dos
 *  OUTROS meses do período. Ex.: ACIL 102,00 em jul, ago e out e zero em set → set. Período de 1 mês → nada. */
export function zeradosAnomalos(valores: number[], meses: number[]): Set<number> {
  const saida = new Set<number>();
  if (meses.length < 2) return saida;
  const tem = (m: number) => Math.abs(valores[m - 1] ?? 0) > 0.005;
  for (const m of meses) {
    if (tem(m)) continue;
    const outros = meses.filter((x) => x !== m);
    if (outros.filter(tem).length * 4 >= outros.length * 3) saida.add(m);   // valor em ≥ 3/4 dos outros meses
  }
  return saida;
}

/** Subtotais da DFC (tela e impressão): somas acumuladas dos grupos até o código indicado. Sem nome de indicador, para
 *  não competir com a "geração de caixa" do dashboard Caixa (regra única por indicador). */
export const SUBTOTAIS_DFC: Record<string, string> = { "07": "Subtotal das operações (01 a 07)", "10": "Antes das movimentações bancárias (01 a 10)" };
