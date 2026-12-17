import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { Portao } from "./acesso";
import { Avisos } from "./components/ui";
import { PeriodoProvider } from "./components/Periodo";
import "./styles.css";
import "./tema-claro.css";
import "./tema-escuro.css";
import "./movel.css";

async function iniciar() {
  // demonstração (build `vitrine`): dados gravados, relógio do dia da gravação, faixa e sugestões — fora dele nem entra no código
  if (import.meta.env.MODE === "vitrine") await (await import("./vitrine")).ativar();
  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <Avisos>
        <Portao><PeriodoProvider><App /></PeriodoProvider></Portao>
      </Avisos>
    </StrictMode>,
  );
}

void iniciar();
