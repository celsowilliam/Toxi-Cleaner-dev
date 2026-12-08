import { useCallback, useEffect, useRef, useState } from "react";
import type { ClienteApi } from "../api";

// "Gerar prova e abrir veredito" no replay do navegador: o app abre "Reports por semana" e entrega o alvo à página do
// Replay (no quadro), que abre o formulário sem apagar o que já foi digitado lá. Nada é salvo aqui.

export type Pedido = { acao: "abrir" | "ver"; alvo: string; n: number };
let pendente: Pedido | null = null;
const ouvintes = new Set<() => void>();

export const pedidoValido = (p: unknown): p is Pedido => {
  const x = p as Pedido | null;
  return !!x && (x.acao === "abrir" || x.acao === "ver") && /^\d+:\d+$/.test(x.alvo) && typeof x.n === "number";
};
export function publicar(p: Pedido | null) { pendente = p; ouvintes.forEach((f) => f()); }

/** Pergunta ao app a cada segundo. Fora de "Reports por semana", com algo digitado ou janela de confirmação aberta,
 *  não troca de tela sozinho: devolve a função do botão "Abrir veredito". */
export function usePedidoVeredito(cliente: ClienteApi | null, naSemana: boolean, abrirSemana: () => void): (() => void) | null {
  const [esperando, setEsperando] = useState(false);
  const digitado = useRef(false);
  const tela = useRef({ naSemana, abrirSemana });
  tela.current = { naSemana, abrirSemana };

  useEffect(() => {
    const digitou = (e: Event) => { if ((e.target as Element | null)?.closest?.(".principal, dialog")) digitado.current = true; };
    const trocou = () => { digitado.current = false; };
    document.addEventListener("input", digitou, true);
    window.addEventListener("hashchange", trocou);
    return () => { document.removeEventListener("input", digitou, true); window.removeEventListener("hashchange", trocou); };
  }, []);

  useEffect(() => {
    if (!cliente) return;
    let vivo = true, espera: ReturnType<typeof setTimeout> | undefined;
    const perguntar = async () => {
      try {
        const r = await cliente.ler<{ pedido?: unknown }>("/api/replay/pedido_veredito", {});
        const p = r?.pedido;
        if (vivo && pedidoValido(p)) {
          publicar(p);
          const ocupado = !tela.current.naSemana && (digitado.current || document.querySelector("dialog[open], [role=dialog]"));
          if (ocupado) setEsperando(true);
          else tela.current.abrirSemana();
        }
      } catch (e) {
        if ((e as { status?: number })?.status === 404) return;     // app aberto antes desta versão
      }
      if (vivo) espera = setTimeout(perguntar, 1000);
    };
    espera = setTimeout(perguntar, 1000);
    return () => { vivo = false; clearTimeout(espera); };
  }, [cliente]);

  const abrir = useCallback(() => { setEsperando(false); tela.current.abrirSemana(); }, []);
  useEffect(() => { if (naSemana) setEsperando(false); }, [naSemana]);
  return esperando ? abrir : null;
}

/** Manda o pedido pendente à página do Replay até ela confirmar (ela pode ainda estar carregando). */
export function useEntrega(origem: string | null) {
  const quadro = useRef<HTMLIFrameElement>(null);
  useEffect(() => {
    if (!origem) return;
    const mandar = () => {
      if (pendente) quadro.current?.contentWindow?.postMessage({ tipo: "veredito", ...pendente }, origem);
    };
    const recebido = (e: MessageEvent) => {
      if (e.origin === origem && e.data?.tipo === "veredito-recebido" && e.data.n === pendente?.n) pendente = null;
    };
    window.addEventListener("message", recebido);
    ouvintes.add(mandar);
    const t = setInterval(mandar, 700);
    mandar();
    return () => { clearInterval(t); ouvintes.delete(mandar); window.removeEventListener("message", recebido); };
  }, [origem]);
  return quadro;
}
