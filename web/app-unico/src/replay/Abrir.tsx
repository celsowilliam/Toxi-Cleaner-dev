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

export function AbrirPlanilha() {
  return <Botao rota="abrir_planilha" corpo={{}} rotulo="Abrir a planilha" />;
}
