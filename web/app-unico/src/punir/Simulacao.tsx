import { useEffect, useRef, useState } from "react";
import { Gavel, LoaderCircle, Send } from "lucide-react";
import { useCliente } from "../contexto";
import ConfirmarPunir from "./ConfirmarPunir";
import { mensagemPunir, type Rascunho, type punir } from "./dados";

// Sem janela de confirmação: com o formulário completo o app monta o pedido e confere as contas no site sozinho; o botão
// que grava aparece ali mesmo, com o nick lido (ConfirmarPunir). Campo mudado descarta e relê. Enter nunca envia.

type Estado = { lendo?: boolean; r?: Rascunho; erro?: string };
export const ESPERA = { ms: 800 };      // parar de digitar antes de ler o site

export function useSimulacao(api: ReturnType<typeof punir>) {
  const [estado, setEstado] = useState<Estado>({});
  const [preso, setPreso] = useState(false);
  const vez = useRef(0);
  const enviando = useRef(false);                 // durante o envio nada descarta: o resultado precisa aparecer
  const enviado = useRef(false);                  // com resultado na tela, só uma mudança do staff o tira
  const prender = (sim: boolean, nadaFeito = false) => {
    enviando.current = sim; if (sim) enviado.current = true;
    if (nadaFeito) enviado.current = false;       // recusado: se o formulário já mudou, o pedido antigo sai
    setPreso(sim);
  };
  const descartar = () => { if (enviando.current) return; enviado.current = false; vez.current += 1; setEstado({}); };
  const simular = (corpo: Record<string, unknown>) => {
    const n = ++vez.current;
    setEstado({ lendo: true });
    api.rascunho(corpo).then((r) => { if (n === vez.current) setEstado({ r }); },
                             (e) => { if (n === vez.current) setEstado({ erro: mensagemPunir(e) }); });
  };
  return { estado, descartar, simular, preso, prender, enviado };
}

/** `corpo` null = falta alguma coisa. Pedido diferente do que está na tela é descartado e lido de novo. */
export function useAutomatico(sim: ReturnType<typeof useSimulacao>, corpo: Record<string, unknown> | null) {
  const chave = corpo ? JSON.stringify(corpo) : "";
  const feita = useRef("");
  const vazio = !sim.estado.r && !sim.estado.lendo && !sim.estado.erro;
  useEffect(() => {
    if (sim.preso) return;
    if (!vazio) { if (chave !== feita.current && !sim.enviado.current) sim.descartar(); return; }
    if (!chave) return;
    const relogio = window.setTimeout(() => { feita.current = chave; sim.simular(JSON.parse(chave)); }, ESPERA.ms);
    return () => window.clearTimeout(relogio);
  }, [chave, vazio, sim.preso]);   // eslint-disable-line react-hooks/exhaustive-deps
}

const TEXTOS: Record<string, string> = {
  obs_principal: "Observação da principal", obs_smurfs: "Observação das smurfs", observacao: "Observação", motivo: "Motivo",
  descricao: "O que aconteceu", prova: "Prova", reportante: "Quem denunciou", partida: "Partida", mensagem: "Mensagem",
  assunto: "Assunto", texto: "Texto", motivo_ban: "Motivo do banimento",
};

export function Simulacao({ estado, falta, prender }: { estado: Estado; falta?: string; prender: (sim: boolean, nadaFeito?: boolean) => void }) {
  const cliente = useCliente();
  return (
    <>
      {falta && <p className="texto-3 pequeno">{falta}</p>}
      {estado.lendo && <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Montando...</p>}
      {estado.erro && <p className="faixa-erro" role="alert">{estado.erro}</p>}
      {estado.r && (
        <div className="punir-pronto" role="group" aria-label="Pedido">
          {estado.r.avisos.map((a) => <p key={a} className="semana-aviso">{a}</p>)}
          {cliente && <ConfirmarPunir key={estado.r.caso} cliente={cliente} r={estado.r} aoEnviar={prender} />}
          <details><summary className="texto-3 pequeno">Textos que serão gravados</summary>
            <dl className="punir-textos">
              {Object.entries(estado.r.textos).filter(([, v]) => v).map(([k, v]) => (
                <div key={k}><dt className="texto-3 pequeno">{TEXTOS[k] ?? k}</dt><dd className="texto-cru">{v}</dd></div>
              ))}
            </dl>
          </details>
        </div>
      )}
    </>
  );
}

/** Enquanto as contas não foram conferidas só existe o botão apagado (nunca envia). */
export function BotaoSimular({ estado, alerta }: { estado: Estado; alerta?: boolean }) {
  if (estado.r) return null;
  const Icone = alerta ? Send : Gavel;          // alerta é aviso, sem punição: azul do app e sem martelo
  return <button type="button" className={alerta ? "botao primario aviso" : "botao primario"} disabled>
    <Icone size={15} aria-hidden="true" />{estado.lendo ? "Conferindo..." : alerta ? "Enviar alerta" : "Aplicar punição"}</button>;
}
