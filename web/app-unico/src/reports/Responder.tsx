import Demos from "../punir/Demos";
import { TextoLongo } from "../TextoLongo";
import { Motivos } from "../Motivos";
import "../ficha.css";
import { ListaReportados, NomePerfil } from "./Pessoas";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Ban, Check, ChevronRight, CircleHelp, Square, SquareCheck, X } from "lucide-react";
import { LoaderCircle } from "lucide-react";
import type { ClienteApi } from "../api";
import { mensagemPunir, punir } from "../punir/dados";
import { SelecaoMotivoBan, motivoBan } from "../punir/MotivoBan";
import { nomeStaff } from "../toxi/limpeza";
import {
  ALERTAS, DENUNCIANTE, DESLIGADA, LIMITE_DADO, MOTIVOS, PUNICOES, RESULTADOS, confirmar, erroAoPreparar, preparar,
  type Corpo, type Desfecho, type Preparado,
} from "./acaoReal";
import { RespostaEstranha, useLeituraDaChave } from "./dados";
import { Conferencia, ENVIADA, travasDe } from "./PassosReais";
import BotaoGravar from "../BotaoGravar";
import TelaPunir from "../punir/TelaPunir";
import { devolverDaPartida, lerPartidaAntes } from "../toxi/rp";
import { CartaoFinal, cartoes, type CartaoDoReport } from "./cartaoFinal";
import { prepararResultado, type CorpoResultado, type Pagina, type PreparadoResultado } from "./reportVivo";

// Responder o report dentro do app: à esquerda quem, o relato e a ficha de cada reportado (a punição fica nela e só vale
// depois de "Concluir <jogador>"); à direita encerrar sem punir, o resumo e UM Concluir. Concluir só PREPARA: o app relê o site, mostra a conferência e só grava com a
// confirmação.

const OPCOES = [["nada", "Nada"], ...PUNICOES] as const;
type Jogador = { acao: string; motivo: string; alerta: string; prova: string; descricao: string };
const NOVO: Jogador = { acao: "", motivo: "", alerta: "", prova: "", descricao: "" };
const cartao = (a: string) => /^[1-5]$/.test(a);
const comProva = (a: string) => cartao(a) || a === "ban";
const rotuloAcao = (a: string) => OPCOES.find(([v]) => v === a)?.[1] ?? "Sem decisão";

// rascunho de cada report: fica na memória enquanto o app está aberto (nunca a conferência: essa se pede de novo)
type Rascunho = { jogadores: Record<string, Jogador>; validados: Record<string, boolean>; resultado: "" | "punir" | CorpoResultado["decisao"]; obs: string; avisar: boolean; motivoDoBan: string; contas: string };
const rascunhos = new WeakMap<ClienteApi, Map<string, Rascunho>>();
const doCliente = (c: ClienteApi) => rascunhos.get(c) ?? rascunhos.set(c, new Map()).get(c)!;

type Pronto = { tipo: "punir"; p: Preparado } | { tipo: "resultado"; p: PreparadoResultado };

