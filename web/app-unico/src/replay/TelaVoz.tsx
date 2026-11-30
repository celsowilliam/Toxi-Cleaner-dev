import { useMemo, useState, type FormEvent } from "react";
import { FolderOpen, Play, RefreshCw } from "lucide-react";
import { ErroApi, type ClienteApi } from "../api";
import { useCliente } from "../contexto";
import { useLeituraDaChave } from "../reports/dados";
import { AbrirPerfil } from "./Abrir";
import ArquivosPc from "./ArquivosPc";
import MarcarProva from "./MarcarProva";
import Previa from "./Previa";
import { mensagemReplay, replay, useFila, usePedido } from "./dados";
import Fila, { Aviso } from "./Fila";
import { vozChat, type ApiVozChat, type Frase } from "./vozchat";

// Replay GC > Voz (E6), como a aba /voz do Replay: a voz de uma partida gerada, os áudios e demos já enviados e os
// arquivos do PC. Quem faz o trabalho é o Replay GC deste PC; a prova fica só neste PC.

export default function TelaVoz() {
  const cliente = useCliente();
  if (!cliente) return <p className="aviso-tela">Abra pelo app para ver as vozes.</p>;
  return <Voz cliente={cliente} />;
}

function Voz({ cliente }: { cliente: ClienteApi }) {
  const api = useMemo(() => vozChat(cliente), [cliente]);
  const motor = useMemo(() => replay(cliente), [cliente]);
  const fila = useFila(motor);
  const [vez, setVez] = useState(0);
  const [item, setItem] = useState("");
  const reler = () => { setVez((v) => v + 1); fila.reler(); };
  return (
    <div className="tela-hist">
      <Fila api={motor} fila={fila} />
      <DaPartida api={api} depois={fila.reler} />
      <ArquivosPc cliente={cliente} aoEnviar={(i) => { setItem(i); reler(); }} />
      <Enviados api={api} vez={vez} item={item} aoEscolher={setItem} reler={reler} depois={fila.reler} />
    </div>
  );
}

const mensagem = (e: unknown) => (e instanceof ErroApi && e.codigo === "nao_existe" ? "Esta partida ainda não foi gerada. Baixe na aba Partida antes."
  : mensagemReplay(e));

function DaPartida({ api, depois }: { api: ApiVozChat; depois: () => void }) {
  const [texto, setTexto] = useState("");
  const [aberta, setAberta] = useState({ id: "", vez: 0 });
  const [jogador, setJogador] = useState("");
  const { ocupado, aviso, pedir } = usePedido(depois);
  const id = texto.trim();
  const abrir = (e: FormEvent) => { e.preventDefault(); if (/^\d{5,12}$/.test(id)) setAberta((a) => ({ id, vez: a.vez + 1 })); };
  return (
    <section className="detalhe fila-replay" aria-label="Voz de uma partida">
      <h3 className="hist-titulo">Voz de uma partida</h3>
      <form className="barra-busca" onSubmit={abrir}>
        <label>Partida<input className="campo mono" inputMode="numeric" value={texto} maxLength={12} placeholder="Número da partida"
                             onChange={(e) => { setTexto(e.target.value); setAberta({ id: "", vez: 0 }); }} /></label>
        <button type="submit" className="botao primario" disabled={!/^\d{5,12}$/.test(id)}>Abrir</button>
        <label>Extrair só de um jogador (ID GC)<input className="campo mono" inputMode="numeric" value={jogador} maxLength={12} onChange={(e) => setJogador(e.target.value)} /></label>
        <button type="button" className="botao" disabled={ocupado || !/^\d{5,12}$/.test(id) || !/^\d{1,12}$/.test(jogador.trim())}
                onClick={() => pedir(() => api.extrair({ partida: id, jogador: jogador.trim() }), "Pedido enviado. Acompanhe na fila.")}>Extrair a voz</button>
      </form>
      <Aviso aviso={aviso} />
      {aberta.id && <Jogadores key={`${aberta.id}|${aberta.vez}`} api={api} partida={aberta.id} depois={depois}
                               reler={() => setAberta((a) => ({ ...a, vez: a.vez + 1 }))} />}
    </section>
  );
}

