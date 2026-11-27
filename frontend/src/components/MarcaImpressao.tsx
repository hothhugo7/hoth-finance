/** Marca dos relatórios impressos (DRE, DFC): o "H" com a seta de gráfico subindo — a mesma do ícone do app — em preto,
 *  "Hoth Finance" e, embaixo e mais discreto, "HOTH SOLUTIONS". Igual ao cabeçalho das fichas do Exemplo RH. */
export function MarcaImpressao() {
  return (
    <div className="ri-marca">
      <svg viewBox="0 0 126 100" aria-hidden="true">
        <path d="M18 8 L36 20 L36 50 L64 32 L64 20 L82 8 L82 92 L64 80 L64 52 L36 70 L36 80 L18 92 Z" fill="#000" />
        <g fill="none" strokeLinecap="round" strokeLinejoin="round">
          {/* contorno branco separa a seta do "H" (no papel não há cor) */}
          <path d="M58 96 L76 76 L88 88 L113 60" stroke="#fff" strokeWidth="13" />
          <path d="M60 94 L76 76 L88 88 L108 65" stroke="#000" strokeWidth="5.5" />
          <path d="M100 59 L114 58 L113 72" stroke="#000" strokeWidth="5.5" />
        </g>
      </svg>
      <div><strong>Hoth Finance</strong><span>HOTH SOLUTIONS</span></div>
    </div>
  );
}
