import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Saída dentro do módulo Python: o app serve esses arquivos (lista fixa) em 127.0.0.1. Sem CDN: tudo local.
export default defineConfig({
  plugins: [react()],
  base: "/",
  build: { outDir: "../../modulos/garga/painel_smurf/estatico", emptyOutDir: true, sourcemap: false, modulePreload: { polyfill: false } },
});
