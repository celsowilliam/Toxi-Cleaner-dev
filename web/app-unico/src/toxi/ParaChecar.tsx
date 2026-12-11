import { useEffect, useRef, useState } from "react";
import type { ClienteApi } from "../api";

// Racismo sem link (10/12): a limpeza deixa passar como válido, sem marcar e sem notificar. Aqui o staff vê esses reports,
// baixa a partida e marca como checado. Só número do report e da partida; qualquer resposta fora do formato some sem barulho.
type Item = { numero: string; partida: string; reportado: string; checado: boolean; baixada: boolean };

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

export default function ParaChecar({ cliente }: { cliente: ClienteApi }) {
  const [itens, setItens] = useState<Item[]>([]);
  const [aviso, setAviso] = useState("");
  // escolha de cada pessoa, guardada neste PC: baixar sozinho as partidas novas, ou só quando clicar (padrão: só no clique)
  const [auto, setAuto] = useState(() => { try { return localStorage.getItem("toxi.racismo_auto") === "1"; } catch { return false; } });
  const pedidos = useRef(new Set<string>());
  const reler = () => cliente.ler("/api/replay/racismo_lista", {}).then((r) => setItens(valida(r) ?? []), () => setItens([]));
  useEffect(() => {                      // relê a cada 5 s: o robô vai achando casos enquanto a limpeza roda
    reler();
    const t = setInterval(reler, 5000);
    return () => clearInterval(t);
  }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  const pendentes = itens.filter((i) => !i.checado);
  useEffect(() => {
    if (!auto) return;
    for (const i of pendentes) {                       // uma vez por report e só os que ainda não foram pedidos
      if (!i.baixada && i.partida && i.reportado && !pedidos.current.has(i.numero)) {
        pedidos.current.add(i.numero);
        cliente.ler("/api/replay/racismo_baixar", { numero: i.numero }).catch(() => { /* o botão continua disponível */ }).finally(reler);
      }
    }
  }, [auto, itens]);   // eslint-disable-line react-hooks/exhaustive-deps
  const mudarAuto = (v: boolean) => { setAuto(v); try { localStorage.setItem("toxi.racismo_auto", v ? "1" : "0"); } catch { /* sem armazenamento: vale só agora */ } };
  if (!pendentes.length) return null;

  const baixar = (i: Item) => cliente.ler("/api/replay/racismo_baixar", { numero: i.numero })
    .then(() => setAviso(`Baixando a partida do report ${i.numero}.`), () => setAviso(`Não consegui pedir a partida do report ${i.numero}.`)).finally(reler);
  const chat = (i: Item) => cliente.ler("/api/replay/racismo_chat", { numero: i.numero })
    .then(() => setAviso(`Lendo o chat da partida do report ${i.numero}.`), () => setAviso(`Não consegui pedir o chat do report ${i.numero}.`));
  const checar = (i: Item) => cliente.ler("/api/replay/racismo_marcar", { numero: i.numero, checado: true })
    .catch(() => setAviso(`Não consegui marcar o report ${i.numero}.`)).finally(reler);

  return (
    <section className="incertas racismo-checar" role="region" aria-label="Racismo sem link para checar">
      <header><b>🚩 RACISMO SEM LINK — conferir à mão ({pendentes.length})</b>
        <span>Passaram como válidos, sem marcar nada e sem notificar. Baixe a partida e confira à mão.</span>
        <label className="marcar"><input type="checkbox" checked={auto} onChange={(e) => mudarAuto(e.target.checked)} />
          Baixar as partidas novas sozinho (cada pessoa escolhe; desligado por padrão)</label></header>
      {pendentes.map((i) => (
        <article key={i.numero} className="incerta-item">
          <div className="incerta-info"><b>Report {i.numero}</b><span>{i.partida ? `partida ${i.partida}` : "sem partida"}</span>{i.baixada && <span>partida pedida</span>}</div>
          <div className="incerta-botoes">
            <button type="button" className="botao" disabled={!i.partida || !i.reportado} title="Baixa a partida e transcreve só a voz do reportado" onClick={() => baixar(i)}>{i.baixada ? "Baixar de novo" : "Baixar partida"}</button>
            <button type="button" className="botao" disabled={!i.partida} onClick={() => chat(i)}>Ler chat</button>
            <button type="button" className="botao suave" onClick={() => checar(i)}>Já chequei</button>
          </div>
        </article>
      ))}
      {aviso && <p className="texto-2" role="status">{aviso}</p>}
    </section>
  );
}
