import { useMemo } from "react";
import { ExternalLink } from "lucide-react";
import { useCliente } from "../contexto";
import { replay, usePedido } from "./dados";
import { Aviso } from "./Fila";

// Abrir o perfil da GC ou a planilha dos reports no navegador padrão do PC. Quem abre é o app, pelo Replay GC: a tela
// não monta endereço nem navega para fora.

function Botao({ rota, corpo, rotulo, nome }: { rota: string; corpo: Record<string, unknown>; rotulo: string; nome?: string }) {
  const cliente = useCliente();
  const api = useMemo(() => (cliente ? replay(cliente) : null), [cliente]);
  const { ocupado, aviso, pedir } = usePedido();
  if (!api) return null;
  return (
    <>
      <button type="button" className="botao" disabled={ocupado} aria-label={nome} onClick={() => pedir(() => api.mandar(rota, corpo))}>
        <ExternalLink size={14} aria-hidden="true" />{rotulo}
      </button>
      <Aviso aviso={aviso} />
    </>
  );
}

export function AbrirPerfil({ jogador, nome }: { jogador: string; nome?: string }) {
  if (!/^\d{1,12}$/.test(jogador)) return null;
  return <Botao rota="abrir_perfil" corpo={{ jogador }} rotulo="Abrir perfil na GC" nome={nome} />;
}

/** Só aparece quando há um link do Drive entre as provas. O endereço não sai daqui: o app o relê no Replay. */
export function AbrirDrive({ semana, jogador, partida, provas }: { semana: string; jogador: string; partida: string; provas: string[] }) {
  if (!provas.some((u) => u.startsWith("https://drive.google.com/"))) return null;
  return <Botao rota="abrir_drive" corpo={{ semana, jogador, partida }} rotulo="Abrir a prova no Drive" />;
}

/** O link que o andamento trouxe: a tela manda só o caso, o app abre o endereço que ele guardou. */
export function AbrirDriveDoCaso({ caso }: { caso: string }) {
  return <Botao rota="abrir_drive" corpo={{ caso }} rotulo="Abrir no Drive" />;
}

export function AbrirPlanilha() {
  return <Botao rota="abrir_planilha" corpo={{}} rotulo="Abrir a planilha" />;
}
