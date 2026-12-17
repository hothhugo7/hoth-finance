import { useState } from "react";

/** Foto de perfil do usuário (do banco) ou a inicial do nome, num círculo. `versao` força recarregar depois de trocar. */
export function Avatar({ nome, foto, tamanho = 30, versao = 0 }: { nome: string; foto?: boolean; tamanho?: number; versao?: number }) {
  const [falhou, setFalhou] = useState(false);
  const estilo = { width: tamanho, height: tamanho, fontSize: Math.round(tamanho * 0.42) };
  if (foto && !falhou && import.meta.env.MODE !== "vitrine") {   // a demonstração não grava fotos
    return <img className="avatar" style={estilo} alt="" aria-hidden="true" onError={() => setFalhou(true)}
                src={`/api/usuarios/foto/${encodeURIComponent(nome)}?v=${versao}`} />;
  }
  return <span className="avatar avatar-inicial" style={estilo} aria-hidden="true">{nome.trim().charAt(0).toUpperCase()}</span>;
}

/** Lê a imagem escolhida, recorta o quadrado do centro (mais para cima, onde fica o rosto) e reduz para 320 px em JPEG. */
export function prepararFoto(arquivo: File): Promise<string> {
  return new Promise((ok, erro) => {
    if (!arquivo.type.startsWith("image/")) { erro(new Error("Escolha um arquivo de imagem.")); return; }
    const url = URL.createObjectURL(arquivo);
    const img = new Image();
    img.onload = () => {
      const lado = Math.min(img.width, img.height);
      const x = (img.width - lado) / 2;
      const y = img.height > img.width ? (img.height - lado) * 0.2 : 0;
      const tela = document.createElement("canvas");
      tela.width = tela.height = 320;
      tela.getContext("2d")!.drawImage(img, x, y, lado, lado, 0, 0, 320, 320);
      URL.revokeObjectURL(url);
      ok(tela.toDataURL("image/jpeg", 0.86));
    };
    img.onerror = () => { URL.revokeObjectURL(url); erro(new Error("Não consegui abrir a imagem.")); };
    img.src = url;
  });
}
