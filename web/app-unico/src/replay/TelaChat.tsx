import { useEffect, useMemo, useRef, useState } from "react";
import { LoaderCircle } from "lucide-react";
import { AGUARDANDO } from "../AguardandoLogin";
import type { ClienteApi } from "../api";
import { useCliente } from "../contexto";
import { INTERVALO_FILA_MS, mensagemReplay, usePedido } from "./dados";
import { Aviso } from "./Fila";
import Previa from "./Previa";
import { pedeLogin, prepararTudo } from "./preparar";
import { AbrirProva } from "./TelaVoz";
import { vozChat, type ApiVozChat, type Chat } from "./vozchat";

// Replay GC > Chat (E6), como a aba /chat do Replay: o chat e o log de uma partida e a prova das mensagens marcadas.
// "Abrir" já pede a leitura (preparar_tudo, uma vez) e acompanha; sem login, a tela diz "Aguardando login no navegador".

export default function TelaChat({ intervaloMs = INTERVALO_FILA_MS }: { intervaloMs?: number }) {
  const cliente = useCliente();
  if (!cliente) return <p className="aviso-tela">Sem conexão com o app.</p>;
  return <Pagina cliente={cliente} intervaloMs={intervaloMs} />;
}

function Pagina({ cliente, intervaloMs }: { cliente: ClienteApi; intervaloMs: number }) {
  const api = useMemo(() => vozChat(cliente), [cliente]);
  const [texto, setTexto] = useState("");
  const [aberta, setAberta] = useState({ id: "", vez: 0 });
  const id = texto.trim();
  const valida = /^\d{5,12}$/.test(id);
  return (
    <div className="tela-hist">
      <form className="barra-busca" onSubmit={(e) => { e.preventDefault(); if (valida) setAberta((a) => ({ id, vez: a.vez + 1 })); }}>
        <label>Partida<input className="campo mono" inputMode="numeric" value={texto} maxLength={12} placeholder="Número da partida"
                             onChange={(e) => { setTexto(e.target.value); setAberta({ id: "", vez: 0 }); }} /></label>
        <button type="submit" className="botao primario" disabled={!valida}>Abrir</button>
      </form>
      {aberta.id && <Partida key={`${aberta.id}|${aberta.vez}`} cliente={cliente} api={api} partida={aberta.id} intervaloMs={intervaloMs} />}
    </div>
  );
}

function Partida({ cliente, api, partida, intervaloMs }: { cliente: ClienteApi; api: ApiVozChat; partida: string; intervaloMs: number }) {
  const [chat, setChat] = useState<Chat | null>(null);
  const [erro, setErro] = useState("");
  const [vez, setVez] = useState(0);
  const [rodada, setRodada] = useState(0);                   // cada "Tentar de novo" é um pedido novo
  const [pedida, setPedida] = useState(-1);                  // a rodada cujo pedido já voltou
  const relogio = useRef<number>();
  const pedido = useRef<{ rodada: number; promessa: Promise<unknown> }>();
  const { ocupado, aviso, pedir } = usePedido();
  useEffect(() => {
    let vivo = true;
    if (pedido.current?.rodada !== rodada) pedido.current = { rodada, promessa: prepararTudo(cliente, partida, ["chat"], rodada > 0) };
    pedido.current.promessa.then(() => { if (vivo) setPedida(rodada); },
                                 (e) => { if (vivo) setErro(mensagemReplay(e)); });
    return () => { vivo = false; };
  }, [cliente, partida, rodada]);
  useEffect(() => {
    if (pedida !== rodada) return undefined;
    let vivo = true;
    const ler = () => api.chat(partida).then((c) => {
      if (!vivo) return;
      setChat(c); setErro("");
      if (c.estado === "lendo" || c.estado === "nada") relogio.current = window.setTimeout(ler, intervaloMs);
    }, (e) => { if (vivo) { setChat(null); setErro(mensagemReplay(e)); } });
    ler();
    return () => { vivo = false; window.clearTimeout(relogio.current); };
  }, [api, partida, vez, pedida, rodada, intervaloMs]);
  const deNovo = () => { setErro(""); setChat(null); setRodada((r) => r + 1); };
  const lerNaGc = () => pedir(async () => { await api.lerChat(partida); setChat({ estado: "lendo", msg: "" }); setVez((v) => v + 1); });
  const tentar = <div><button type="button" className="botao" onClick={deNovo}>Tentar de novo</button></div>;

  if (erro) return <><p className="faixa-erro" role="alert">{erro}</p>{tentar}</>;
  if (!chat || chat.estado === "lendo" || chat.estado === "nada") {
    const texto = !chat ? "" : pedeLogin(chat.msg) ? AGUARDANDO : chat.msg;
    return <p className="lendo-replay" role="status"><LoaderCircle size={15} className="girando" aria-hidden="true" />{texto || "Lendo o chat..."}</p>;
  }
  if (chat.estado !== "lido") return <><p className="faixa-erro" role="alert">{chat.msg || "Não consegui ler o chat."}</p>{tentar}</>;
  return <Lido api={api} partida={partida} chat={chat} reler={() => setVez((v) => v + 1)} lerNaGc={lerNaGc} ocupado={ocupado} aviso={aviso} />;
}

