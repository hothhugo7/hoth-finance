import { ReactNode } from "react";

/** Folha para impressão sem o cabeçalho/rodapé do navegador (data, endereço, nº da página): a página impressa tem margem
 *  zero e as margens vêm deste quadro — o cabeçalho e o rodapé da tabela se repetem em toda folha, com "Hoth Finance"
 *  discreto no topo, ao centro. */
export function FolhaImpressao({ children }: { children: ReactNode }) {
  return (
    <table className="folha-impressao">
      <thead><tr><td><div className="folha-topo">Hoth Finance</div></td></tr></thead>
      <tbody><tr><td>{children}</td></tr></tbody>
      <tfoot><tr><td><div className="folha-base" /></td></tr></tfoot>
    </table>
  );
}
