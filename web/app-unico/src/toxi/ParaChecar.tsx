import { useEffect, useRef, useState } from "react";
import type { ClienteApi } from "../api";

// Racismo sem link (10/12): a limpeza deixa passar como válido, sem marcar e sem notificar. Aqui o staff vê esses reports,
// baixa a partida, lê o chat do reportado e marca como checado. Só número do report e da partida; qualquer resposta fora do formato some sem barulho.
type Item = { numero: string; partida: string; reportado: string; checado: boolean; baixada: boolean };
type Msg = { hora: string; texto: string; reportado: boolean };
type Chat = { estado: "lendo" | "erro" } | { estado: "lido"; msgs: Msg[]; todas: boolean };

function valida(r: unknown): Item[] | null {
  if (!r || typeof r !== "object" || !Array.isArray((r as { itens?: unknown }).itens)) return null;
  const itens = (r as { itens: unknown[] }).itens;
  const bom = itens.every((x) => !!x && typeof x === "object"
    && typeof (x as Item).numero === "string" && /^\d{1,12}$/.test((x as Item).numero)
    && typeof (x as Item).partida === "string" && /^(\d{5,12})?$/.test((x as Item).partida)
    && typeof (x as Item).reportado === "string" && /^(\d{1,12})?$/.test((x as Item).reportado)
    && typeof (x as Item).checado === "boolean" && typeof (x as Item).baixada === "boolean");
  return bom ? (itens as Item[]) : null;
}

/** "lido" com as mensagens, "pendente" (ainda não lido ou lendo) ou "erro" (resposta fora do formato ou erro do Replay). */
function validaChat(r: unknown): { estado: "pendente" | "erro" } | { estado: "lido"; msgs: Msg[] } {
  const d = r as { estado?: unknown; mensagens?: unknown } | null;
  if (!d || typeof d !== "object" || typeof d.estado !== "string") return { estado: "erro" };
  if (d.estado === "erro") return { estado: "erro" };
  if (d.estado !== "lido") return { estado: "pendente" };
  if (!Array.isArray(d.mensagens)) return { estado: "erro" };
  const msgs: Msg[] = [];
  for (const m of d.mensagens) {
    const x = m as Msg;
    if (!x || typeof x !== "object" || typeof x.hora !== "string" || typeof x.texto !== "string" || typeof x.reportado !== "boolean") return { estado: "erro" };
    msgs.push({ hora: x.hora, texto: x.texto, reportado: x.reportado });
  }
  return { estado: "lido", msgs };
}

/** Números dos reports de racismo sem link ainda não checados (relê a cada 5 s). Resposta fora do formato = conjunto vazio. */
export function useRacismoSemLink(cliente: ClienteApi): Set<string> {
  const [nums, setNums] = useState<Set<string>>(new Set());
  useEffect(() => {
    let vivo = true;
    const ler = () => cliente.ler("/api/replay/racismo_lista", {}).then((r) => {
      if (vivo) setNums(new Set((valida(r) ?? []).filter((i) => !i.checado).map((i) => i.numero)));
    }, () => { if (vivo) setNums(new Set()); });
    ler();
    const t = setInterval(ler, 5000);
    return () => { vivo = false; clearInterval(t); };
  }, [cliente]);
  return nums;
}

const CHAVE_AUTO = "toxi.racismo_auto";

