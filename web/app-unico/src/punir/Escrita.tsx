import { useMemo, useRef, useState } from "react";
import { LoaderCircle } from "lucide-react";
import type { ClienteApi } from "../api";
import { useCliente } from "../contexto";
import ConfirmarAcao from "../ConfirmarAcao";
import { lerAndamento } from "./acaoPunir";
import { mensagemPunir, punir, type PedidoEscrita, type RascunhoEscrita } from "./dados";

// As escritas do Garga e do Painel (corrigir o placar, enviar para a planilha, marcar no EMAC): primeiro o que mudaria;
// depois Preparar e Confirmar (ConfirmarAcao). Sem a chave deste PC o app responde 501 e a tela diz.

export const ESCRITA_DESLIGADA = "Gravar está desligado neste PC (a chave desta ação não está ligada): use o Clássico.";

// recusas dadas antes de gravar qualquer coisa
const RECUSAS: Record<string, string> = {
  rascunho_vencido: "O pedido venceu. Peça de novo.",
  nada_para_enviar: "Não há nada para enviar hoje.",
  par_mudou: "O par aberto no app mudou. Abra o par de novo.",
  sem_par_do_emac: "Só dá para marcar um par da busca em Pares do EMAC.",
  par_ja_decidido: "Este par já foi decidido.",
  placar_corrigido: "O número de hoje foi corrigido à mão: a nuvem não é consultada.",
  nao_consegui_ler: "Não consegui ler os dados deste PC.",
};

/** O que fica travado: o mesmo alvo num pedido novo também não repete. */
function alvo(p: PedidoEscrita): string {
  if (p.acao === "emac") return `emac|${p.marca}`;
  return p.acao === "planilha" ? `planilha|${p.admin_id}|${p.planilha}` : `placar|${p.admin_id}`;
}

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
  const cliente = useCliente();
  return (
    <>
      {estado.lendo && <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Conferindo...</p>}
      {estado.erro && <p className="faixa-erro" role="alert">{estado.erro}</p>}
      {r && (
        <div className="punir-simulacao" role="region" aria-label="O que vai mudar">
          <p><b>Prévia: nada foi gravado.</b></p>
          {r.acao === "placar" && <p>Smurfs de hoje: de <b>{r.foto.atual}</b> para <b>{r.foto.novo}</b>.</p>}
          {r.acao === "nuvem" && <p>Atualizar com a nuvem o placar de hoje. Neste PC agora: <b>{r.foto.smurfs}</b> smurfs e <b>{r.foto.principais}</b> principais.</p>}
          {r.acao === "planilha" && (
            <p>Planilha <b>{r.foto.planilha}</b>: enviar o total de <b>{r.foto.total}</b>.
              {" "}{r.foto.ja_enviado === null ? "Ainda não foi enviado hoje." : `Já foi enviado ${r.foto.ja_enviado} hoje.`}</p>
          )}
          {r.acao === "emac" && <p>Marcar no EMAC o par <span className="mono">{r.foto.steam_a} × {r.foto.steam_b}</span> como <b>{r.foto.rotulo}</b>.</p>}
          {cliente && <ConfirmarAcao key={r.caso} cliente={cliente} a={{
            tipo: r.tipo, decisao: "aplicar", caso: r.caso, acao: r.acao, foto: r.foto, alvo: alvo(r.pedido),
            desligada: ESCRITA_DESLIGADA, recusas: RECUSAS,
            andamento: async (c, caso) => {
              const x = await lerAndamento(c);
              return x.caso === caso && x.estado !== "parado" ? { estado: x.estado, mensagem: x.mensagem, link: "" } : null;
            },
          }} />}
        </div>
      )}
    </>
  );
}
