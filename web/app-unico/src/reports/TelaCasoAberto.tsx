import { useMemo, useRef, useState } from "react";
import { LoaderCircle, RefreshCw } from "lucide-react";
import { useCliente } from "../contexto";
import type { ClienteApi } from "../api";
import PassosReais from "./PassosReais";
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
  const [aberto, setAberto] = useState("");
  const lista = useLeituraDaChave(() => api.casos(), `casos|${vez}`, mensagemCaso);
  const casos = lista.dados ?? [];
  const caso = casos.find((c) => c.caso === aberto);
  const atualizar = (
    <div><button className="botao" onClick={() => { setAberto(""); setVez((v) => v + 1); }}>
      <RefreshCw size={14} aria-hidden="true" />Atualizar</button></div>
  );

  if (lista.carregando) return <Lendo />;
  if (lista.erro) return <><Erro texto={lista.erro} />{atualizar}</>;
  if (!casos.length) return <><p className="aviso-fonte" role="status">Nenhum caso em revisão manual.</p>{atualizar}</>;

  return (
    <>
      {atualizar}
      <div className="lista-detalhe largo">
        <div className="lista pares" role="listbox" aria-label="Casos">
          {casos.map((c) => (
            <button key={c.caso} role="option" aria-selected={c.caso === aberto}
                    className={c.caso === aberto ? "item atual" : "item"} onClick={() => setAberto(c.caso)}>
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
        <label>Decisão
          <select value={decisao} onChange={(e) => { mudar(); setDecisao(e.target.value); }}>
            <option value="" disabled>Escolha</option>
            {DECISOES.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
          </select>
        </label>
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
