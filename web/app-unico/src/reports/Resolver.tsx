import { useMemo, useRef, useState } from "react";
import { LoaderCircle, X } from "lucide-react";
import type { ClienteApi } from "../api";
import PassosReais from "./PassosReais";
import Escolha from "./Escolha";
import Presenca from "./Presenca";
import { useLeituraDaChave } from "./dados";
import { DECISOES, QUEM_DECIDE, casoAberto, mensagemCaso, type Caso, type Item } from "./casoAberto";

// Resolver um report em revisão manual, onde ele aparece (Limpar Toxi e Punir > Fila): aviso de presença, simulação
// ("Decidir" só pergunta ao app o que aconteceria) e, separada embaixo, a ação real em dois passos (PassosReais).
// Devolver RP segue desligado. O caso é o número e os jogadores são letras.
// Quem usa monta com key={caso}: nada passa de um report para outro.

type Api = ReturnType<typeof casoAberto>;
export type Pedido = { caso: string; numero: string };

const NAO_LI = "Não consegui ler os jogadores";

function Lendo() {
  return <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo...</p>;
}

function Erro({ texto }: { texto: string }) {
  return <p className="faixa-erro" role="alert">{texto}</p>;
}

export default function Resolver({ cliente, pedido, aoFechar }: { cliente: ClienteApi; pedido: Pedido; aoFechar?: () => void }) {
  const api = useMemo(() => casoAberto(cliente), [cliente]);
  const lista = useLeituraDaChave(() => api.casos(), pedido.caso, mensagemCaso);
  // só abre se o id E o número forem os pedidos (Lei do 186184: nunca outro report)
  const caso = lista.dados?.casos.find((c) => c.caso === pedido.caso && c.numero === pedido.numero);
  return (
    <article className="detalhe resolver" aria-label="Caso aberto">
      <div className="detalhe-topo">
        <h3>Caso {pedido.numero}</h3>
        {aoFechar && (
          <button type="button" className="botao" onClick={aoFechar}><X size={14} aria-hidden="true" />Fechar</button>
        )}
      </div>
      {lista.carregando ? <Lendo />
        : lista.erro ? <Erro texto={lista.erro} />
        : caso ? <Detalhe api={api} cliente={cliente} pedido={caso} />
        : <Erro texto={`Não achei o report ${pedido.numero} na revisão manual. Ele pode ter saído da lista: use Atualizar.`} />}
    </article>
  );
}

function Detalhe({ api, cliente, pedido }: { api: Api; cliente: ClienteApi; pedido: Caso }) {
  const lido = useLeituraDaChave(() => api.caso(pedido), pedido.caso, mensagemCaso);
  return (
    <>
      {/* fora da leitura do detalhe: um não espera o outro */}
      <Presenca api={api} caso={pedido} />
      {lido.carregando ? <Lendo />
        : lido.erro || !lido.dados ? <Erro texto={lido.erro ?? "Erro de leitura."} />
        : (
          <>
            <p className="texto-2 pequeno">A simulação não grava nada. A ação real é separada, em dois passos.</p>
            {lido.dados.estado === "ok" ? <Decidir api={api} caso={lido.dados} />
              : <p className="aviso-fonte" role="status">{NAO_LI} deste caso. Não dá para simular: confira no Clássico.</p>}
            {lido.dados.estado === "ok" && <PassosReais cliente={cliente} caso={lido.dados} />}
            <div className="caso-real">
              <div className="caso-decidir">
                <button type="button" className="botao" disabled>Devolver RP</button>
                <span className="texto-3">Desligado no app novo. Use o Clássico.</span>
              </div>
            </div>
          </>
        )}
    </>
  );
}

type Simulacao = { lendo?: boolean; itens?: Item[]; erro?: string };

function Decidir({ api, caso }: { api: Api; caso: Caso }) {
  const [decisao, setDecisao] = useState("");              // nada vem escolhido: quem decide é o staff
  const [letras, setLetras] = useState<string[]>([]);
  const [sim, setSim] = useState<Simulacao>({});
  const pedidos = useRef(0);                               // mudou a escolha: a resposta que ainda vem é descartada

  const mudar = () => { pedidos.current += 1; setSim({}); };
  const marcar = (letra: string) => {
    mudar();
    setLetras((l) => (l.includes(letra) ? l.filter((x) => x !== letra) : [...l, letra]));
  };
  const simular = () => {
    const n = ++pedidos.current;
    setSim({ lendo: true });
    api.simular(caso, decisao, letras).then(
      (itens) => { if (n === pedidos.current) setSim({ itens }); },
      (e) => { if (n === pedidos.current) setSim({ erro: mensagemCaso(e) }); });
  };

  return (
    <>
      <p className="texto-2 pequeno">{QUEM_DECIDE}</p>
      <fieldset className="caso-decidir">
        <legend className="so-leitor">Simular uma decisão</legend>
        {caso.letras.map((l) => (
          <label key={l}><input type="checkbox" checked={letras.includes(l)} onChange={() => marcar(l)} />Jogador {l}</label>
        ))}
        <Escolha rotulo="Decisão" nome="Decisão" valor={decisao} opcoes={DECISOES}
                 aoMudar={(v) => { mudar(); setDecisao(v); }} />
        <button type="button" className="botao primario" disabled={!decisao || !letras.length || sim.lendo} onClick={simular}>Decidir (simular)</button>
      </fieldset>
      {sim.lendo && <Lendo />}
      {sim.erro && <Erro texto={sim.erro} />}
      {sim.itens && (
        <div role="region" aria-label="Simulação">
          <p><b>Simulação: nada foi gravado.</b></p>
          <table className="tabela">
            <thead><tr><th>Jogador</th><th>Decisão</th><th>Punir</th><th>Devolver RP</th></tr></thead>
            <tbody>
              {sim.itens.map((i) => (
                <tr key={i.letra}><td>{i.letra}</td><td>{i.decidir}</td><td>{i.punir}</td><td>{devolucao(i)}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="texto-3 pequeno">O real reconfere no site o cabeçalho "ANALISANDO REPORT ID {caso.numero}" antes de agir.</p>
    </>
  );
}

function devolucao(i: Item): string {
  if (i.devolver_rp === "Sem decisão") return "Sem decisão: sem sugestão";
  return `${i.devolver_rp}: ${i.recebe_devolucao ? "receberia a devolução" : "não recebe"}`;
}