export default function ParaChecar({ cliente }: { cliente: ClienteApi }) {
  const [itens, setItens] = useState<Item[]>([]);
  const [aviso, setAviso] = useState("");
  // escolha de cada pessoa, guardada neste PC: baixar a demo e tirar as vozes sozinho, ou só no clique (padrão: só no clique)
  const [auto, setAuto] = useState(() => { try { return localStorage.getItem(CHAVE_AUTO) === "1"; } catch { return false; } });
  const [chats, setChats] = useState<Record<string, Chat>>({});
  const pedidos = useRef(new Set<string>());
  const timers = useRef(new Set<ReturnType<typeof setTimeout>>());
  const reler = () => cliente.ler("/api/replay/racismo_lista", {}).then((r) => setItens(valida(r) ?? []), () => setItens([]));
  useEffect(() => {                      // relê a cada 5 s: o robô vai achando casos enquanto a limpeza roda
    reler();
    const t = setInterval(reler, 5000);
    const fim = timers.current;
    return () => { clearInterval(t); fim.forEach(clearTimeout); fim.clear(); };
  }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  const pendentes = itens.filter((i) => !i.checado);

  const baixar = (i: Item) => cliente.ler("/api/replay/racismo_baixar", { numero: i.numero })
    .then(() => setAviso(`Baixando a partida do report ${i.numero} e tirando as vozes.`), () => setAviso(`Não consegui pedir a partida do report ${i.numero}.`)).finally(reler);

  // Chat: se já foi lido, mostra na hora; senão pede a leitura e confere a cada 3 s (até 2 min).
  const verChat = (i: Item, tentativa = 0, pedir = true) => {
    if (!i.partida) return;
    setChats((c) => (c[i.numero]?.estado === "lido" ? c : { ...c, [i.numero]: { estado: "lendo" } }));
    cliente.ler("/api/replay/chat_partida", { partida: i.partida }).then(async (r) => {
      const v = validaChat(r);
      if (v.estado === "lido") { setChats((c) => ({ ...c, [i.numero]: { estado: "lido", msgs: v.msgs, todas: false } })); return; }
      if (v.estado === "erro" || tentativa >= 40) throw new Error("chat");
      if (pedir) await cliente.ler("/api/replay/racismo_chat", { numero: i.numero });
      const t = setTimeout(() => { timers.current.delete(t); verChat(i, tentativa + 1, false); }, 3000);
      timers.current.add(t);
    }).catch(() => setChats((c) => ({ ...c, [i.numero]: { estado: "erro" } })));
  };
  const checar = (i: Item) => cliente.ler("/api/replay/racismo_marcar", { numero: i.numero, checado: true })
    .catch(() => setAviso(`Não consegui marcar o report ${i.numero}.`)).finally(reler);

  useEffect(() => {
    if (!auto) return;
    for (const i of pendentes) {                       // uma vez por report e só os que ainda não foram pedidos
      if (!i.baixada && i.partida && i.reportado && !pedidos.current.has(i.numero)) {
        pedidos.current.add(i.numero);
        cliente.ler("/api/replay/racismo_baixar", { numero: i.numero }).catch(() => { /* o botão continua disponível */ }).finally(reler);
        verChat(i);
      }
    }
  }, [auto, itens]);   // eslint-disable-line react-hooks/exhaustive-deps
  const mudarAuto = () => { const v = !auto; setAuto(v); try { localStorage.setItem(CHAVE_AUTO, v ? "1" : "0"); } catch { /* sem armazenamento: vale só agora */ } };
  if (!pendentes.length) return null;

  return (
    <section className="incertas racismo-checar" role="region" aria-label="Racismo sem link para checar">
      <header>
        <b>🚩 Racismo sem link ({pendentes.length})</b>
        <span>Passaram como válidos, sem marcar nada e sem notificar. Confira à mão.</span>
      </header>
      <button type="button" role="switch" aria-checked={auto} className={auto ? "interruptor ligado" : "interruptor"} onClick={mudarAuto}
              title="Quando ligado, a demo é baixada, as vozes são extraídas e o chat é lido sozinhos para cada report novo">
        <span className="trilho"><span className="bolinha" /></span>
        <span>Baixar demo e vozes sozinho: <b>{auto ? "ligado" : "desligado"}</b></span>
      </button>
      {pendentes.map((i) => {
        const c = chats[i.numero];
        return (
          <article key={i.numero} className="incerta-item">
            <div className="incerta-info"><b>Report {i.numero}</b><span>{i.partida ? `partida ${i.partida}` : "sem partida"}</span>{i.baixada && <span className="selo-ok">partida pedida</span>}</div>
            <div className="incerta-botoes">
              <button type="button" className="botao" disabled={!i.partida || !i.reportado} title="Baixa a partida e transcreve só a voz do reportado" onClick={() => baixar(i)}>{i.baixada ? "Baixar de novo" : "Baixar partida"}</button>
              <button type="button" className="botao" disabled={!i.partida} onClick={() => verChat(i)}>Ver chat</button>
              <button type="button" className="botao suave" onClick={() => checar(i)}>Já chequei</button>
            </div>
            {c?.estado === "lendo" && <p className="texto-2 pequeno" role="status">Lendo o chat…</p>}
            {c?.estado === "erro" && <p className="texto-2 pequeno" role="status">Não consegui ler o chat desta partida.</p>}
            {c?.estado === "lido" && (() => {
              const lista = c.todas ? c.msgs : c.msgs.filter((m) => m.reportado);
              return (
                <div className="racismo-chat" role="region" aria-label={`Chat do report ${i.numero}`}>
                  <div className="racismo-chat-topo">
                    <b>{c.todas ? "Chat todo" : "O que o reportado escreveu"}</b>
                    <button type="button" className="botao suave" onClick={() => setChats((x) => ({ ...x, [i.numero]: { ...c, todas: !c.todas } }))}>
                      {c.todas ? "Só o reportado" : "Ver o chat todo"}
                    </button>
                  </div>
                  {lista.length === 0 ? <p className="texto-2 pequeno">{c.todas ? "Chat vazio." : "O reportado não escreveu nada no chat."}</p> : (
                    <ul>{lista.map((m, k) => <li key={k} className={m.reportado ? "do-reportado" : ""}><span className="mono">{m.hora}</span> {m.texto}</li>)}</ul>
                  )}
                </div>
              );
            })()}
          </article>
        );
      })}
      {aviso && <p className="texto-2" role="status">{aviso}</p>}
    </section>
  );
}
