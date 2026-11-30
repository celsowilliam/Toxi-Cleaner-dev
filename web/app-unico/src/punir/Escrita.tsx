import { useMemo, useRef, useState } from "react";
import { LoaderCircle } from "lucide-react";
import type { ClienteApi } from "../api";
import { mensagemPunir, punir, type PedidoEscrita, type RascunhoEscrita } from "./dados";

// As escritas do Garga e do Painel (corrigir o placar, enviar para a planilha, marcar no EMAC): o app só confere o
// pedido e devolve o que mudaria. A ação real está desligada: "Confirmar" não faz nada e nada chama /api/acao.

export const ESCRITA_DESLIGADA = "Gravar ainda está desligado no app novo: use o Clássico.";

type Estado = { lendo?: boolean; r?: RascunhoEscrita; erro?: string };

export function useEscrita(cliente: ClienteApi) {
  const api = useMemo(() => punir(cliente), [cliente]);
  const [estado, setEstado] = useState<Estado>({});
  const vez = useRef(0);
  const descartar = () => { vez.current += 1; setEstado({}); };
  const simular = (pedido: PedidoEscrita) => {
    const n = ++vez.current;
    setEstado({ lendo: true });
    api.rascunhoEscrita(pedido).then((r) => { if (n === vez.current) setEstado({ r }); },
                                     (e) => { if (n === vez.current) setEstado({ erro: mensagemPunir(e) }); });
  };
  return { estado, descartar, simular };
}

export function VistaEscrita({ estado }: { estado: Estado }) {
  const r = estado.r;
  return (
    <>
      {estado.lendo && <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Conferindo...</p>}
      {estado.erro && <p className="faixa-erro" role="alert">{estado.erro}</p>}
      {r && (
        <div className="punir-simulacao" role="region" aria-label="O que vai mudar">
          <p><b>Simulação: nada foi gravado.</b></p>
          {r.acao === "placar" && <p>Smurfs de hoje: de <b>{r.foto.atual}</b> para <b>{r.foto.novo}</b>.</p>}
          {r.acao === "nuvem" && <p>Atualizar com a nuvem o placar de hoje. Neste PC agora: <b>{r.foto.smurfs}</b> smurfs e <b>{r.foto.principais}</b> principais.</p>}
          {r.acao === "planilha" && (
            <p>Planilha <b>{r.foto.planilha}</b>: enviar o total de <b>{r.foto.total}</b>.
              {" "}{r.foto.ja_enviado === null ? "Ainda não foi enviado hoje." : `Já foi enviado ${r.foto.ja_enviado} hoje.`}</p>
          )}
          {r.acao === "emac" && <p>Marcar no EMAC o par <span className="mono">{r.foto.steam_a} × {r.foto.steam_b}</span> como <b>{r.foto.rotulo}</b>.</p>}
          <div className="caso-decidir">
            <button type="button" className="botao perigo" disabled>Confirmar</button>
            <span className="texto-2">{ESCRITA_DESLIGADA}</span>
          </div>
        </div>
      )}
    </>
  );
}
