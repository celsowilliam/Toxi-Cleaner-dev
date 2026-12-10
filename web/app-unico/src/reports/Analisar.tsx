import { useEffect, useRef, useState } from "react";
import { ExternalLink, LoaderCircle, X } from "lucide-react";
import { abrirReport } from "../toxi/limpeza";
import "./responder.css";
import type { ClienteApi } from "../api";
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

export default function Analisar({ cliente, pendente, aoFechar, aoConcluir, aoProximo }: {
  cliente: ClienteApi; pendente: Pendente; aoFechar: () => void; aoConcluir?: () => void; aoProximo?: () => void;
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
        <h3>Report {pendente.numero}</h3>
        {p?.tipo && <span className="resp-tag">{p.tipo}</span>}
        {p?.modo_jogo && <span className="resp-tag">{p.modo_jogo}</span>}
        {p?.partida && <span className="texto-3 pequeno">partida <span className="mono">{p.partida}</span></span>}
        <span className="resp-folga" />
        <button type="button" className="botao" aria-label="Abrir o report no navegador"
                onClick={() => { abrirReport(cliente, pendente.numero).catch(() => setAviso("Não consegui abrir o report.")); }}><ExternalLink size={15} aria-hidden="true" />Abrir no site</button>
        <button type="button" className="botao" aria-label="Fechar" title="Fechar" onClick={aoFechar}><X size={15} aria-hidden="true" /></button>
      </div>
      {aviso && <p className="faixa-erro" role="alert">{aviso}</p>}
      {!!p?.outros_do_dia?.length && <p className="semana-aviso" role="note">Mesmo reportado em outros reports do dia: {p.outros_do_dia.map((n) => `#${n}`).join(", ")}</p>}
      {lido.erro ? <p className="faixa-erro" role="alert">{lido.erro}</p>
        : !p ? <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo o site...</p>
        : p.situacao === "pendente" ? <Responder cliente={cliente} pagina={p} aoConcluir={aoConcluir} aoProximo={aoProximo} leitura={<Leitura p={p} cliente={cliente} aoFalhar={setAviso} />} />
        : (
          <>
            <Leitura p={p} cliente={cliente} aoFalhar={setAviso} />
            <p className="faixa-erro" role="alert">{p.situacao === "resolvido" ? "Já resolvido no site: nada a fazer." : "Não deu para ter certeza de que segue pendente. Confira no site."}</p>
          </>
        )}
    </article>
  );
}

const AVISOS: Record<string, string> = { perigoso: "Link perigoso", suspeito: "Link suspeito", desconhecido: "Site desconhecido" };

function Leitura({ p, cliente, aoFalhar }: { p: Pagina; cliente: ClienteApi; aoFalhar: (t: string) => void }) {
  const pessoa = (papel: string, nick: string, id: string, selo: string, alvo?: boolean) => (
    <div className={alvo ? "resp-pessoa alvo" : "resp-pessoa"}>
      <span className="resp-av" aria-hidden="true">{selo}</span>
      <div><small>{papel}</small><b>{nick || "Nome indisponível"}</b><small>ID <span className="mono">{id || "—"}</span></small></div>
    </div>
  );
  return (
    <>
      <section className="bloco resp-caso" aria-label="Quem, relato e prova">
      <div className="resp-quem">
        {pessoa("Reportante", p.reportante.nick, p.reportante.id, "R")}
        <span className="resp-seta" aria-hidden="true">→</span>
        <div className="resp-reportados">{p.jogadores.map((j) => <div key={j.letra}>{pessoa("Reportado", j.nick, j.id, j.letra, true)}</div>)}</div>
      </div>
      <div className="resp-queixa">
        {p.descricao && <blockquote className="texto-cru">{p.descricao}</blockquote>}
        {/* o endereço vem do report: o app abre pelo índice, no navegador, só no clique */}
        {p.links.length > 0 ? p.links.map((u, i) => (p.classes?.[i] ?? "confiavel") !== "confiavel" ? (
          <p key={`${i}-${u}`} className={p.classes![i] === "desconhecido" ? "texto-2 pequeno texto-cru" : "faixa-erro"}>
            {AVISOS[p.classes![i]]}{p.links.length > 1 ? ` (prova ${i + 1})` : ""}: o app não abre.
            {p.classes![i] === "desconhecido" && <> <span className="mono">{u}</span></>}
          </p>
        ) : (
          <button key={`${i}-${u}`} type="button" className="resp-link" title={u}
                  onClick={() => { cliente.ler("/api/report_vivo/abrir_prova", { caso: p.caso, indice: i }).catch(() => aoFalhar("Não consegui abrir a prova.")); }}>
            {p.links.length > 1 ? `Ver a prova ${i + 1}` : "Ver a prova"}
          </button>
        )) : <p className="texto-2 pequeno texto-cru">Provas: {p.provas || "nenhuma"}</p>}
      </div>
      </section>
    </>
  );
}
