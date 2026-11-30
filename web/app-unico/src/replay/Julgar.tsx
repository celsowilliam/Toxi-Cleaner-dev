import { useState } from "react";
import type { Jogador, Partida, Rascunho, Veredito, Vereditos } from "../reports/dados";
import Escolha from "../reports/Escolha";
import { Aviso } from "./Fila";
import { usePedido, type ApiReplay } from "./dados";

// Veredito por partida e fechamento do jogador (E1), como o report do Replay GC. Quem grava é o Replay deste PC.
// O VEREDITO é publicado no quadro do time (a tela avisa antes); o fechamento fica só neste PC. Nada aqui pune nem
// grava na planilha. Depois de salvar a semana é relida; se falhar, o que foi digitado continua na tela.

export const DECISOES_REPLAY = ["Nada", "Alerta", "Cartão 1", "Cartão 2", "Cartão 3", "Cartão 4", "Cartão 5", "Ban"];
export const AVISO_QUADRO = "Salvar publica a decisão e o texto no quadro do time (todos veem).";
const LIMITE_TEXTO = 6000;
const LIMITE_OBS = 20000;

type Alvo = { api: ApiReplay; semana: string; jogador: string; depois: () => void };

/** A decisão já registrada entra na lista mesmo que seja um texto antigo, de fora das opções. */
function opcoes(atual: string): [string, string][] {
  const lista = atual && !DECISOES_REPLAY.includes(atual) ? [...DECISOES_REPLAY, atual] : DECISOES_REPLAY;
  return lista.map((d) => [d, d]);
}
const daLista = (d: string) => DECISOES_REPLAY.find((x) => x.toLowerCase() === d.trim().toLowerCase()) ?? d.trim();

export function FormVeredito({ api, semana, jogador, depois, partida: p, veredito, rascunho }: Alvo & {
  partida: Partida; veredito?: Veredito; rascunho?: Rascunho;
}) {
  const [aberto, setAberto] = useState(false);
  if (!aberto) {
    return <div><button type="button" className="botao" onClick={() => setAberto(true)}>{veredito ? "Mudar veredito" : "Dar veredito"}</button></div>;
  }
  return <Campos api={api} semana={semana} jogador={jogador} depois={depois} partida={p} veredito={veredito} rascunho={rascunho}
                 fechar={() => setAberto(false)} />;
}

function Campos({ api, semana, jogador, depois, partida: p, veredito, rascunho, fechar }: Alvo & {
  partida: Partida; veredito?: Veredito; rascunho?: Rascunho; fechar: () => void;
}) {
  const inicial = daLista(veredito?.decisao || p.decisao || "");
  const [decisao, setDecisao] = useState(inicial);
  const [texto, setTexto] = useState(veredito ? veredito.texto : rascunho?.texto ?? "");
  const [prova, setProva] = useState((veredito ? veredito.provas[0] : rascunho?.provas[0]) ?? "");
  const [removendo, setRemovendo] = useState(false);
  const { ocupado, aviso, pedir } = usePedido();
  const link = prova.trim();
  const problema = !decisao ? "Escolha a decisão. Se não houve punição, use Nada."
    : link && !(/^https:\/\/\S+$/.test(link) && link.length <= 500) ? "A prova precisa ser um link começando com https://"
    : texto.length > LIMITE_TEXTO ? `O texto passou de ${LIMITE_TEXTO} caracteres.` : "";
  const mandar = (corpo: { decisao: string; texto?: string; prova?: string }) =>
    pedir(async () => { await api.mandar("veredito", { semana, jogador, partida: p.id, ...corpo }); depois(); });

  return (
    <fieldset className="julgar" aria-label={`Veredito da partida ${p.id}`}>
      <Escolha rotulo="Decisão" nome={`Decisão da partida ${p.id}`} valor={decisao} opcoes={opcoes(inicial)} aoMudar={setDecisao} />
      <label>Link da prova (opcional)<input className="campo" value={prova} onChange={(e) => setProva(e.target.value)} placeholder="https://" autoComplete="off" /></label>
      <label>O que aconteceu ou o que foi dito
        <textarea className="campo" rows={3} maxLength={LIMITE_TEXTO} value={texto} onChange={(e) => setTexto(e.target.value)} />
      </label>
      <p className="semana-aviso">{AVISO_QUADRO}</p>
      <div className="caso-decidir">
        <button type="button" className="botao primario" disabled={Boolean(problema) || ocupado}
                onClick={() => mandar({ decisao, texto: texto.trim(), ...(link ? { prova: link } : {}) })}>Salvar e publicar no quadro</button>
        <button type="button" className="botao" onClick={fechar}>Cancelar</button>
        {veredito && (removendo
          ? <button type="button" className="botao perigo" disabled={ocupado} onClick={() => mandar({ decisao: "" })}>Confirmar remoção</button>
          : <button type="button" className="botao" onClick={() => setRemovendo(true)}>Remover veredito</button>)}
        {problema && <span className="texto-3 pequeno">{problema}</span>}
      </div>
      <Aviso aviso={aviso} />
    </fieldset>
  );
}

// ------------------------------------------------------------------ fechamento do jogador
type Textos = Pick<Vereditos, "vereditos" | "rascunhos">;

function doJogador(j: Jogador, v: Textos, p: Partida) {
  const meu = v.vereditos.find((x) => x.partida === p.id && x.id_gc === j.id_gc);
  const rascunho = v.rascunhos.find((x) => x.partida === p.id && x.id_gc === j.id_gc);
  return {
    decisao: meu?.decisao || p.decisao || "", texto: meu?.texto || rascunho?.texto || "",
    prova: meu?.provas[0] || rascunho?.provas[0] || "",
  };
}