function Jogadores({ api, partida, depois, reler }: { api: ApiVozChat; partida: string; depois: () => void; reler: () => void }) {
  const lido = useLeituraDaChave(() => api.partida(partida), partida, mensagem);
  const [ref, setRef] = useState("");
  const { ocupado, aviso, pedir } = usePedido(depois);
  if (lido.carregando) return <p className="texto-3">Lendo as vozes...</p>;
  if (lido.erro || !lido.dados) return <p className="faixa-erro" role="alert">{lido.erro}</p>;
  const j = lido.dados.find((x) => x.ref === ref);
  return (
    <>
      <div className="pilulas" role="listbox" aria-label="Jogadores da partida">
        {lido.dados.map((x) => (
          <button key={x.ref} type="button" role="option" aria-selected={x.ref === ref} className={x.ref === ref ? "pilula atual" : "pilula"}
                  onClick={() => setRef(x.ref)}>{x.nome || "Sem nick"} · {x.frases.length}</button>
        ))}
        <button type="button" className="botao" onClick={reler}><RefreshCw size={14} aria-hidden="true" />Ler de novo</button>
      </div>
      {j && (
        <div key={j.ref} className="voz-jogador" role="group" aria-label={`Voz de ${j.nome || "jogador"}`}>
          <p><b>{j.nome || "Sem nick"}</b> {j.id_gc && <span className="texto-3 mono">ID GC {j.id_gc}</span>}</p>
          <div className="caso-decidir">
            {j.tem_audio ? <Ouvir api={api} corpo={{ partida, ref: j.ref }} /> : <span className="texto-3">Sem áudio.</span>}
            <button type="button" className="botao" disabled={ocupado} onClick={() => pedir(() => api.extrair({ partida, ref: j.ref }), "Pedido enviado. Acompanhe na fila.")}>Extrair a voz de novo</button>
            <AbrirPerfil jogador={j.id_gc} />
          </div>
          <Aviso aviso={aviso} />
          <Frases api={api} frases={j.frases} tipo="partida" alvo={partida} corpo={{ partida, ref: j.ref }} nome={j.nome} />
        </div>
      )}
    </>
  );
}

function Enviados({ api, vez, item, aoEscolher, reler, depois }: {
  api: ApiVozChat; vez: number; item: string; aoEscolher: (i: string) => void; reler: () => void; depois: () => void;
}) {
  const lido = useLeituraDaChave(() => api.vozes(), `vozes|${vez}`, mensagem);
  return (
    <section className="detalhe fila-replay" aria-label="Áudios e demos">
      <div className="detalhe-topo">
        <h3 className="hist-titulo">Áudios e demos já enviados</h3>
        <button type="button" className="botao" onClick={reler}><RefreshCw size={14} aria-hidden="true" />Atualizar</button>
      </div>
      {lido.carregando ? <p className="texto-3">Lendo...</p>
        : lido.erro || !lido.dados ? <p className="faixa-erro" role="alert">{lido.erro}</p>
        : lido.dados.length === 0 ? <p className="texto-2">Nenhum áudio ou demo enviado ainda.</p> : (
          <div className="pilulas" role="listbox" aria-label="Enviados">
            {lido.dados.map((v) => (
              <button key={v.item} type="button" role="option" aria-selected={v.item === item} className={v.item === item ? "pilula atual" : "pilula"}
                      onClick={() => aoEscolher(v.item)}>{v.demo ? "Demo" : "Áudio"} · {v.nome || v.partida || "sem nome"} · {v.quando}{v.pronta ? "" : " · em andamento"}</button>
            ))}
          </div>
        )}
      {item && <Item key={`${item}|${vez}`} api={api} item={item} aoEscolher={(i) => { aoEscolher(i); reler(); }} depois={depois} />}
    </section>
  );
}

function Item({ api, item, aoEscolher, depois }: { api: ApiVozChat; item: string; aoEscolher: (i: string) => void; depois: () => void }) {
  const lido = useLeituraDaChave(() => api.item(item), item, mensagem);
  const { ocupado, aviso, pedir } = usePedido(depois);
  if (lido.carregando) return <p className="texto-3">Lendo...</p>;
  if (lido.erro || !lido.dados) return <p className="faixa-erro" role="alert">{lido.erro}</p>;
  const d = lido.dados;
  return (
    <div className="voz-jogador" role="group" aria-label="Item aberto">
      <p><b>{d.nome || "Sem nome"}</b></p>
      {d.demo && d.jogadores ? (
        <ul className="fila-itens" aria-label="Jogadores da demo">
          {d.jogadores.map((j) => (
            <li key={j.ref}>
              <span>{j.nome || "Sem nick"} · {Math.round(j.segundos)} s de fala</span>
              <button type="button" className="botao" disabled={ocupado}
                      onClick={() => pedir(async () => aoEscolher(await api.daDemo(item, j.ref)))}>Criar o áudio</button>
            </li>
          ))}
        </ul>
      ) : (
        <div className="caso-decidir">
          <Ouvir api={api} corpo={{ item }} />
          {d.frases === null && (
            <button type="button" className="botao" disabled={ocupado} onClick={() => pedir(() => api.transcrever(item), "Transcrição pedida. Acompanhe na fila.")}>Transcrever</button>
          )}
        </div>
      )}
      <Aviso aviso={aviso} />
      {d.frases && <Frases api={api} frases={d.frases} tipo="avulsa" alvo={item} corpo={{ item }} />}
      <div className="caso-decidir"><Previa pedido={{ acao: "apagar_voz", item }} rotulo={d.demo ? "Excluir esta demo" : "Excluir este áudio"} /></div>
    </div>
  );
}

