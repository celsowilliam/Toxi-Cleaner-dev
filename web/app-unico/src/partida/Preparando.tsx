import { useEffect, useRef, useState } from "react";
import { LoaderCircle } from "lucide-react";
import { AGUARDANDO } from "../AguardandoLogin";
import type { ClienteApi } from "../api";
import { mensagemReplay, replay, INTERVALO_FILA_MS } from "../replay/dados";
import { pedeLogin, prepararTudo } from "../replay/preparar";
import { vozChat } from "../replay/vozchat";

// Abrir a partida já lê o chat e gera o replay com a voz no que faltar (preparar_tudo, uma vez). Quando algo que
// faltava fica pronto, a aba aberta é lida de novo.

type Estado = { texto?: string; erro?: string };

export default function Preparando({ cliente, partida, aoPronto, intervaloMs = INTERVALO_FILA_MS }: {
  cliente: ClienteApi; partida: string; aoPronto: () => void; intervaloMs?: number;
}) {
  const [rodada, setRodada] = useState(0);
  const [estado, setEstado] = useState<Estado>({});
  const pedido = useRef<{ chave: string; promessa: ReturnType<typeof prepararTudo> }>();
  const pronto = useRef(aoPronto);
  pronto.current = aoPronto;
  useEffect(() => {
    let vivo = true;
    let relogio: number | undefined;
    const chave = `${partida}|${rodada}`;
    if (pedido.current?.chave !== chave) {
      pedido.current = { chave, promessa: prepararTudo(cliente, partida, ["chat", "voz"], rodada > 0) };
    }
    const motor = replay(cliente), leitor = vozChat(cliente);
    pedido.current.promessa.then(async (p) => {
      let chat = p.chat, voz = p.voz;
      const faltava = chat === "lendo" || voz === "na_fila" || voz === "gerando";
      while (vivo && (chat === "lendo" || voz === "na_fila" || voz === "gerando")) {
        let login = false;
        if (chat === "lendo") {
          const c = await leitor.chat(partida);
          if (c.estado === "lido" || c.estado === "erro") chat = c.estado;
          else login = pedeLogin(c.msg);
        }
        if (voz === "na_fila" || voz === "gerando") {
          const e = await motor.estado();
          const meu = e.atual?.id === partida ? e.atual : null;
          if (meu) { voz = "gerando"; login = login || pedeLogin(meu.aviso); }
          else if (e.fila.some((f) => f.id === partida)) voz = "na_fila";
          else voz = e.feitas.some((f) => f.id === partida && f.erro) ? "erro" : "pronta";
        }
        if (!vivo) return;
        if (chat !== "lendo" && voz !== "na_fila" && voz !== "gerando") break;
        const partes = [chat === "lendo" && "lendo o chat", voz === "gerando" && "gerando o replay", voz === "na_fila" && "na fila do Replay"];
        setEstado({ texto: login ? AGUARDANDO : `Preparando: ${partes.filter(Boolean).join(", ")}...` });
        await new Promise((r) => { relogio = window.setTimeout(r, intervaloMs); });
      }
      if (!vivo) return;
      const falhou = [chat === "erro" && "o chat", (voz === "erro" || voz === "parada") && "o replay"].filter(Boolean);
      setEstado(falhou.length ? { erro: `Não consegui preparar ${falhou.join(" e ")}.` } : {});
      if (faltava) pronto.current();
    }).catch((e) => { if (vivo) setEstado({ erro: mensagemReplay(e) }); });
    return () => { vivo = false; window.clearTimeout(relogio); };
  }, [cliente, partida, rodada, intervaloMs]);
  if (estado.erro) {
    return (
      <div className="caso-decidir">
        <p className="faixa-erro" role="alert">{estado.erro}</p>
        <button type="button" className="botao" onClick={() => { setEstado({}); setRodada((r) => r + 1); }}>Tentar de novo</button>
      </div>
    );
  }
  return estado.texto ? <p className="lendo-replay" role="status"><LoaderCircle size={15} className="girando" aria-hidden="true" />{estado.texto}</p> : null;
}
