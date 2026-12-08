import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Gavel, LoaderCircle, Send } from "lucide-react";
import { useCliente } from "../contexto";
import ConfirmarPunir from "./ConfirmarPunir";
import { mensagemPunir, type Rascunho, type punir } from "./dados";

// "Aplicar punição": um clique abre a janela de confirmação (avisos, textos e as contas conferidas ao vivo) e o
// "Confirmar e punir" grava (ConfirmarPunir). Qualquer campo mudado descarta o que estava na tela.

type Estado = { lendo?: boolean; r?: Rascunho; erro?: string };

export function useSimulacao(api: ReturnType<typeof punir>) {
  const [estado, setEstado] = useState<Estado>({});
  const vez = useRef(0);
  const descartar = () => { vez.current += 1; setEstado({}); };
  const simular = (corpo: Record<string, unknown>) => {
    const n = ++vez.current;
    setEstado({ lendo: true });
    api.rascunho(corpo).then((r) => { if (n === vez.current) setEstado({ r }); },
                             (e) => { if (n === vez.current) setEstado({ erro: mensagemPunir(e) }); });
  };
  return { estado, descartar, simular };
}

const TEXTOS: Record<string, string> = {
  obs_principal: "Observação da principal", obs_smurfs: "Observação das smurfs", observacao: "Observação", motivo: "Motivo",
  descricao: "O que aconteceu", prova: "Prova", reportante: "Quem denunciou", partida: "Partida", mensagem: "Mensagem",
  assunto: "Assunto", texto: "Texto", motivo_ban: "Motivo do banimento",
};

export function Simulacao({ estado, falta, fechar }: { estado: Estado; falta?: string; fechar: () => void }) {
  const titulo = estado.r?.modalidade === "alerta" ? "Confirmar envio do alerta" : "Confirmar punição";
  const cliente = useCliente();
  const botaoFechar = useRef<HTMLButtonElement>(null);
  const [enviando, setEnviando] = useState(false);
  useEffect(() => {                                    // no envio a janela não solta: sem Fechar, Esc nem Tab para o fundo
    if (!enviando) return;
    const prender = (e: KeyboardEvent) => { if (e.key === "Tab") e.preventDefault(); };
    document.addEventListener("keydown", prender, true);
    return () => document.removeEventListener("keydown", prender, true);
  }, [enviando]);
  useEffect(() => { botaoFechar.current?.focus(); }, [estado.r]);   // o foco nunca começa no botão que pune
  return (
    <>
      {falta && <p className="texto-3 pequeno">{falta}</p>}
      {estado.lendo && <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Montando...</p>}
      {estado.erro && <p className="faixa-erro" role="alert">{estado.erro}</p>}
      {estado.r && createPortal(
        <div className="punir-fundo" onKeyDown={(e) => { if (e.key === "Escape" && !enviando) fechar(); }}>
        <div className="punir-simulacao punir-janela" role="dialog" aria-modal="true" aria-label={titulo}>
          <div className="punir-linha"><b>{titulo}</b>
            <button ref={botaoFechar} type="button" className="botao" disabled={enviando} onClick={fechar}>Fechar</button></div>
          {estado.r.avisos.map((a) => <p key={a} className="semana-aviso">{a}</p>)}
          <dl className="punir-textos">
            {Object.entries(estado.r.textos).filter(([, v]) => v).map(([k, v]) => (
              <div key={k}><dt className="texto-3 pequeno">{TEXTOS[k] ?? k}</dt><dd className="texto-cru">{v}</dd></div>
            ))}
          </dl>
          {cliente && <ConfirmarPunir key={estado.r.caso} cliente={cliente} r={estado.r} aoEnviar={setEnviando} />}
        </div>
        </div>, document.body)}
    </>
  );
}

export function BotaoSimular({ desligado, alerta }: { desligado: boolean; alerta?: boolean }) {
  const Icone = alerta ? Send : Gavel;          // alerta é aviso, sem punição: azul do app e sem martelo
  return <button type="submit" className={alerta ? "botao primario aviso" : "botao primario"} disabled={desligado}><Icone size={15} aria-hidden="true" />{alerta ? "Enviar alerta" : "Aplicar punição"}</button>;
}
