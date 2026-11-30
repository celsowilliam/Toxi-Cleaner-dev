import { useEffect, useMemo, useRef, useState } from "react";
import { LoaderCircle, RefreshCw } from "lucide-react";
import { useCliente } from "../contexto";
import type { ClienteApi } from "../api";
import PassosReais from "./PassosReais";
import { casosPedidos } from "./pedidos";
import Escolha from "./Escolha";
import Presenca from "./Presenca";
import { useLeituraDaChave } from "./dados";
import { DECISOES, QUEM_DECIDE, casoAberto, mensagemCaso, type Caso, type Item } from "./casoAberto";

// Reports > Caso aberto: leitura e simulação ("Decidir" só pergunta ao app o que aconteceria) e, separada embaixo, a ação
// real em dois passos (PassosReais). Devolver RP segue desligado. O caso é o número e os jogadores são letras.

type Api = ReturnType<typeof casoAberto>;

const NAO_LI = "Não consegui ler os jogadores";

export default function TelaCasoAberto() {
  const cliente = useCliente();
  const api = useMemo(() => (cliente ? casoAberto(cliente) : null), [cliente]);
  return (
    <div className="tela-hist">
      <p className="texto-2 pequeno">A simulação não grava nada. A ação real é separada, em dois passos.</p>
      {api && cliente ? <Casos api={api} cliente={cliente} /> : <p className="aviso-fonte" role="status">Abra pelo app para ver os casos.</p>}
    </div>
  );
}

function Lendo() {
  return <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo...</p>;
}

function Erro({ texto }: { texto: string }) {
  return <p className="faixa-erro" role="alert">{texto}</p>;
}

function Casos({ api, cliente }: { api: Api; cliente: ClienteApi }) {
  const [vez, setVez] = useState(0);                       // "Atualizar" lê tudo de novo e fecha o caso aberto
  const [pedido, setPedido] = useState(() => casosPedidos.get(cliente));    // atalho do Limpar Toxi ou da Fila
  useEffect(() => { casosPedidos.delete(cliente); }, [cliente]);
  const [aberto, setAberto] = useState(() => pedido?.caso ?? "");
  const lista = useLeituraDaChave(() => api.casos(), `casos|${vez}`, mensagemCaso);
  const casos = lista.dados?.casos ?? [];
  const semNumero = lista.dados?.semNumero ?? 0;
  // o atalho só abre o caso se o id E o número forem os pedidos (Lei do 186184: nunca outro report)
  const caso = casos.find((c) => c.caso === aberto && (pedido?.caso !== c.caso || pedido.numero === c.numero));
  const sumiu = pedido && aberto === pedido.caso && !caso;
  const atualizar = (
    <div><button className="botao" onClick={() => { setAberto(""); setPedido(undefined); setVez((v) => v + 1); }}>
      <RefreshCw size={14} aria-hidden="true" />Atualizar</button></div>
  );

  if (lista.carregando) return <Lendo />;
  if (lista.erro) return <><Erro texto={lista.erro} />{atualizar}</>;
  const naoAchei = sumiu && <Erro texto={`Não achei o report ${pedido.numero} na revisão manual. Ele pode ter saído da lista: use Atualizar.`} />;
  // o texto que veio no lugar do número não é mostrado: só a contagem
  const foraDaLista = semNumero > 0 && <Erro texto={`${semNumero === 1 ? "1 caso ficou" : `${semNumero} casos ficaram`} fora da lista: não li o número do report. Confira no Clássico.`} />;
  if (!casos.length) {
    return <>{naoAchei}{foraDaLista || <p className="aviso-fonte" role="status">Nenhum caso em revisão manual.</p>}{atualizar}</>;
  }

  return (
    <>
      {atualizar}
      {naoAchei}
      {foraDaLista}
      <div className="lista-detalhe largo">
        <div className="lista pares" role="listbox" aria-label="Casos">
          {casos.map((c) => (
            <button key={c.caso} role="option" aria-selected={c.caso === aberto}
                    className={c.caso === aberto ? "item atual" : "item"} onClick={() => { setPedido(undefined); setAberto(c.caso); }}>
              <span className="item-titulo">Caso {c.numero}</span>
              <span className="item-passo">{c.estado === "ok" ? `Jogadores ${c.letras.join(", ")}` : NAO_LI}</span>
            </button>
          ))}
        </div>
        {/* trocar de caso passa por "Lendo...", que desmonta o formulário: nada passa de um caso para outro */}
        {caso ? <Detalhe api={api} cliente={cliente} pedido={caso} />
          : <article className="detalhe" aria-label="Caso aberto"><p className="texto-3">Escolha um caso.</p></article>}
      </div>
    </>
  );
}

function Detalhe({ api, cliente, pedido }: { api: Api; cliente: ClienteApi; pedido: Caso }) {
  const lido = useLeituraDaChave(() => api.caso(pedido), pedido.caso, mensagemCaso);
  return (
    <article className="detalhe" aria-label="Caso aberto">
      {/* fora da leitura do detalhe: um não espera o outro. key: nada do aviso passa de um caso para outro */}
      <Presenca key={pedido.caso} api={api} caso={pedido} />
      {lido.carregando ? <Lendo />
        : lido.erro || !lido.dados ? <Erro texto={lido.erro ?? "Erro de leitura."} />
        : (
          <>
            <div className="detalhe-topo"><h2>Caso {lido.dados.numero}</h2><span className="selo selo-neutro">Revisão manual</span></div>
            {lido.dados.estado === "ok" ? <Decidir api={api} caso={lido.dados} />
              : <p className="aviso-fonte" role="status">{NAO_LI} deste caso. Não dá para simular: confira no Clássico.</p>}
            {lido.dados.estado === "ok" && <PassosReais cliente={cliente} caso={lido.dados} />}
            <Reais />
          </>
        )}
    </article>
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
        <button className="botao primario" disabled={!decisao || !letras.length || sim.lendo} onClick={simular}>Decidir (simular)</button>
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

function Reais() {
  return (
    <div className="caso-real">
      <div className="caso-decidir">
        <button className="botao" disabled>Devolver RP</button>
        <span className="texto-3">Desligado no app novo. Use o Clássico.</span>
      </div>
    </div>
  );
}
