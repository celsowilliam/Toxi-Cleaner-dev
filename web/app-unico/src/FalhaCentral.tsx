import { useEffect, useState } from "react";
import { aoFalhar, type Falha } from "./api";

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
  useEffect(() => aoFalhar((f) => setFalha({ ...f, onde: `${tela()}, ao ${passoDe(f.rota)}` })), []);
  if (!falha) return null;
  return (
    <section className="caso-decidir" aria-label="O que deu errado">
      <div>
        <p><b>Onde:</b> {falha.onde}</p>
        <p><b>O que aconteceu:</b> {falha.o_que}</p>
        <p><b>Por quê:</b> {falha.por_que}</p>
        <p><b>Gravou?</b> {falha.gravou === false ? "Não, nada foi gravado." : "Não sei: confira no site antes de repetir."}</p>
        <p><b>O que fazer:</b> {falha.gravou === null ? "confira no site e só então repita" : falha.fazer}</p>
      </div>
      <button type="button" className="botao" onClick={() => setFalha(null)}>Fechar aviso</button>
    </section>
  );
}
