import { useEffect, useRef, useState } from "react";
import { ExternalLink, Headphones, Link, LoaderCircle, Megaphone, MessageSquare, Play, X } from "lucide-react";
import { abrirReport } from "../toxi/limpeza";
import "./responder.css";
import type { ClienteApi } from "../api";
import { ErroApi } from "../api";
import { mensagemReplay, replay } from "../replay/dados";
import { ChatDaPartida } from "../replay/TelaChat";
import { VozDaPartida } from "../replay/TelaVoz";
import { ListaReportados, NomePerfil } from "./Pessoas";
import Responder from "./Responder";
import { lerAoVivo, mensagemVivo, type Pagina, type Pendente } from "./reportVivo";

// "Analisar" UM report do dia (B4): a leitura ao vivo (só porque o staff clicou) e, com o report pendente, responder ali
// mesmo (Responder): punir ou marcar Inválido/Insuficiente, sempre em dois passos.
// Quem usa monta com key={caso}.

// uma leitura por vez: a rota abre o navegador, e fechar o painel não cancela o que já foi pedido (reabrir o mesmo
// report pega a mesma leitura; outro report espera)
const leituras = new WeakMap<ClienteApi, { caso: string; promessa: Promise<Pagina> }>();
const OUTRA = "Há outro report sendo lido no site. Espere terminar e analise de novo.";

function ler(cliente: ClienteApi, p: Pendente): Promise<Pagina> {
  const atual = leituras.get(cliente);
  if (atual) return atual.caso === p.caso ? atual.promessa : Promise.reject(OUTRA);
  const promessa = lerAoVivo(cliente, p).finally(() => leituras.delete(cliente));
  leituras.set(cliente, { caso: p.caso, promessa });
  return promessa;
}

export default function Analisar({ cliente, pendente, aoFechar, aoConcluir, aoProximo, rotuloConcluir }: {
  cliente: ClienteApi; pendente: Pendente; aoFechar: () => void; aoConcluir?: () => void; aoProximo?: () => void; rotuloConcluir?: string;
}) {
  const [lido, setLido] = useState<{ pagina?: Pagina; erro?: string }>({});
  useEffect(() => {
    let vivo = true;
    ler(cliente, pendente).then((pagina) => { if (vivo) setLido({ pagina }); },
                                (e) => { if (vivo) setLido({ erro: e === OUTRA ? OUTRA : mensagemVivo(e) }); });
    return () => { vivo = false; };
  }, [cliente, pendente.caso]);   // eslint-disable-line react-hooks/exhaustive-deps
  const [aviso, setAviso] = useState("");
  const [nomes, setNomes] = useState<Record<string, string>>({});
  // aberto do guardado pode vir sem nome: pede depois, a tela não espera
  useEffect(() => {
    const pg = lido.pagina;
    if (!pg || ![pg.reportante, ...pg.jogadores].some((j) => j.id && !j.nick)) return;
    let vivo = true;
    cliente.ler<{ nomes?: Record<string, string> }>("/api/report_vivo/nomes", { caso: pg.caso })
      .then((r) => { if (vivo && r?.nomes) setNomes(r.nomes); }, () => {});
    return () => { vivo = false; };
  }, [cliente, lido.pagina]);
  const nomeado = <T extends { id: string; nick: string }>(j: T): T => ({ ...j, nick: j.nick || (typeof nomes[j.id] === "string" ? nomes[j.id] : "") });
  const p = lido.pagina && { ...lido.pagina, reportante: nomeado(lido.pagina.reportante), jogadores: lido.pagina.jogadores.map(nomeado) };
  const visto = useRef(false);
  return (
    <article className="detalhe resolver" aria-label="Análise do report" ref={(el) => { if (el && p && !visto.current) { visto.current = true; el.scrollIntoView?.({ block: "start" }); } }}>
      <div className="detalhe-topo resp-topo">
        <h3 aria-label={`Report ${pendente.numero}`}>#{pendente.numero}</h3>
        {p?.tipo && <span className="resp-tag">{p.tipo}</span>}
        {p?.modo_jogo && <span className="resp-tag">{p.modo_jogo}</span>}
        <span className="resp-folga" />
        <button type="button" className="botao" aria-label="Abrir o report no navegador"
                onClick={() => { abrirReport(cliente, pendente.numero).catch(() => setAviso("Não consegui abrir o report.")); }}><ExternalLink size={15} aria-hidden="true" />Abrir no site</button>
        <button type="button" className="botao" aria-label="Fechar" title="Fechar" onClick={aoFechar}><X size={15} aria-hidden="true" /></button>
      </div>
      {aviso && <p className="faixa-erro" role="alert">{aviso}</p>}
      {!!p?.outros_do_dia?.length && <p className="semana-aviso" role="note">Mesmo reportado em outros reports do dia: {p.outros_do_dia.map((n) => `#${n}`).join(", ")}</p>}
      {lido.erro ? <p className="faixa-erro" role="alert">{lido.erro}</p>
        : !p ? <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo o site...</p>
        : p.situacao === "pendente" ? <Responder cliente={cliente} pagina={p} aoConcluir={aoConcluir} aoProximo={aoProximo} rotuloConcluir={rotuloConcluir} leitura={<Leitura p={p} cliente={cliente} aoFalhar={setAviso} />} />
        : (
          <>
            <Leitura p={p} cliente={cliente} aoFalhar={setAviso} />
            <ListaReportados cliente={cliente} jogadores={p.jogadores} />
            <p className="faixa-erro" role="alert">{p.situacao === "resolvido" ? "Já resolvido no site: nada a fazer." : "Não deu para ter certeza de que segue pendente. Confira no site."}</p>
          </>
        )}
    </article>
  );
}

