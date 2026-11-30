import { useRef, useState } from "react";
import { Eye, Gavel, LoaderCircle } from "lucide-react";
import { mensagemPunir, type Rascunho, type punir } from "./dados";

// "Ver o que vai acontecer": pede o rascunho ao app e mostra conta por conta. Nada é feito: o botão de punir fica desligado
// até a ação real ser ligada. Qualquer campo mudado descarta o que estava na tela.

export const PUNIR_DESLIGADO = "Punir ainda está desligado no app novo: use o Clássico.";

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

const PAPEIS: Record<string, string> = { smurf: "Smurf", principal: "Principal", compartilhou: "Compartilhou", jogador: "Jogador" };
const TEXTOS: Record<string, string> = {
  obs_principal: "Observação da principal", obs_smurfs: "Observação das smurfs", observacao: "Observação", motivo: "Motivo",
  descricao: "O que aconteceu", prova: "Prova", reportante: "Quem denunciou", partida: "Partida", mensagem: "Mensagem",
  assunto: "Assunto", texto: "Texto",
};

export function Simulacao({ estado, falta }: { estado: Estado; falta?: string }) {
  return (
    <>
      {falta && <p className="texto-3 pequeno">{falta}</p>}
      {estado.lendo && <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Montando...</p>}
      {estado.erro && <p className="faixa-erro" role="alert">{estado.erro}</p>}
      {estado.r && (
        <div className="punir-simulacao" role="region" aria-label="O que vai acontecer">
          <p><b>Simulação: nada foi feito.</b></p>
          {estado.r.avisos.map((a) => <p key={a} className="semana-aviso">{a}</p>)}
          <table className="tabela">
            <thead><tr><th>Letra</th><th>Papel</th><th>Conta</th><th>O que acontece</th></tr></thead>
            <tbody>
              {estado.r.contas.map((c) => (
                <tr key={c.letra}><td>{c.letra}</td><td>{PAPEIS[c.papel] ?? c.papel}</td><td className="mono">{c.entrada}</td><td>{c.acao}</td></tr>
              ))}
            </tbody>
          </table>
          <dl className="punir-textos">
            {Object.entries(estado.r.textos).filter(([, v]) => v).map(([k, v]) => (
              <div key={k}><dt className="texto-3 pequeno">{TEXTOS[k] ?? k}</dt><dd className="texto-cru">{v}</dd></div>
            ))}
          </dl>
          <div className="caso-decidir">
            <button type="button" className="botao perigo" disabled><Gavel size={15} aria-hidden="true" />Confirmar e punir</button>
            <span className="texto-2">{PUNIR_DESLIGADO}</span>
          </div>
        </div>
      )}
    </>
  );
}

export function BotaoSimular({ desligado }: { desligado: boolean }) {
  return <button type="submit" className="botao primario" disabled={desligado}><Eye size={15} aria-hidden="true" />Ver o que vai acontecer</button>;
}
