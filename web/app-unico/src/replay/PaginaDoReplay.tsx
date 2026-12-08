import { useEffect, useState, type ReactNode } from "react";
import { ExternalLink, LoaderCircle, RefreshCw } from "lucide-react";
import { useCliente } from "../contexto";
import type { ClienteApi } from "../api";
import { useEntrega } from "./pedidoVeredito";
import PainelDoJogador from "./PainelDoJogador";

// As próprias páginas do Replay GC (127.0.0.1:8771) dentro do app, sem cópia. A origem é outra: o JS delas não alcança o token
// do app, e o sandbox não deixa a página tomar a janela. A tela do app continua a um clique (e é o que aparece sem o Replay).
export const ORIGEM_REPLAY = "http://127.0.0.1:8771";
export const PAGINAS_DO_REPLAY: Record<string, string> = {
  "replay/semana": "/report", "replay/partida": "/", "replay/voz": "/voz", "replay/chat": "/chat",
  "replay/historico": "/historico", "smurf/vozes": "/smurf",
};
// O nome do quadro diz à página o que esconder (vale também depois de navegar lá dentro): nas ferramentas, a barra toda;
// no grupo Replay GC, os links de Voz, Chat e Smurf. Aberto sozinho no navegador, o Replay não muda.
const DO_REPLAY = ["/report", "/historico"];
const SANDBOX = "allow-scripts allow-same-origin allow-forms allow-modals allow-popups allow-popups-to-escape-sandbox allow-downloads";
export const TENTATIVAS = 8;
export const ESPERA_MS = 1500;

type Props = { caminho: string; titulo: string; pura?: boolean; children: ReactNode };

export default function PaginaDoReplay(props: Props) {
  const cliente = useCliente();
  return cliente ? <Quadro cliente={cliente} {...props} /> : <>{props.children}</>;
}

function Quadro({ cliente, caminho, titulo, pura, children }: Props & { cliente: ClienteApi }) {
  const [situacao, setSituacao] = useState<"abrindo" | "aberto" | "fora">("abrindo");
  const [doApp, setDoApp] = useState(false);
  const [vez, setVez] = useState(0);
  const quadro = useEntrega(caminho === "/report" ? ORIGEM_REPLAY : null);

  // quem responde na porta precisa ser o Replay; fechado, o próprio pedido faz o app subi-lo de novo
  useEffect(() => {
    let vivo = true, espera: ReturnType<typeof setTimeout> | undefined;
    const conferir = (resta: number) => {
      cliente.ler("/api/replay/estado", {}).then(() => vivo && setSituacao("aberto"), (e) => {
        if (!vivo) return;
        if ((e as { codigo?: string })?.codigo === "replay_fechado" && resta > 1) espera = setTimeout(() => conferir(resta - 1), ESPERA_MS);
        else setSituacao("fora");
      });
    };
    setSituacao("abrindo");
    conferir(TENTATIVAS);
    return () => { vivo = false; clearTimeout(espera); };
  }, [cliente, vez]);

  if (doApp || situacao === "fora") {
    return (
      <>
        <div className="replay-barra">
          {situacao === "fora" && <span className="texto-2" role="status">O Replay GC não respondeu: esta é a tela do app.</span>}
          <button type="button" className="botao" onClick={() => { setDoApp(false); setVez((v) => v + 1); }}>Abrir a página do Replay GC</button>
        </div>
        {children}
      </>
    );
  }
  if (situacao === "abrindo") {
    return <p className="lendo" role="status"><LoaderCircle size={15} className="girando" aria-hidden="true" />Abrindo o Replay GC...</p>;
  }
  return (
    <>
      {!pura && (
        <div className="replay-barra">
          <button type="button" className="botao" onClick={() => setVez((v) => v + 1)}><RefreshCw size={14} aria-hidden="true" />Recarregar</button>
          <button type="button" className="botao" onClick={() => setDoApp(true)}><ExternalLink size={14} aria-hidden="true" />Tela do app</button>
        </div>
      )}
      {caminho === "/report" && <PainelDoJogador cliente={cliente} quadro={quadro} />}
      <iframe ref={quadro} className="replay-quadro" name={DO_REPLAY.includes(caminho) ? "app-replay" : "app-ferramenta"} title={`Replay GC: ${titulo}`} src={ORIGEM_REPLAY + caminho} sandbox={SANDBOX}
              allow="clipboard-write; autoplay; fullscreen" />
    </>
  );
}
