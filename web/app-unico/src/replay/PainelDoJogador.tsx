import { useEffect, useMemo, useState, type RefObject } from "react";
import type { ClienteApi } from "../api";
import { punir } from "../punir/dados";
import TelaPunir from "../punir/TelaPunir";
import { PUNIU } from "../punir/Ultimos";
import { mensagemErro, reportsSemana, useLeituraDaChave } from "../reports/dados";
import { ORIGEM_REPLAY } from "./PaginaDoReplay";
import { PunirOJogador } from "./PunirDali";

// Punir, banir ou alertar o jogador aberto na página do Replay. A página só pede (semana e ID); os dados são lidos pelo app e o
// envio é o mesmo da tela Punir. O painel abre por cima do quadro, que continua montado: "Voltar" cai no mesmo jogador.

type Pedido = { acao: "punir" | "banir" | "alerta"; semana: string; jogador: string };
const ROTULO = { punir: "Punir", banir: "Banir", alerta: "Alerta" };

export default function PainelDoJogador({ cliente, quadro }: { cliente: ClienteApi; quadro: RefObject<HTMLIFrameElement> }) {
  const [pedido, setPedido] = useState<Pedido | null>(null);
  useEffect(() => {
    let jogador = "";
    const marcar = (id: string) => {
      cliente.ler<{ aplicados?: unknown }>("/api/punir/jogador", { id }).then(
        (r) => { if (Array.isArray(r?.aplicados)) quadro.current?.contentWindow?.postMessage({ tipo: "app-aplicados", jogador: id, itens: r.aplicados }, ORIGEM_REPLAY); },
        () => {});                                     // sem a marca não se afirma nada
    };
    const ouvir = (e: MessageEvent) => {
      const d = e.data;
      if (e.origin !== ORIGEM_REPLAY || e.source !== quadro.current?.contentWindow || !/^\d{1,12}$/.test(d?.jogador)) return;
      if (d.tipo === "app-jogador") marcar((jogador = d.jogador));
      else if (d.tipo === "app-punir" && Object.prototype.hasOwnProperty.call(ROTULO, d.acao) && typeof d.semana === "string") {
        jogador = d.jogador;
        setPedido({ acao: d.acao, semana: d.semana, jogador: d.jogador });
      }
    };
    const puniu = () => { if (jogador) marcar(jogador); };
    window.addEventListener("message", ouvir);
    window.addEventListener(PUNIU, puniu);
    return () => { window.removeEventListener("message", ouvir); window.removeEventListener(PUNIU, puniu); };
  }, [cliente, quadro]);
  if (!pedido) return null;
  return (
    <div className="painel-jogador" role="region" aria-label={`${ROTULO[pedido.acao]} jogador`}>
      <div className="caso-decidir">
        <button type="button" className="botao" onClick={() => setPedido(null)}>Voltar ao jogador</button>
        <b>{ROTULO[pedido.acao]} · ID <span className="mono">{pedido.jogador}</span></b>
      </div>
      {pedido.acao === "alerta" ? <TelaPunir key={pedido.jogador} aba="alerta" inicial={{ contas: pedido.jogador }} />
        : <DoReport key={`${pedido.acao}|${pedido.jogador}`} cliente={cliente} pedido={pedido} />}
    </div>
  );
}

function DoReport({ cliente, pedido }: { cliente: ClienteApi; pedido: Pedido }) {
  const api = useMemo(() => punir(cliente), [cliente]);
  const lido = useLeituraDaChave(async () => {
    const semana = reportsSemana(cliente);
    const [linhas, vereditos] = await Promise.all([semana.linhas(pedido.semana), semana.vereditos(pedido.semana)]);
    return { jogador: linhas.jogadores.find((j) => j.id_gc === pedido.jogador), vereditos };
  }, `${pedido.semana}|${pedido.jogador}`, mensagemErro);
  if (lido.carregando) return <p className="texto-3">Lendo o report...</p>;
  if (lido.erro || !lido.dados) return <p className="faixa-erro" role="alert">{lido.erro ?? "Não consegui ler o report."}</p>;
  const j = lido.dados.jogador;
  if (!j || !j.partidas.length) return <p className="faixa-erro" role="alert">Não achei este jogador na semana lida.</p>;
  if (j.banido) return <p className="faixa-erro" role="alert">Jogador já banido na GC.</p>;
  return <PunirOJogador api={api} jogador={j} vereditos={lido.dados.vereditos} banir={pedido.acao === "banir"} />;
}
