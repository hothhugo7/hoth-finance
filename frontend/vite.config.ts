import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

/** Na demonstração (build `vitrine`) o tema da abertura vem do navegador, não do servidor. */
const TEMA_DA_VITRINE = `<script>
      try {
        var p = JSON.parse(localStorage.getItem("hoth.vitrine.prefs") || "{}");
        if (p.tema === "claro" || p.tema === "escuro") document.documentElement.dataset.tema = p.tema;
      } catch (e) {}
    </script>`;

const temaDaVitrine = (): Plugin => ({
  name: "tema-da-vitrine",
  transformIndexHtml: (html) => html.replace(/<!--tema-servidor-->[\s\S]*?<!--\/tema-servidor-->/, TEMA_DA_VITRINE),
});

export default defineConfig(({ mode }) => mode === "vitrine"
  ? {
      plugins: [react(), temaDaVitrine()],
      base: "./",
      build: { outDir: process.env.HOTH_VITRINE_SAIDA ?? "../docs/app", emptyOutDir: true },
    }
  : {
      plugins: [react()],
      build: { outDir: "../hoth/web/static", emptyOutDir: true },
      server: { proxy: { "/api": "http://127.0.0.1:8765" } },
    });
