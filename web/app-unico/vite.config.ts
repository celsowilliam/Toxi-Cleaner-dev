/// <reference types="vitest" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";

// Build vai para app_unico/estatico/ (servido pelo backend com CSP 'self'). Tudo empacotado: fontes, ícones e JS,
// sem CDN. Nomes com hash para o backend servir só a lista fixa de arquivos.
export default defineConfig({
  plugins: [react()],
  base: "./",
  build: {
    outDir: fileURLToPath(new URL("../../app_unico/estatico", import.meta.url)),
    emptyOutDir: true,
    assetsInlineLimit: 0,
    sourcemap: false,
  },
  test: {
    environment: "jsdom",
    globals: true,
    include: ["src/testes/**/*.test.{ts,tsx}"],
  },
});
