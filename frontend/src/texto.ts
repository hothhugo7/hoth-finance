/** Número com a palavra no singular só quando é 1: "1 dia", "0 dias", "7 boletos". */
export function contagem(n: number, um: string, varios: string): string {
  return `${n} ${n === 1 ? um : varios}`;
}