export default function Responder({ cliente, pagina, leitura, aoConcluir, aoProximo, rotuloConcluir = "Concluir" }: {
  cliente: ClienteApi; pagina: Pagina; leitura: ReactNode; aoConcluir?: () => void; aoProximo?: () => void; rotuloConcluir?: string;
}) {
  const letras = pagina.jogadores.map((j) => j.letra);
  const seguro = pagina.links.find((_, i) => !["perigoso", "suspeito"].includes(pagina.classes?.[i] ?? "")) ?? "";
  const novo = (): Jogador => ({ ...NOVO, prova: seguro });     // já vem com o link do report, editável
  // 186184: o rascunho só volta se as contas lidas são as mesmas de quando foi escrito
  const contas = pagina.jogadores.map((j) => j.id).join();
  const [antes] = useState(() => { const r = doCliente(cliente).get(pagina.caso); return r?.contas === contas ? r : undefined; });
  const [jogadores, setJogadores] = useState<Record<string, Jogador>>(
    () => antes?.jogadores ?? Object.fromEntries(letras.map((l) => [l, novo()])));
  const [validados, setValidados] = useState<Record<string, boolean>>(antes?.validados ?? {});   // o staff clicou em "Concluir <jogador>"
  const [resultado, setResultado] = useState<"" | "punir" | CorpoResultado["decisao"]>(antes?.resultado ?? "");
  const semPunicao = resultado === "punir" ? "" : resultado;
  const [obs, setObs] = useState(antes?.obs ?? "");
  const [avisar, setAvisar] = useState(antes?.avisar ?? false);
  const [outro, setOutro] = useState(false);
  const [aberta, setAberta] = useState("");            // a ficha à vista: abre ao clicar no jogador, uma por vez
  const [devolver, setDevolver] = useState(false);
  const [rpTexto, setRpTexto] = useState<{ ok: boolean; texto: string } | null>(null);
  const [resumoFinal, setResumoFinal] = useState<CartaoDoReport | null>(cartoes.get(pagina.caso) ?? null);
  const [staff, setStaff] = useState("");
  const [semNome, setSemNome] = useState(false);   // só então o campo aparece
  const [motivoDoBan, setMotivoDoBan] = useState(antes?.motivoDoBan ?? "");
  useEffect(() => { doCliente(cliente).set(pagina.caso, { jogadores, validados, resultado, obs, avisar, motivoDoBan, contas }); },
            [cliente, pagina.caso, jogadores, validados, resultado, obs, avisar, motivoDoBan, contas]);
  const [preparando, setPreparando] = useState(false);
  const [pronto, setPronto] = useState<Pronto | null>(null);
  const [desfecho, setDesfecho] = useState<Desfecho | null>(null);
  const vez = useRef(0);
  const enviou = useRef(false);
  // assina com o nome salvo na equipe; sem ele o staff escreve
  useEffect(() => {
    let vivo = true;
    nomeStaff(cliente).then((n) => { if (!vivo) return; if (n) setStaff(n); else setSemNome(true); });
    return () => { vivo = false; };
  }, [cliente]);

  const punidos = letras.filter((l) => jogadores[l].acao && jogadores[l].acao !== "nada");
  const punindo = punidos.length > 0;
  const invalido = !punindo && semPunicao === "invalido";
  const podeAvisar = punindo || invalido;
  const comBan = punidos.some((l) => jogadores[l].acao === "ban");
  const lidos = useLeituraDaChave(() => punir(cliente).catalogo(), "catalogo", mensagemPunir);
  const duracao = (v: string) => (v === "ban" ? "permanente" : /\((.*)\)/.exec(lidos.dados?.niveis.find((n) => n.valor === v)?.rotulo ?? "")?.[1] ?? "");
  const ban = comBan ? motivoBan(lidos.dados, "toxicidade", motivoDoBan) : "";

  const minhas = travasDe(cliente);
  const trava = minhas.get(pagina.caso);
  if (desfecho?.desligada) return <>{leitura}<ListaReportados cliente={cliente} jogadores={pagina.jogadores} /><p className="texto-2" role="status">{DESLIGADA}</p></>;
  if (trava) return <>{leitura}<ListaReportados cliente={cliente} jogadores={pagina.jogadores} /><p className={trava.erro ? "faixa-erro" : "texto-2"} role={trava.erro ? "alert" : "status"}>{trava.texto}</p>{resumoFinal && <CartaoFinal c={resumoFinal} aoProximo={aoProximo} />}{rpTexto && <p className={rpTexto.ok ? "texto-2" : "faixa-erro"} role={rpTexto.ok ? "status" : "alert"}>{rpTexto.texto}</p>}</>;

  const descartar = () => { vez.current += 1; setPreparando(false); setPronto(null); setDesfecho(null); };
  const mudar = (l: string, novo: Partial<Jogador>) => {
    descartar();
    if (novo.acao && novo.acao !== "nada") { setResultado("punir"); setObs(""); }
    setJogadores((x) => ({ ...x, [l]: { ...x[l], ...novo } }));
    setValidados((x) => ({ ...x, [l]: false }));           // mudou: precisa concluir de novo
  };
  const prova = (j: Jogador) => j.prova.trim();
  const falhas = (j: Jogador): string => {
    if (!j.acao) return "Escolha a punição (ou Nada)";
    if (cartao(j.acao) && !j.motivo) return "Escolha o motivo da punição";
    if (comProva(j.acao) && !prova(j)) return "Cole o link da prova";
    if (comProva(j.acao) && !prova(j).split(/\s+/).every((u) => /^https?:\/\/\S+$/.test(u))) return "A prova só aceita links http:// ou https://";
    if (comProva(j.acao) && !j.descricao) return "Escreva a descrição (pode ser só um espaço)";
    return "";
  };
  const primeiroBan = punidos.find((l) => jogadores[l].acao === "ban");
  const faltaDe = (l: string) => falhas(jogadores[l]) || (l === primeiroBan && !ban ? "Escolha o motivo do banimento" : "");
  const validar = (l: string) => { if (faltaDe(l)) return; descartar(); setValidados((x) => ({ ...x, [l]: true })); setAberta(letras.find((o) => o !== l && !validados[o]) ?? ""); };
  const marcarResultado = (v: CorpoResultado["decisao"]) => {
    descartar(); setResultado(v); setAberta("");
    if (punindo) { setJogadores(Object.fromEntries(letras.map((l) => [l, novo()]))); setValidados({}); }    // uma coisa ou outra, nunca as duas
  };
  const nome = (l: string) => pagina.jogadores.find((x) => x.letra === l)!.nick || `Jogador ${l}`;
  const prontos = letras.filter((l) => validados[l] && !faltaDe(l));
  const falta = (() => {
    if (semPunicao && !punindo) return "";
    const faltam = letras.filter((l) => !prontos.includes(l));
    if (faltam.length) return `Falta concluir: ${faltam.map(nome).join(" e ")}.`;
    return punindo ? "" : "Ninguém foi punido: escolha Inválido ou Insuficiente.";
  })() || (staff.trim() ? "" : semNome ? "Escreva o seu nome (Staff)" : "Lendo o seu nome...");

  const pedir = () => {
    if (falta) return;
    descartar();
    const n = vez.current;
    const falhou = (e: unknown) => { if (n === vez.current) { setPreparando(false); setDesfecho(erroAoPreparar(e)); } };
    // um clique só (Celso, 10/12): se o site bate com o report salvo (há token), o Concluir já grava; senão mostra o bloqueio
    const feito = (novo: Pronto) => {
      if (n !== vez.current) return;
      enviou.current = false; setPreparando(false);
      if (novo.p.token) gravarPronto(novo.p); else setPronto(novo);
    };
    setPreparando(true);
    if (!punindo) {
      const corpo: CorpoResultado = { tipo: "toxi.resultado", caso: pagina.caso, decisao: semPunicao as CorpoResultado["decisao"],
        letras, dados: { staff: staff.trim(), obs: obs.trim(), ...(avisaInvalido ? { notificar: "sim" as const } : {}) } };
      prepararResultado(cliente, pagina, corpo).then((p) => feito({ tipo: "resultado", p }), falhou);
      return;
    }
    const de = (l: string) => jogadores[l];
    const porLetra = Object.fromEntries(punidos.map((l) => [l, {
      motivo_id: cartao(de(l).acao) ? de(l).motivo : "", prova: comProva(de(l).acao) ? prova(de(l)) : "",
      descricao: comProva(de(l).acao) ? de(l).descricao.trim() : "", alerta: de(l).acao === "alerta" ? de(l).alerta : "",
    }]));
    const primeiro = (c: "motivo_id" | "prova" | "descricao") => Object.values(porLetra).map((x) => x[c]).find(Boolean) ?? "";
    const corpo: Corpo = {
      tipo: "toxi.punir", caso: pagina.caso, letras: punidos, decisao: Object.fromEntries(punidos.map((l) => [l, de(l).acao])),
      dados: { motivo_id: primeiro("motivo_id"), prova: primeiro("prova"), descricao: primeiro("descricao"), staff: staff.trim(), alerta: "",
        avisar_denunciante: avisar && pagina.reportante.id ? "sim" : "", motivo_ban: ban, por_letra: JSON.stringify(porLetra) },
    };
    preparar(cliente, { caso: pagina.caso, numero: pagina.numero, estado: "ok", letras }, corpo)
      .then((p) => {
        // 186184: o número e as contas da conferência têm de ser os que estavam na tela quando o staff decidiu
        if (p.resumo.numero !== pagina.numero
            || p.resumo.letras.some((x) => x.salvo.id !== (x.letra === DENUNCIANTE ? pagina.reportante.id   // a linha "R" é o reportante
              : pagina.jogadores.find((j) => j.letra === x.letra)?.id))) throw new RespostaEstranha();
        feito({ tipo: "punir", p });
      }).catch(falhou);
  };

  const gravar = () => gravarPronto(pronto?.p);

  function gravarPronto(x: { corpo: Corpo | CorpoResultado; token: string | null } | undefined) {
    if (!x?.token || enviou.current) return;
    if (minhas.has(pagina.caso)) { setPronto(null); return; }     // o mesmo report já foi enviado de outro lugar
    enviou.current = true;                                        // um clique só
    minhas.set(pagina.caso, ENVIADA);
    setPronto(null);
    // reportados punidos nunca recebem os pontos; sem punição, nenhum reportado recebe
    let pontos: { ok: boolean; texto: string } | null = null;
    const semPontos = (punindo ? punidos : pagina.jogadores.map((j) => j.letra))
      .map((l) => pagina.jogadores.find((j) => j.letra === l)?.id).filter((id): id is string => !!id);
    confirmar(cliente, { corpo: x.corpo, token: x.token }).then(async (d) => {
      if (d.trava) minhas.set(pagina.caso, d); else minhas.delete(pagina.caso);
      setDesfecho({ ...d });
      if (d.trava && !d.erro) {
        if (devolver) {
          setRpTexto({ ok: true, texto: "Devolvendo os pontos da partida..." });
          pontos = await devolverDaPartida(cliente, pagina.partida, semPontos, pagina.reportante.id);
          setRpTexto(null);
        }
        const feito: CartaoDoReport = {
          reportante: avisaReportante ? "Reportante notificado" : "Reportante não notificado",
          reportados: pagina.jogadores.map((j) => ({
            nome: j.nick || `Jogador ${j.letra}`,
            texto: punindo ? rotuloAcao(jogadores[j.letra]?.acao || "nada") : (RESULTADOS.find(([v]) => v === semPunicao)?.[1] ?? "Sem decisão"),
          })),
          pontos: devolver ? pontos : { ok: true, texto: "Pontos: não pedi para devolver." },
        };
        cartoes.set(pagina.caso, feito);
        setResumoFinal(feito);
        if (!pontos || pontos.ok) aoConcluir?.();   // o report já foi gravado; com erro nos pontos o staff fica vendo o card
      }
    });
  }

  const avisaInvalido = avisar && invalido && !!pagina.reportante.id;
  const avisaReportante = avisaInvalido || (avisar && punindo && !!pagina.reportante.id);
  const sufixoRp = devolver ? " Ao concluir, os pontos da partida são devolvidos (menos aos reportados punidos)." : "";
  const resumo = falta ? falta
    : punindo ? `${punidos.map((l) => `${nome(l)} recebe ${rotuloAcao(jogadores[l].acao)}`).join(". ")}.${avisar && pagina.reportante.id ? " O reportante é notificado (denúncia bem-sucedida)." : ""}${sufixoRp}`
    : `O report é marcado como ${RESULTADOS.find(([v]) => v === semPunicao)?.[1]}.${avisaInvalido ? " O reportante é notificado (report inválido)." : ""}${sufixoRp}`;
  const decisaoDe = (l: string) => `${rotuloAcao(jogadores[l].acao)}${cartao(jogadores[l].acao) && duracao(jogadores[l].acao) ? ` · ${duracao(jogadores[l].acao)}` : ""}`;
  return (
    <section className="responder resp-grade" aria-label="Responder o report">
      <div className="resp-esquerda rp-caixa">
        {leitura}
        <h4 className="rp-titulo">{letras.length > 1 ? <>Jogadores reportados <span className="resp-tag">{letras.length}</span></> : "Jogador reportado"}</h4>
        {pagina.jogadores.map(({ letra: l, id }) => {
          const j = jogadores[l];
          const ok = prontos.includes(l);
          const vista = aberta === l;
          return (
            <div key={l} className={`rp-jogador${ok ? ` validado g-${j.acao}` : ""}`} role="group" aria-label={`Reportado ${l}`}>
              <div className="rp-topo" onClick={() => setAberta(vista ? "" : l)}>
                <span className="rp-av" aria-hidden="true">{nome(l)[0].toUpperCase()}</span>
                <div className="rp-quem"><NomePerfil cliente={cliente} nome={nome(l)} id={id} /><small>ID <span className="mono">{id}</span></small></div>
                {/* o clique sobe para o topo do cartão, que abre e fecha */}
                <button type="button" className="rp-abrir" aria-expanded={vista} aria-label={`${vista ? "Fechar" : "Abrir"} a ficha de ${nome(l)}`}>
                  <span className={ok ? "rp-selo posto" : j.acao ? "rp-selo rascunho" : "rp-selo"}>
                    {ok ? <><Check size={13} aria-hidden="true" />{decisaoDe(l)} · confirmado</> : j.acao ? `${decisaoDe(l)} · falta concluir` : "abrir ficha"}</span>
                  <ChevronRight size={15} className="rp-seta" aria-hidden="true" />
                </button>
              </div>
              <div className={vista ? "ficha-corpo aberta" : "ficha-corpo"}><div>
                <fieldset className="rp-campos" disabled={ok}>
                  <div className="rp-dupla">
                    <div className="rp-fixo"><span>Quem denunciou</span><b>{pagina.reportante.nick || "Nome indisponível"}</b></div>
                    <div className="rp-fixo"><span>Partida</span><b className="mono">{pagina.partida || "—"}</b></div>
                  </div>
                  <h4 className="rp-titulo">Punição de {nome(l)}</h4>
                  <div className="rp-niveis" role="radiogroup" aria-label={`Punição do jogador ${l}`}>
                    {OPCOES.map(([v, t]) => (
                      <label key={v}><input type="radio" name={`${pagina.caso}-${l}`} value={v} aria-label={t} checked={j.acao === v}
                                            onChange={() => mudar(l, { acao: v })} /><span aria-hidden="true">{t}{cartao(v) && <small>{duracao(v)}</small>}</span></label>
                    ))}
                  </div>
                  {j.acao && j.acao !== "nada" && (
                    <div className="rp-extra" key={comProva(j.acao) ? "prova" : "alerta"}>
                      {j.acao === "alerta" && (
                        <Motivos rotulo="Tipo de alerta (mensagem enviada ao jogador)" valor={j.alerta} vazio="Alerta padrão" buscar="Buscar alerta..."
                                 opcoes={[...ALERTAS].sort((a, b) => Number(b[0] === "padrao") - Number(a[0] === "padrao"))} aoMudar={(v) => mudar(l, { alerta: v })} />
                      )}
                      {cartao(j.acao) && <Motivos rotulo="Motivo da punição" valor={j.motivo} opcoes={MOTIVOS} aoMudar={(v) => mudar(l, { motivo: v })} />}
                      {l === primeiroBan && (lidos.dados ? <SelecaoMotivoBan cat={lidos.dados} valor={ban} aoMudar={(v) => { mudar(l, {}); setMotivoDoBan(v); setValidados((x) => ({ ...x, ...Object.fromEntries(punidos.filter((o) => jogadores[o].acao === "ban").map((o) => [o, false])) })); }} semDetalhe />
                        : lidos.erro ? <p className="faixa-erro" role="alert">{lidos.erro}</p> : <p className="texto-3">Lendo os motivos de banimento...</p>)}
                      {comProva(j.acao) && <>
                        <label className="punir-campo"><span>Link da prova</span>
                          <input className="campo" value={j.prova} maxLength={500} autoComplete="off" placeholder="Cole o link da prova" onChange={(e) => mudar(l, { prova: e.target.value })} /></label>
                        <label className="punir-campo"><span>O que foi falado</span>
                          <TextoLongo className="campo" rows={2} value={j.descricao} maxLength={1000} placeholder="Cole ou escreva a frase, ou o que o jogador fez" onChange={(e) => mudar(l, { descricao: e.target.value })} /></label>
                      </>}
                    </div>
                  )}
                </fieldset>
                <div className="rp-pe">
                  {ok ? <>
                    <span className="rp-ok"><Check size={14} aria-hidden="true" />Validado para {nome(l)}</span>
                    <button type="button" className="botao" aria-label={`Reabrir ${nome(l)}`} onClick={() => mudar(l, {})}>Reabrir</button>
                  </> : <>
                    <span className="texto-2 pequeno">{faltaDe(l) || "Confira e conclua para validar."}</span>
                    <button type="button" className="botao primario" disabled={!!faltaDe(l)} onClick={() => validar(l)}>Concluir {nome(l)}</button>
                  </>}
                </div>
              </div></div>
            </div>
          );
        })}
        {!outro && <button type="button" className="botao resp-outro" aria-expanded={false} onClick={() => setOutro(true)}>+ Adicionar jogador</button>}
        {outro && (
          <section className="bloco jogador-extra" aria-label="Outro reportado">
            <div className="jogador-extra-topo">
              <p className="texto-3 pequeno">Punição à parte: não entra no resultado deste report.</p>
              <button type="button" className="botao icone" aria-label="Remover este jogador" title="Remover este jogador"
                      onClick={() => setOutro(false)}><X size={15} aria-hidden="true" /></button>
            </div>
            <TelaPunir aba="toxicidade" inicial={{ reportante: pagina.reportante.id, partida: pagina.partida, prova: seguro }} />
          </section>
        )}
      </div>

      <aside className="bloco resp-direita" aria-label="Resultado do report">
        <h4 className="rp-titulo">Sua decisão</h4>
        <div className="rp-progresso">
          <p><b>{prontos.length}</b> de {letras.length} {letras.length > 1 ? "jogadores validados" : "jogador validado"}</p>
          <div className="rp-trilho" aria-hidden="true"><i style={{ width: `${(prontos.length / letras.length) * 100}%` }} /></div>
        </div>
        <span className="texto-2 pequeno">Ou encerre sem punir:</span>
        <div className="rp-semPunir" role="radiogroup" aria-label="Resultado">
          {RESULTADOS.map(([v, t]) => {
            const Icone = v === "invalido" ? Ban : CircleHelp;
            return (
            <label key={v}><input type="radio" name={`${pagina.caso}-resultado`} value={v} aria-label={t} checked={resultado === v}
                                  onChange={() => marcarResultado(v as CorpoResultado["decisao"])} /><span aria-hidden="true"><Icone size={15} />{t}</span></label>
            );
          })}
        </div>
        {semPunicao && (
          <label className="punir-campo"><span>Motivo (opcional)</span>
            <input className="campo" value={obs} maxLength={300} autoComplete="off" onChange={(e) => { descartar(); setObs(e.target.value); }} /></label>
        )}
        <div className="rp-opcoes">
          <button type="button" className="rp-opcao" aria-label="Notificar reportante" aria-pressed={avisaReportante}
                  disabled={!podeAvisar || !pagina.reportante.id}
                  title={punindo ? "Envia 'Denúncia bem-sucedida' ao reportante, junto da punição" : invalido ? "Avisa o reportante de que o report foi inválido" : "Só com punição ou Inválido"}
                  onClick={() => { descartar(); setAvisar((x) => !x); }}>{avisaReportante ? <SquareCheck size={16} aria-hidden="true" /> : <Square size={16} aria-hidden="true" />}Notificar o reportante</button>
          <button type="button" className="rp-opcao" aria-pressed={devolver} disabled={!/^\d{1,12}$/.test(pagina.partida)}
                  title="Ao concluir, devolve os pontos de quem perdeu na partida (menos os reportados punidos)"
                  onClick={() => { if (!devolver) lerPartidaAntes(cliente, pagina.partida); setDevolver((x) => !x); }}>{devolver ? <SquareCheck size={16} aria-hidden="true" /> : <Square size={16} aria-hidden="true" />}Devolver pontos</button>
        </div>
        {semNome && (
          <label className="punir-campo"><span>Staff</span>
            <input className="campo" value={staff} maxLength={LIMITE_DADO} autoComplete="off" onChange={(e) => { descartar(); setStaff(e.target.value); }} /></label>
        )}
        <p className="texto-2 pequeno resp-resumo">{resumo}</p>
        <button type="button" className="botao primario resp-concluir" disabled={!!falta || preparando} onClick={pedir}>{rotuloConcluir}</button>
      {preparando && <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo o site...</p>}
      {desfecho && <p className="faixa-erro" role="alert">{desfecho.texto}</p>}
      {desfecho && !desfecho.erro && comBan && <Demos cliente={cliente} />}
      {pronto && (
        <div role="region" aria-label="Conferência">
          {pronto.tipo === "punir" ? <>
            <Conferencia p={pronto.p} semDados />
            <ul className="texto-2 pequeno texto-cru">
              {pronto.p.corpo.letras.map((l) => {
                const decisao = (pronto.p.corpo.decisao as Record<string, string>)[l];
                const v = JSON.parse(pronto.p.corpo.dados.por_letra!)[l] as Record<string, string>;   // o que vai de fato
                return <li key={l}>Jogador {l}: {rotuloAcao(decisao)}{v.motivo_id ? ` · ${MOTIVOS.find(([m]) => m === v.motivo_id)?.[1]}` : ""}
                  {v.prova ? ` · ${v.prova} · ${v.descricao || "Toxicidade (padrão)"}` : ""}
                  {decisao === "alerta" ? ` · ${ALERTAS.find(([a]) => a === (v.alerta || "padrao"))?.[1]}` : ""}</li>;
              })}
              {pronto.p.corpo.dados.motivo_ban && <li>Motivo do banimento: {pronto.p.corpo.dados.motivo_ban}</li>}
              {pronto.p.corpo.dados.avisar_denunciante && <li>O reportante será notificado.</li>}
            </ul>
          </> : <>
            <p className="texto-2">Report {pronto.p.resumo.numero} · gravar <b>{pronto.p.resumo.resultado}</b></p>
            {pronto.p.resumo.comentario && <p className="texto-cru texto-2">{pronto.p.resumo.comentario}</p>}
            {pronto.p.resumo.notificar && <p className="semana-aviso">O jogador será notificado (Notificar report inválido) antes de salvar.</p>}
            <p className="texto-3 pequeno">{pronto.p.resumo.letras.map((x) => `${x.letra}: ${x.nick || "nick não lido"} (ID ${x.id})`).join(" · ")}</p>
          </>}
          {pronto.p.token === null
            ? <p className="faixa-erro" role="alert">Bloqueado: o site não bate com o report salvo. Nada a confirmar.</p>
            : (
              <div className="caso-decidir">
                <BotaoGravar key={pronto.p.token} aoClicar={gravar}
                             texto={pronto.tipo === "punir"
                               ? `Gravar ${punidos.map((l) => `${nome(l)}: ${rotuloAcao(jogadores[l].acao)}`).join(", ")}`
                               : `Gravar ${pronto.p.resumo.resultado} no report ${pronto.p.resumo.numero}`} />
              </div>
            )}
        </div>
      )}
      </aside>
    </section>
  );
}
