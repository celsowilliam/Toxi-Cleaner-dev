import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import LimiteErro from "./LimiteErro.jsx";
import "./estilo.css";

createRoot(document.getElementById("raiz")).render(<LimiteErro><App /></LimiteErro>);
