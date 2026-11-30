import { useMemo, useState } from "react";
import { useCliente } from "../contexto";
import type { ClienteApi } from "../api";
import { RespostaEstranha, useLeituraDaChave } from "../reports/dados";
import Previa from "./Previa";
import { mensagemReplay } from "./dados";

// O nome desta pessoa no quadro do time (E6). Lê só quando o staff abre. Gravar publica na pasta compartilhada do Drive:
// primeiro a prévia, depois Preparar e Confirmar.

/** A mesma arrumação do app e do Replay: é com este texto que a prévia é conferida. */
export const arrumar = (t: string) => t.replace(/\s+/g, " ").trim().slice(0, 40);

export default function Quadro() {
  const cliente = useCliente();
  const [aberto, setAberto] = useState(false);
  if (!cliente) return null;
  return (
    <div>
      <button type="button" className="botao" aria-expanded={aberto} onClick={() => setAberto((a) => !a)}>Nome no quadro do time</button>
      {aberto && <Painel cliente={cliente} />}
    </div>
  );
}

type Lido = { nome: string; nick: string; conectado: boolean };

async function lerQuadro(cliente: ClienteApi): Promise<Lido> {
  const r = await cliente.ler<Record<string, unknown>>("/api/replay/quadro", {});
  if (!r || r.ok !== true || typeof r.nome !== "string" || typeof r.nick !== "string" || typeof r.conectado !== "boolean") {
    throw new RespostaEstranha();
  }
  return r as unknown as Lido;
}

function Painel({ cliente }: { cliente: ClienteApi }) {
  const lido = useLeituraDaChave(() => lerQuadro(cliente), "quadro", mensagemReplay);
  if (lido.carregando) return <p className="texto-3">Lendo...</p>;
  if (lido.erro || !lido.dados) return <p className="faixa-erro" role="alert">{lido.erro}</p>;
  return <Formulario atual={lido.dados} />;
}

function Formulario({ atual }: { atual: Lido }) {
  const [nome, setNome] = useState(atual.nome);
  const [nick, setNick] = useState(atual.nick);
  const pedido = useMemo(() => ({ acao: "nome" as const, nome: arrumar(nome), nick: arrumar(nick) }), [nome, nick]);
  return (
    <section className="detalhe fila-replay" aria-label="Quadro do time">
      <p>{atual.nome ? <>Você aparece como <b>{atual.nome} ({atual.nick})</b>.</> : "Você ainda não definiu seu nome: o quadro não anota o que você faz."}
        {!atual.conectado && <span className="texto-3"> A pasta do quadro não está acessível neste PC agora.</span>}</p>
      <div className="barra-busca">
        <label>Seu nome<input className="campo" value={nome} maxLength={40} onChange={(e) => setNome(e.target.value)} /></label>
        <label>Seu nick<input className="campo" value={nick} maxLength={40} onChange={(e) => setNick(e.target.value)} /></label>
      </div>
      {pedido.nome && pedido.nick ? <div className="caso-decidir"><Previa pedido={pedido} rotulo="Publicar meu nome" /></div>
        : <p className="texto-3 pequeno">Preencha o nome e o nick.</p>}
    </section>
  );
}
