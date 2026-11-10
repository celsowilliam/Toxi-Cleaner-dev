import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";
// Só para conferir o visual: gera a página de teste numa pasta temporária (nunca na pasta do app).
export default defineConfig({
  plugins: [react()], root: path.resolve("src/exemplos"), base: "./",
  build: { outDir: process.env.SAIDA_TESTE, emptyOutDir: true, rollupOptions: { input: path.resolve("src/exemplos/teste.html") } },
});
