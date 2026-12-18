import { useEffect, useState } from "react";
import { aoFalhar, type Falha } from "./api";
import "./falha.css";

// O aviso único de falha do app: ONDE, O QUE, POR QUÊ, SE GRAVOU e O QUE FAZER. Todo pedido passa por api.ts, que avisa aqui.

const PASSOS: Record<string, string> = { preparar: "preparar a ação", iniciar: "começar", enviar: "enviar", enviar_jogador: "enviar",
  executar: "executar", buscar: "buscar", buscar_jogador: "buscar", parar: "parar", pausar: "pausar", retomar: "retomar",
  login_drive: "abrir o login do Google", analisar: "analisar o dia", abrir_report: "abrir o report no site", estado: "acompanhar a tarefa", andamento: "executar", importacao: "importar o Replay",
  pares_estado: "buscar os pares", par_estado: "ler as contas", jogo_estado: "ler as partidas", smurf_estado: "ler a voz",
  chat_partida: "ler o chat", voz_partida: "ler a voz" };

export const passoDe = (rota: string) => PASSOS[rota.split("/").pop() ?? ""] ?? "ler os dados";
const tela = () => document.querySelector("aside a[aria-current]")?.textContent?.trim() || "App";

export function FalhaCentral() {
  const [falha, setFalha] = useState<(Falha & { onde: string }) | null>(null);
  useEffect(() => aoFalhar((f) => (setCopiado(false), setFalha({ ...f, onde: f.rota === "/api/replay/estado" ? "Fila do Replay GC (tarefa em segundo plano)" : `${tela()}, ao ${passoDe(f.rota)}` }))), []);
  const [copiado, setCopiado] = useState(false);
  if (!falha) return null;
  const tecnico = falha.tecnico || "";
  const copiar = () => {
    const texto = [`Erro na Atena, ${new Date().toLocaleString("pt-BR")}`, `Onde: ${falha.onde}`, `O que aconteceu: ${falha.o_que}`,
      `Por quê: ${falha.por_que}`, `Gravou: ${falha.gravou === false ? "não" : "não sei"}`, `Rota: ${falha.rota}`,
      tecnico && `Técnico: ${tecnico}`, ...(falha.registro ?? [])].filter(Boolean).join("\n");
    navigator.clipboard?.writeText(texto).then(() => setCopiado(true), () => setCopiado(false));
  };
  return (
    <section className="falha-cartao" aria-label="O que deu errado">
      <header>
        <b role="alert">Algo deu errado</b>
        <button type="button" className="botao-icone" aria-label="Fechar aviso" onClick={() => setFalha(null)}>×</button>
      </header>
      <p className="falha-resumo">{falha.o_que}</p>
      {falha.gravou === null && <p className="falha-gravou">Não sei se gravou: confira no site antes de repetir.</p>}
      <button type="button" className="botao" onClick={copiar}>{copiado ? "Copiado" : "Copiar erro"}</button>
      <details key={falha.rota + falha.o_que}>
        <summary>Ver detalhes</summary>
        <p><b>Onde:</b> {falha.onde}</p>
        <p><b>O que aconteceu:</b> {falha.o_que}</p>
        <p><b>Por quê:</b> {falha.por_que}</p>
        <p><b>Gravou?</b> {falha.gravou === false ? "Não, nada foi gravado." : "Não sei: confira no site antes de repetir."}</p>
        <p><b>O que fazer:</b> {falha.gravou === null ? "confira no site e só então repita" : falha.fazer}</p>
        {tecnico && <p><b>Técnico:</b> <span className="mono">{tecnico}</span></p>}
        {falha.registro && <><p><b>Registro do Replay GC (últimas linhas):</b></p><pre className="falha-registro">{falha.registro.join("\n")}</pre></>}
      </details>
    </section>
  );
}
