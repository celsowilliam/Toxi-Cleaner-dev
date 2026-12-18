import { Motivos } from "../Motivos";
import { useId, useRef, useState, type ReactNode } from "react";
import { LoaderCircle } from "lucide-react";
import type { ClienteApi } from "../api";
import type { Caso } from "./casoAberto";
import Escolha from "./Escolha";
import BotaoGravar from "../BotaoGravar";
import { useLeituraDaChave } from "./dados";
import { mensagemPunir, punir } from "../punir/dados";
import { ROTULO_BAN, SelecaoMotivoBan, motivoBan } from "../punir/MotivoBan";
import {
  ALERTAS, DENUNCIANTE, DESLIGADA, LIMITE_DADO, MOTIVOS, PUNICOES, RESULTADOS, confere, confirmar, erroAoPreparar,
  faltaPreparar, montarCorpo, preparar, type Conta, type Dados, type Desfecho, type Preparado,
} from "./acaoReal";

// Ação real em dois passos (passo 8c). Sem atalho nem formulário: só os dois botões pedem algo.
// Nick e ID da GC aparecem só na conferência, e somem quando o preparado é descartado.

// casos que não podem ser oferecidos de novo (enviado, incerto ou gravado). Só em memória: dura enquanto o app estiver
// aberto, e vale ao trocar de caso, de aba ou no "Atualizar".
const travas = new WeakMap<ClienteApi, Map<string, Desfecho>>();
/** A mesma trava vale para punir e para gravar só o Resultado: o caso é o report. */
export function travasDe(cliente: ClienteApi): Map<string, Desfecho> {
  let minhas = travas.get(cliente);
  if (!minhas) travas.set(cliente, (minhas = new Map()));
  return minhas;
}
export const ENVIADA: Desfecho = { texto: "Aplicando no site. Não feche o app: o resultado aparece aqui quando terminar.", erro: false, trava: true };
const OPCOES_LETRA: readonly (readonly [string, string])[] = [["", "Fora"], ...PUNICOES];
const VAZIOS: Dados = { motivo_id: "", prova: "", descricao: "", staff: "", alerta: "", avisar_denunciante: "", motivo_ban: "" };

