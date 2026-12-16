import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { Portao } from "./acesso";
import { Avisos } from "./components/ui";
import { PeriodoProvider } from "./components/Periodo";
import "./styles.css";
import "./tema-claro.css";
import "./tema-escuro.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Avisos>
      <Portao><PeriodoProvider><App /></PeriodoProvider></Portao>
    </Avisos>
  </StrictMode>,
);