function Ouvir({ api, corpo }: { api: ApiVozChat; corpo: Record<string, unknown> }) {
  const [url, setUrl] = useState("");
  const [erro, setErro] = useState("");
  if (url) return <audio controls src={url} preload="none" />;
  return (
    <>
      <button type="button" className="botao" onClick={() => { setErro(""); api.audio(corpo).then(setUrl, () => setErro("Não consegui abrir o áudio.")); }}>
        <Play size={14} aria-hidden="true" />Ouvir
      </button>
      {erro && <span className="ficha-falha">{erro}</span>}
    </>
  );
}

const tempo = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

/** As frases transcritas: marcar e gerar a prova (fica só neste PC). */
function Frases({ api, frases, tipo, alvo, corpo, nome = "" }: {
  api: ApiVozChat; frases: Frase[]; tipo: "partida" | "avulsa"; alvo: string; corpo: Record<string, unknown>; nome?: string;
}) {
  const [marcadas, setMarcadas] = useState<number[]>([]);
  const [prova, setProva] = useState<{ titulo: string; texto: string; faltando: number; erro: string | null } | null>(null);
  const { ocupado, aviso, pedir } = usePedido();
  const junta = tipo === "partida" && typeof corpo.ref === "string" && (
    <MarcarProva api={api} partida={alvo} jogador={corpo.ref} nome={nome} frases={frases.filter((f) => marcadas.includes(f.i))}
                 abrir={(titulo) => <AbrirProva api={api} tipo="partida" alvo={alvo} titulo={titulo} />} />
  );
  if (!frases.length) return <><p className="texto-2">Nenhuma frase transcrita.</p>{junta}</>;
  const marcar = (i: number) => { setProva(null); setMarcadas((m) => (m.includes(i) ? m.filter((x) => x !== i) : [...m, i])); };
  const gerar = () => pedir(async () => {
    setProva(null);
    setProva(await api.prova({ ...corpo, frases: frases.filter((f) => marcadas.includes(f.i)).map((f) => ({ i: f.i, ini: f.ini })) }));
  });
  return (
    <>
      <ul className="frases" aria-label="Frases">
        {frases.map((f) => (
          <li key={f.i}><label className="marcar"><input type="checkbox" checked={marcadas.includes(f.i)} onChange={() => marcar(f.i)} />
            <span className="mono texto-3">{tempo(f.ini)}</span> <span className="texto-cru">{f.texto}</span></label></li>
        ))}
      </ul>
      <div className="caso-decidir">
        <button type="button" className="botao primario" disabled={!marcadas.length || ocupado} onClick={gerar}>Gerar a prova ({marcadas.length})</button>
        <span className="texto-3 pequeno">A prova fica só neste PC.</span>
      </div>
      <Aviso aviso={aviso} />
      {prova && (
        <div role="region" aria-label="Prova">
          {prova.erro ? <p className="faixa-erro" role="alert">{prova.erro}</p> : <p><b>{prova.titulo}</b></p>}
          {prova.faltando > 0 && <p className="semana-aviso">{prova.faltando} {prova.faltando === 1 ? "frase ficou" : "frases ficaram"} sem áudio na prova.</p>}
          <textarea className="campo prova-texto" readOnly rows={3} value={prova.texto} aria-label="Texto da prova" onFocus={(e) => e.target.select()} />
          {!prova.erro && prova.titulo && <AbrirProva api={api} tipo={tipo} alvo={alvo} titulo={prova.titulo} />}
          {!prova.erro && tipo === "partida" && typeof corpo.ref === "string" && (
            <Previa pedido={{ acao: "drive_prova", partida: alvo, ref: corpo.ref }} rotulo="Enviar ao Drive" />
          )}
          {!prova.erro && tipo === "avulsa" && prova.titulo && (
            <Previa pedido={{ acao: "drive_prova_pronta", tipo: "avulsa", ref: alvo, titulo: prova.titulo }} rotulo="Enviar ao Drive" />
          )}
        </div>
      )}
      {junta}
    </>
  );
}

export function AbrirProva({ api, tipo, alvo, titulo }: { api: ApiVozChat; tipo: "partida" | "avulsa" | "chat"; alvo: string; titulo: string }) {
  const { ocupado, aviso, pedir } = usePedido();
  return (
    <>
      <button type="button" className="botao" disabled={ocupado} onClick={() => pedir(() => api.abrirProva(tipo, alvo, titulo))}>
        <FolderOpen size={14} aria-hidden="true" />Abrir a prova
      </button>
      <Aviso aviso={aviso} />
    </>
  );
}