const AVISOS: Record<string, string> = { perigoso: "Link perigoso", suspeito: "Link suspeito", desconhecido: "Site desconhecido" };

function Leitura({ p, cliente, aoFalhar }: { p: Pagina; cliente: ClienteApi; aoFalhar: (t: string) => void }) {
  const [vendo, setVendo] = useState<"" | "chat" | "voz">("");      // chat e voz abrem aqui embaixo, sem trocar de tela
  const temPartida = /^[1-9]\d{4,11}$/.test(p.partida);
  const verPartida = () => {
    aoFalhar("");
    replay(cliente).mandar("abrir_replay", { partida: p.partida }).catch((e) => aoFalhar(e instanceof ErroApi && ["replay_recusou", "nao_existe"].includes(e.codigo)
      ? "O replay desta partida ainda não foi gerado neste PC. Baixe a demo primeiro." : mensagemReplay(e)));
  };
  const confiavel = (i: number) => (p.classes?.[i] ?? "confiavel") === "confiavel";
  return (
    <>
      <div className="rp-barra" role="group" aria-label="Ver o caso">
        <button type="button" className="botao principal" disabled={!temPartida} onClick={verPartida}><Play size={15} aria-hidden="true" />Ver partida <span className="mono">{p.partida}</span></button>
        <button type="button" className="botao" disabled={!temPartida} aria-expanded={vendo === "chat"} onClick={() => setVendo((v) => (v === "chat" ? "" : "chat"))}><MessageSquare size={15} aria-hidden="true" />Chat da partida</button>
        <button type="button" className="botao" disabled={!temPartida} aria-expanded={vendo === "voz"} onClick={() => setVendo((v) => (v === "voz" ? "" : "voz"))}><Headphones size={15} aria-hidden="true" />Voz</button>
        {/* o endereço vem do report: o app abre pelo índice, no navegador, só no clique */}
        {p.links.map((u, i) => confiavel(i) && (
          <button key={`${i}-${u}`} type="button" className="botao" title={u}
                  onClick={() => { cliente.ler("/api/report_vivo/abrir_prova", { caso: p.caso, indice: i }).catch(() => aoFalhar("Não consegui abrir a prova.")); }}>
            <Link size={15} aria-hidden="true" />{p.links.length > 1 ? `Prova ${i + 1} do report` : "Prova do report"}
          </button>
        ))}
      </div>
      {vendo && <div className="rp-vendo" key={vendo}>{vendo === "chat" ? <ChatDaPartida cliente={cliente} partida={p.partida} /> : <VozDaPartida cliente={cliente} partida={p.partida} />}</div>}
      <section className="rp-reportante" aria-label="Reportante e relato">
        <div className="rp-reportante-topo">
          <span className="rp-av" aria-hidden="true"><Megaphone size={17} /></span>
          <div className="rp-quem"><small className="rp-papel">Reportante</small><NomePerfil cliente={cliente} nome={p.reportante.nick || "Nome indisponível"} id={p.reportante.id} /></div>
          <small>ID <span className="mono">{p.reportante.id || "—"}</span></small>
          <small className="rp-fez">fez este report</small>
        </div>
        {p.descricao && <blockquote className="texto-cru">{p.descricao}</blockquote>}
      </section>
      {p.links.map((u, i) => !confiavel(i) && (
        <p key={`${i}-${u}`} className={p.classes![i] === "desconhecido" ? "texto-2 pequeno texto-cru" : "faixa-erro"}>
          {AVISOS[p.classes![i]]}{p.links.length > 1 ? ` (prova ${i + 1})` : ""}: o app não abre.
          {p.classes![i] === "desconhecido" && <> <span className="mono">{u}</span></>}
        </p>
      ))}
      {p.links.length === 0 && <p className="texto-2 pequeno texto-cru">Provas: {p.provas || "nenhuma"}</p>}
    </>
  );
}