const quemReportou = (ps: Partida[]) => [...new Set(ps.flatMap((p) => p.reports.map((r) => r.id_reporter)))].join(", ");

/** Texto para colar na planilha: um bloco por partida, "ID (prova): o que foi dito", e no fim quem reportou. */
export function relatorioFinal(j: Jogador, v: Textos, ids: string[]): string {
  const escolhidas = j.partidas.filter((p) => ids.includes(p.id));
  const blocos = escolhidas.map((p) => {
    const d = doJogador(j, v, p);
    const texto = (d.texto || d.decisao).trim().replace(/[.;,:\s]+$/, "");
    return `${p.id}${d.prova ? ` (${d.prova})` : ""}:${texto ? ` ${texto}.` : ""}`;
  });
  return [blocos.join("\n\n"), `Reportado por: ${quemReportou(escolhidas)}`].join("\n\n");
}

/** Observação curta para o perfil, sem links: quem analisa escreve o resumo depois dos dois pontos. */
export function observacaoFinal(j: Jogador, ids: string[]): string {
  const escolhidas = j.partidas.filter((p) => ids.includes(p.id));
  return `Partidas: ${escolhidas.map((p) => p.id).join(", ") || "nenhuma marcada"}: \n\nReportado por: ${quemReportou(escolhidas)}`;
}

export function Fechamento({ api, semana, depois, jogador: j, vereditos }: Omit<Alvo, "jogador"> & { jogador: Jogador; vereditos: Vereditos }) {
  const [aberto, setAberto] = useState(false);
  const [reabrindo, setReabrindo] = useState(false);
  const { ocupado, aviso, pedir } = usePedido();
  const final = vereditos.finais.find((f) => f.id_gc === j.id_gc);
  if (aberto) {
    return <CamposFinais api={api} semana={semana} depois={depois} jogador={j} vereditos={vereditos} fechar={() => setAberto(false)} />;
  }
  return (
    <div className="caso-decidir">
      <button type="button" className="botao" onClick={() => setAberto(true)}>{final ? "Mudar o fechamento" : "Finalizar jogador"}</button>
      {final && (reabrindo
        ? <button type="button" className="botao perigo" disabled={ocupado}
                  onClick={() => pedir(async () => { await api.mandar("final", { semana, jogador: j.id_gc, decisao: "" }); depois(); })}>Confirmar reabertura</button>
        : <button type="button" className="botao" onClick={() => setReabrindo(true)}>Reabrir</button>)}
      <Aviso aviso={aviso} />
    </div>
  );
}

function CamposFinais({ api, semana, depois, jogador: j, vereditos, fechar }: Omit<Alvo, "jogador"> & {
  jogador: Jogador; vereditos: Vereditos; fechar: () => void;
}) {
  const final = vereditos.finais.find((f) => f.id_gc === j.id_gc);
  const [marcadas, setMarcadas] = useState<string[]>(() => final?.partidas ?? j.partidas.filter((p) => {
    const d = doJogador(j, vereditos, p).decisao;
    return d && !/^(nada|sem puni)/i.test(d);
  }).map((p) => p.id));
  const [decisao, setDecisao] = useState(final?.decisao ?? "");     // nova punição final nunca vem escolhida
  const [texto, setTexto] = useState<string | null>(final?.texto || null);    // null: montado das partidas marcadas
  const [obs, setObs] = useState<string | null>(final?.obs || null);
  const { ocupado, aviso, pedir } = usePedido();
  const t = texto ?? relatorioFinal(j, vereditos, marcadas);
  const o = obs ?? observacaoFinal(j, marcadas);
  const problema = !decisao ? "Escolha a punição final."
    : t.length > LIMITE_TEXTO ? `O texto da planilha passou de ${LIMITE_TEXTO} caracteres.`
    : o.length > LIMITE_OBS ? "A observação está longa demais." : "";
  const salvar = () => pedir(async () => {
    await api.mandar("final", { semana, jogador: j.id_gc, decisao, partidas: marcadas, texto: t, obs: o });
    depois();
  });

  return (
    <fieldset className="julgar" aria-label="Fechamento do jogador">
      {j.partidas.map((p) => (
        <label key={p.id} className="marcar">
          <input type="checkbox" checked={marcadas.includes(p.id)}
                 onChange={() => setMarcadas((m) => (m.includes(p.id) ? m.filter((x) => x !== p.id) : [...m, p.id]))} />
          Partida {p.id} · {doJogador(j, vereditos, p).decisao || "Sem veredito"}
        </label>
      ))}
      <Escolha rotulo="Punição final" nome="Punição final" valor={decisao} opcoes={opcoes(final?.decisao ?? "")} aoMudar={setDecisao} />
      <label>Texto para a planilha<textarea className="campo" rows={5} value={t} onChange={(e) => setTexto(e.target.value)} /></label>
      <label>Observação para o perfil<textarea className="campo" rows={4} value={o} onChange={(e) => setObs(e.target.value)} /></label>
      <p className="texto-3 pequeno">O fechamento fica só neste PC: não pune e não grava na planilha.</p>
      <div className="caso-decidir">
        <button type="button" className="botao primario" disabled={Boolean(problema) || ocupado} onClick={salvar}>Salvar fechamento</button>
        <button type="button" className="botao" onClick={fechar}>Cancelar</button>
        {problema && <span className="texto-3 pequeno">{problema}</span>}
      </div>
      <Aviso aviso={aviso} />
    </fieldset>
  );
}