/** O chat de uma partida já escolhida, para abrir dentro de outra tela. */
export function ChatDaPartida({ cliente, partida }: { cliente: ClienteApi; partida: string }) {
  const api = useMemo(() => vozChat(cliente), [cliente]);
  return <Partida cliente={cliente} api={api} partida={partida} intervaloMs={INTERVALO_FILA_MS} />;
}

type ChatLido = Extract<Chat, { estado: "lido" }>;
type Provas = { nome: string; titulo: string; erro: string | null }[];

function Lido({ api, partida, chat, reler, lerNaGc, ocupado, aviso }: {
  api: ApiVozChat; partida: string; chat: ChatLido; reler: () => void; lerNaGc: () => void; ocupado: boolean;
  aviso: { texto: string; erro: boolean } | null;
}) {
  const [marcadas, setMarcadas] = useState<string[]>([]);         // "i|hora": se o chat mudar, a marca não cola em outra
  const [so, setSo] = useState(false);
  const [provas, setProvas] = useState<Provas | null>(null);
  const gerar = usePedido();
  const chave = (m: { i: number; hora: string }) => `${m.i}|${m.hora}`;
  const escolhidas = chat.mensagens.filter((m) => marcadas.includes(chave(m)));
  const mostrar = so ? chat.mensagens.filter((m) => m.reportado) : chat.mensagens;
  const marcar = (k: string) => { setProvas(null); setMarcadas((x) => (x.includes(k) ? x.filter((y) => y !== k) : [...x, k])); };
  return (
    <section className="detalhe fila-replay" aria-label="Chat da partida">
      <div className="detalhe-topo">
        <h3 className="hist-titulo">Chat da partida {partida} <small className="texto-3">lido em {chat.quando}</small></h3>
        <div className="caso-decidir">
          <label className="marcar"><input type="checkbox" checked={so} onChange={(e) => setSo(e.target.checked)} />Só os reportados</label>
          <button type="button" className="botao" onClick={reler}>Atualizar</button>
          <button type="button" className="botao" disabled={ocupado} onClick={lerNaGc}>Ler de novo no admin</button>
        </div>
      </div>
      <Aviso aviso={aviso} />
      {mostrar.length === 0 ? <p className="texto-2">Nenhuma mensagem.</p> : (
        <ul className="frases" aria-label="Mensagens">
          {mostrar.map((m) => (
            <li key={chave(m)} className={m.reportado ? "reportado" : undefined}>
              <label className="marcar"><input type="checkbox" checked={marcadas.includes(chave(m))} onChange={() => marcar(chave(m))} />
                <span className="mono texto-3">{m.hora}</span> <b>{m.nome}</b>
                {m.time !== null && m.time !== undefined && <span className="texto-3 pequeno">{chat.times[m.time]?.nome}</span>}
                {m.reportado && <span className="selo selo-perigo">Reportado</span>}
                <span className={m.comando ? "texto-3" : "texto-cru"}>{m.texto}</span></label>
            </li>
          ))}
        </ul>
      )}
      <div>
        <button type="button" className="botao primario" disabled={!escolhidas.length || gerar.ocupado}
                onClick={() => gerar.pedir(async () => {
                  setProvas(null);
                  setProvas(await api.provaDoChat(partida, escolhidas.map((m) => ({ i: m.i, hora: m.hora }))));
                })}>Gerar a prova ({escolhidas.length})</button>
      </div>
      <Aviso aviso={gerar.aviso} />
      {provas && (
        <ul className="fila-itens" aria-label="Provas do chat">
          {provas.map((p) => (
            <li key={`${p.nome}|${p.titulo}`}>
              <span>{p.nome}: {p.erro ? <span className="aviso">{p.erro}</span> : p.titulo}</span>
              {!p.erro && p.titulo && <>
                <AbrirProva api={api} tipo="chat" alvo={partida} titulo={p.titulo} />
                <Previa pedido={{ acao: "drive_prova_pronta", tipo: "chat", ref: partida, titulo: p.titulo }} rotulo="Enviar ao Drive" />
              </>}
            </li>
          ))}
        </ul>
      )}
      {chat.log.length > 0 && (
        <details>
          <summary>Log da partida ({chat.log.length})</summary>
          <table className="tabela">
            <thead><tr><th>Hora</th><th>Round</th><th>Tipo</th><th>Jogador</th><th>O que houve</th></tr></thead>
            <tbody>
              {chat.log.map((l, i) => (
                <tr key={i}><td className="mono">{l.hora}</td><td>{l.round}</td><td>{l.tipo}</td><td>{l.nome}</td>
                  <td className="texto-cru">{l.texto}{l.alerta && <span className="selo selo-perigo">{l.alerta}</span>}</td></tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </section>
  );
}
