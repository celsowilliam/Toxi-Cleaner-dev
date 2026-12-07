import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
// fontes empacotadas pelo Vite (sem CDN): só o subconjunto latino, nos pesos usados
import "@fontsource/inter/latin-400.css";
import "@fontsource/inter/latin-500.css";
import "@fontsource/inter/latin-600.css";
import "@fontsource/jetbrains-mono/latin-400.css";
import "./estilo/tokens.css";
import "./estilo/app.css";
import App from "./App";
import AguardandoLogin from "./AguardandoLogin";
import { criarCliente, vigiarChaveNova } from "./api";

vigiarChaveNova();
const cliente = criarCliente();

createRoot(document.getElementById("raiz")!).render(
  <StrictMode>
    <App cliente={cliente} />
    <AguardandoLogin cliente={cliente} />
  </StrictMode>,
);