export default function PassosReais({ cliente, caso }: { cliente: ClienteApi; caso: Caso }) {
  const [resultado, setResultado] = useState("");
  const [porLetra, setPorLetra] = useState<Record<string, string>>({});
  const [dados, setDados] = useState<Dados>(VAZIOS);
  const [preparando, setPreparando] = useState(false);
  const [preparado, setPreparado] = useState<Preparado | null>(null);
  const [desfecho, setDesfecho] = useState<Desfecho | null>(null);
  const vez = useRef(0);                                   // mudou um campo: o que foi (ou está sendo) preparado não vale
  const enviou = useRef(false);
  const idFalta = useId();
  const comBan = !resultado && caso.letras.some((l) => porLetra[l] === "ban");
  // a lista só é lida quando alguém escolhe Ban
  const lidos = useLeituraDaChave(() => punir(cliente).catalogo(), comBan ? "motivos_ban" : null, mensagemPunir);
  const cat = comBan ? lidos.dados : undefined;
  const escolhas = caso.letras.map((l) => porLetra[l]).filter(Boolean);
  const soBan = !resultado && escolhas.length > 0 && escolhas.every((v) => v === "ban");
  const ban = comBan ? motivoBan(cat, "toxicidade", dados.motivo_ban) : "";

  const minhas = travasDe(cliente);
  const trava = minhas.get(caso.caso);

  if (desfecho?.desligada) return <Secao><p className="texto-2" role="status">{DESLIGADA}</p></Secao>;
  if (trava) return <Secao><p className={trava.erro ? "faixa-erro" : "texto-2"} role={trava.erro ? "alert" : "status"}>{trava.texto}</p></Secao>;

  const descartar = () => {
    vez.current += 1;
    setPreparando(false); setPreparado(null); setDesfecho(null);
  };
  const campo = (nome: keyof Dados) => ({
    value: dados[nome],
    onChange: (e: { target: { value: string } }) => { descartar(); setDados((d) => ({ ...d, [nome]: e.target.value })); },
  });
  const comMotivo = { ...dados, motivo_ban: ban, ...(soBan ? { motivo_id: "" } : {}) };
  const corpo = montarCorpo(caso, resultado, porLetra, comMotivo);
  const falta = faltaPreparar(caso, resultado, porLetra, comMotivo);

  const pedir = () => {
    if (!corpo) return;
    descartar();
    const n = vez.current;
    setPreparando(true);
    preparar(cliente, caso, corpo).then(
      (p) => { if (n === vez.current) { enviou.current = false; setPreparando(false); setPreparado(p); } },
      (e) => { if (n === vez.current) { setPreparando(false); setDesfecho(erroAoPreparar(e)); } });
  };

  const gravar = () => {
    const p = preparado;
    if (!p?.token || enviou.current) return;
    if (minhas.has(caso.caso)) { setPreparado(null); return; }   // o mesmo report já foi enviado por outro passo da tela
    if (minhas.has(caso.caso)) { setPreparado(null); return; }   // o mesmo report aberto em outro lugar já foi enviado
    enviou.current = true;                                 // um clique só, mesmo antes do próximo desenho
    minhas.set(caso.caso, ENVIADA);
    setPreparado(null);
    confirmar(cliente, { ...p, token: p.token }).then((d) => {
      if (d.trava) minhas.set(caso.caso, d); else minhas.delete(caso.caso);
      setDesfecho({ ...d });
    });
  };

  return (
    <Secao>
      <div className="caso-decidir">
        <label>Report
          <select value={resultado} onChange={(e) => {
            descartar(); setResultado(e.target.value);
            setDados((d) => ({ ...d, avisar_denunciante: "" }));           // o aviso só acompanha punição
          }}>
            <option value="">Punir por letra</option>
            {RESULTADOS.map(([v, t]) => <option key={v} value={v}>{t} (não pune)</option>)}
          </select>
        </label>
      </div>
      {!resultado && caso.letras.map((l) => (
        <Escolha key={l} rotulo={`Jogador ${l}`} nome={`Ação do jogador ${l}`} valor={porLetra[l] ?? ""} opcoes={OPCOES_LETRA}
                 aoMudar={(v) => { descartar(); setPorLetra((p) => ({ ...p, [l]: v })); }} />
      ))}
      <div className="caso-decidir">
        {!soBan && <Motivos rotulo="Motivo" valor={String(campo("motivo_id").value ?? "")} opcoes={MOTIVOS}
                            aoMudar={(v) => campo("motivo_id").onChange({ target: { value: v } } as never)} />}
        <label>Prova<input className="caso-campo largo" maxLength={LIMITE_DADO} placeholder="https://..." autoComplete="off" {...campo("prova")} /></label>
        <label>Descrição<input className="caso-campo largo" maxLength={LIMITE_DADO} autoComplete="off" {...campo("descricao")} /></label>
        <label>Staff<input className="caso-campo" maxLength={LIMITE_DADO} autoComplete="off" {...campo("staff")} /></label>
        <label>Tipo de alerta
          <select {...campo("alerta")}>
            <option value="">Padrão do motivo</option>
            {ALERTAS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
          </select>
        </label>
        {comBan && (cat ? <SelecaoMotivoBan cat={cat} valor={ban}
                                             aoMudar={(v) => { descartar(); setDados((d) => ({ ...d, motivo_ban: v })); }} />
          : lidos.erro ? <span className="faixa-erro" role="alert">{lidos.erro}</span>
          : <span className="texto-3">Lendo os motivos de banimento...</span>)}
        {!resultado && (
          <label>
            <input type="checkbox" checked={dados.avisar_denunciante === "sim"} onChange={(e) => {
              const v = e.target.checked ? "sim" as const : "" as const;
              descartar(); setDados((d) => ({ ...d, avisar_denunciante: v }));
            }} />
            Avisar o denunciante
          </label>
        )}
        <button type="button" className="botao" disabled={!corpo || preparando} onClick={pedir}
                aria-describedby={falta.length ? idFalta : undefined}>Preparar</button>
        {falta.length > 0 && <span id={idFalta} className="texto-2">Falta: {falta.join(", ")}.</span>}
      </div>
      {preparando && <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo o site...</p>}
      {desfecho && <p className="faixa-erro" role="alert">{desfecho.texto}</p>}
      {preparado && (
        <div role="region" aria-label="Conferência">
          <Conferencia p={preparado} />
          {preparado.token === null
            ? <p className="faixa-erro" role="alert">Bloqueado: o site não bate com o report salvo. Nada a confirmar.</p>
            : (
              <div className="caso-decidir">
                <BotaoGravar key={preparado.token} texto={textoDoBotao(preparado)} aoClicar={gravar} />
              </div>
            )}
        </div>
      )}
    </Secao>
  );
}

function Secao({ children }: { children: ReactNode }) {
  return (
    <section className="caso-real caso-acao" aria-label="Ação real">
      <h3 className="hist-titulo">Ação real</h3>
      {children}
    </section>
  );
}

const rotulo = (lista: readonly (readonly [string, string])[], v: string) => lista.find(([x]) => x === v)?.[1] ?? v;

function Quem({ c, semNick = "Nick não lido" }: { c: Conta; semNick?: string }) {
  return <>{c.nick || semNick} <span className="mono">{c.id ? `ID ${c.id}` : "ID não lido"}</span></>;
}

/** O que o clique vai fazer, com o nick (ou o ID) de quem está na página ao vivo. */
export function textoDoBotao({ resumo, corpo }: { resumo: Preparado["resumo"]; corpo: { decisao: string | Record<string, string> } }): string {
  const d = corpo.decisao;
  if (typeof d === "string") return `Gravar ${rotulo(RESULTADOS, d)} no report ${resumo.numero}`;
  const partes = resumo.letras.filter((l) => l.letra !== DENUNCIANTE && d[l.letra])
    .map((l) => `${l.pagina?.nick || `ID ${l.pagina?.id ?? ""}`}: ${rotulo(PUNICOES, d[l.letra])}`);
  return `Gravar ${partes.join(", ")}`;
}

export function Conferencia({ p, semDados }: { p: Preparado; semDados?: boolean }) {
  const { resumo, corpo } = p;
  const d = resumo.dados;
  const decisao = (l: string) => l === DENUNCIANTE ? "Avisar" : typeof corpo.decisao === "string" ? rotulo(RESULTADOS, corpo.decisao) : rotulo(PUNICOES, corpo.decisao[l]);
  const outroNumero = resumo.numero_na_pagina !== resumo.numero;
  return (
    <>
      {p.recente && <p className="semana-aviso" role="note">{p.recente}</p>}
      <p className={outroNumero ? "faixa-erro" : "texto-2"}>
        Report salvo {resumo.numero} · página ao vivo {resumo.numero_na_pagina || "(não consegui ler o número)"}
      </p>
      <table className="tabela">
        <thead><tr><th>Letra</th><th>Decisão</th><th>Report salvo</th><th>Página ao vivo</th><th>Confere</th></tr></thead>
        <tbody>
          {resumo.letras.map((l) => (
            <tr key={l.letra}>
              <td>{l.letra === DENUNCIANTE ? "Denunciante" : l.letra}</td><td>{decisao(l.letra)}</td><td><Quem c={l.salvo} semNick={l.letra === DENUNCIANTE ? "Nick não salvo" : undefined} /></td><td><Quem c={l.pagina} /></td>
              <td>{confere(l) ? "Sim" : <span className="selo selo-perigo">Diferente</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {!semDados && <p className="texto-2 pequeno texto-cru">
        Motivo: {d.motivo_id ? rotulo(MOTIVOS, d.motivo_id) : "nenhum"} · Prova: {d.prova || "nenhuma"} · Descrição: {d.descricao || "Toxicidade (padrão)"}
        {d.motivo_ban ? ` · ${ROTULO_BAN}: ${d.motivo_ban}` : ""}
        {" · "}Staff: {d.staff}{typeof corpo.decisao !== "string" && Object.values(corpo.decisao).includes("alerta")
          ? ` · Alerta: ${d.alerta ? rotulo(ALERTAS, d.alerta) : "padrão do motivo"}` : ""}
      </p>}
    </>
  );
}
