import { useEffect, useRef, useState } from "react";
import { LoaderCircle } from "lucide-react";
import type { ClienteApi } from "../api";
import { mensagemPunir, punir } from "../punir/dados";
import { SelecaoMotivoBan, motivoBan } from "../punir/MotivoBan";
import { staffGuardado } from "../toxi/limpeza";
import {
  ALERTAS, CONFIRMACAO, DESLIGADA, LIMITE_DADO, MOTIVOS, PUNICOES, RESULTADOS, confirmar, erroAoPreparar, preparar,
  type Corpo, type Desfecho, type Preparado,
} from "./acaoReal";
import { RespostaEstranha, useLeituraDaChave } from "./dados";
import { Conferencia, ENVIADA, travasDe } from "./PassosReais";
import TelaPunir from "../punir/TelaPunir";
import { PorPartida } from "../toxi/TelaDevolverRp";
import { prepararResultado, type CorpoResultado, type Pagina, type PreparadoResultado } from "./reportVivo";

// Responder o report dentro do app, na ordem do painel de Análise do programa antigo: um cartão por jogador (Nada,
// Alerta, C1..C5, Ban, com o que cada punição pede), "sem punição" (Inválido/Insuficiente), avisar o denunciante e
// Concluir. Concluir só PREPARA: o app relê o site, mostra a conferência e só grava com a confirmação.

const OPCOES = [["nada", "Nada"], ...PUNICOES] as const;
type Jogador = { acao: string; motivo: string; alerta: string; prova: string; descricao: string; concluido: boolean; aberto: boolean };
const NOVO: Jogador = { acao: "", motivo: "", alerta: "", prova: "", descricao: "", concluido: false, aberto: false };
const cartao = (a: string) => /^[1-5]$/.test(a);
const comProva = (a: string) => cartao(a) || a === "ban";
const rotuloAcao = (a: string) => OPCOES.find(([v]) => v === a)?.[1] ?? "Sem decisão";

type Pronto = { tipo: "punir"; p: Preparado } | { tipo: "resultado"; p: PreparadoResultado };

export default function Responder({ cliente, pagina }: { cliente: ClienteApi; pagina: Pagina }) {
  const letras = pagina.jogadores.map((j) => j.letra);
  const [jogadores, setJogadores] = useState<Record<string, Jogador>>(
    () => Object.fromEntries(letras.map((l, n) => [l, { ...NOVO, aberto: n === 0 }])));
  const [semPunicao, setSemPunicao] = useState<"" | CorpoResultado["decisao"]>("");
  const [obs, setObs] = useState("");
  const [avisar, setAvisar] = useState(false);
  const [outro, setOutro] = useState(false);
  const [devolver, setDevolver] = useState(false);
  const [staff, setStaff] = useState("");
  const [motivoDoBan, setMotivoDoBan] = useState("");
  const [preparando, setPreparando] = useState(false);
  const [pronto, setPronto] = useState<Pronto | null>(null);
  const [entendi, setEntendi] = useState(false);
  const [desfecho, setDesfecho] = useState<Desfecho | null>(null);
  const vez = useRef(0);
  const enviou = useRef(false);
  // o nome salvo na equipe já vem preenchido; sem ele o staff escreve
  useEffect(() => {
    let vivo = true;
    staffGuardado(cliente).then((n) => { if (vivo && n) setStaff((atual) => atual || n); }, () => {});
    return () => { vivo = false; };
  }, [cliente]);

  const punidos = letras.filter((l) => jogadores[l].acao && jogadores[l].acao !== "nada");
  const punindo = punidos.length > 0;
  const comBan = punidos.some((l) => jogadores[l].acao === "ban");
  const lidos = useLeituraDaChave(() => punir(cliente).catalogo(), comBan ? "motivos_ban" : null, mensagemPunir);
  const ban = comBan ? motivoBan(lidos.dados, "toxicidade", motivoDoBan) : "";

  const minhas = travasDe(cliente);
  const trava = minhas.get(pagina.caso);
  if (desfecho?.desligada) return <p className="texto-2" role="status">{DESLIGADA}</p>;
  if (trava) return <p className={trava.erro ? "faixa-erro" : "texto-2"} role={trava.erro ? "alert" : "status"}>{trava.texto}</p>;

  const descartar = () => { vez.current += 1; setPreparando(false); setPronto(null); setEntendi(false); setDesfecho(null); };
  const mudar = (l: string, novo: Partial<Jogador>) => {
    descartar();
    if (novo.acao && novo.acao !== "nada") { setSemPunicao(""); setObs(""); }
    setJogadores((x) => ({ ...x, [l]: { ...x[l], ...novo, concluido: false } }));
  };
  const prova = (j: Jogador) => j.prova.trim() || pagina.links[0] || "";
  const falhas = (j: Jogador): string => {
    if (!j.acao) return "Escolha a punição (ou Nada)";
    if (cartao(j.acao) && !j.motivo) return "Escolha o motivo da punição";
    if (comProva(j.acao) && !prova(j)) return "Cole o link da prova";
    if (comProva(j.acao) && !prova(j).split(/\s+/).every((u) => /^https?:\/\/\S+$/.test(u))) return "A prova só aceita links http:// ou https://";
    if (comProva(j.acao) && !j.descricao) return "Escreva a descrição (pode ser só um espaço)";
    return "";
  };
  const concluir = (l: string) => setJogadores((x) => {
    const proximo = letras.find((o) => o !== l && !x[o].concluido);
    return Object.fromEntries(letras.map((o) => [o, { ...x[o], concluido: o === l ? true : x[o].concluido, aberto: o === proximo }]));
  });
  const alternar = (l: string) => setJogadores((x) => Object.fromEntries(letras.map((o) => [o, { ...x[o], aberto: o === l && !x[o].aberto }])));

  const falta = (() => {
    if (!punindo) return semPunicao ? "" : "Puna um jogador ou marque o report como Inválido ou Insuficiente";
    if (letras.some((l) => !jogadores[l].acao)) return "Escolha a punição de cada jogador (ou Nada)";
    if (letras.some((l) => !jogadores[l].concluido)) return "Conclua cada jogador";
    if (comBan && !ban) return "Escolha o motivo do banimento";
    return "";
  })() || (staff.trim() ? "" : "Escreva o seu nome (Staff)");

  const pedir = () => {
    if (falta) return;
    descartar();
    const n = vez.current;
    const falhou = (e: unknown) => { if (n === vez.current) { setPreparando(false); setDesfecho(erroAoPreparar(e)); } };
    const feito = (novo: Pronto) => { if (n === vez.current) { enviou.current = false; setPreparando(false); setPronto(novo); } };
    setPreparando(true);
    if (!punindo) {
      const corpo: CorpoResultado = { tipo: "toxi.resultado", caso: pagina.caso, decisao: semPunicao as CorpoResultado["decisao"],
        letras, dados: { staff: staff.trim(), obs: obs.trim() } };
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
            || p.resumo.letras.some((x) => x.salvo.id !== pagina.jogadores.find((j) => j.letra === x.letra)?.id)) throw new RespostaEstranha();
        feito({ tipo: "punir", p });
      }).catch(falhou);
  };

  const gravar = () => {
    const x = pronto?.p;
    if (!x?.token || enviou.current) return;
    if (minhas.has(pagina.caso)) { setPronto(null); return; }     // o mesmo report já foi enviado de outro lugar
    enviou.current = true;                                        // um clique só
    minhas.set(pagina.caso, ENVIADA);
    setPronto(null); setEntendi(false);
    confirmar(cliente, { corpo: x.corpo, token: x.token }).then((d) => {
      if (d.trava) minhas.set(pagina.caso, d); else minhas.delete(pagina.caso);
      setDesfecho({ ...d });
    });
  };

  return (
    <section className="responder punir-campos" aria-label="Responder o report">
      {pagina.jogadores.map(({ letra: l, nick, id }) => {
        const j = jogadores[l];
        return (
          <div key={l} className={j.concluido ? "responder-jogador feito" : "responder-jogador"}>
            <button type="button" className="responder-cabeca" aria-expanded={j.aberto} onClick={() => alternar(l)}>
              <b>{nick || "Nick não lido"}</b> <span className="mono texto-3">{id}</span>
              <span className="responder-estado">{!j.acao ? "Sem decisão" : `${rotuloAcao(j.acao)}${j.concluido ? " · concluído" : " · falta concluir"}`}</span>
            </button>
            {j.aberto && (
              <div className="punir-campos">
                <div className="punir-botoes" role="radiogroup" aria-label={`Punição do jogador ${l}`}>
                  {OPCOES.map(([v, t]) => (
                    <label key={v}><input type="radio" name={`${pagina.caso}-${l}`} value={v} aria-label={t} checked={j.acao === v}
                                          onChange={() => mudar(l, { acao: v })} /><span aria-hidden="true">{t}</span></label>
                  ))}
                </div>
                {j.acao === "alerta" && (
                  <label className="punir-campo"><span>Tipo de alerta (mensagem enviada ao jogador)</span>
                    <select className="campo" value={j.alerta} onChange={(e) => mudar(l, { alerta: e.target.value })}>
                      <option value="">Alerta padrão</option>
                      {ALERTAS.filter(([v]) => v !== "padrao").map(([v, t]) => <option key={v} value={v}>{t}</option>)}
                    </select>
                  </label>
                )}
                {comProva(j.acao) && <>
                  <div className="punir-linha">
                    {cartao(j.acao) && (
                      <label className="punir-campo"><span>Motivo da punição</span>
                        <select className="campo" value={j.motivo} onChange={(e) => mudar(l, { motivo: e.target.value })}>
                          <option value="">Escolha</option>
                          {MOTIVOS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
                        </select>
                      </label>
                    )}
                    <label className="punir-campo"><span>Link da prova</span>
                      <input className="campo" value={j.prova} maxLength={500} autoComplete="off" title={pagina.links[0]}
                             placeholder={pagina.links.length ? "Vazio = usa o do report" : "Cole o link da prova"}
                             onChange={(e) => mudar(l, { prova: e.target.value })} /></label>
                  </div>
                  <label className="punir-campo"><span>Descrição (obrigatória)</span>
                    <textarea className="campo" rows={2} value={j.descricao} maxLength={1000} placeholder="O que este jogador fez (pode ser só um espaço)"
                              onChange={(e) => mudar(l, { descricao: e.target.value })} /></label>
                </>}
                <div className="punir-linha">
                  {j.acao && falhas(j) && <span className="texto-3 pequeno">{falhas(j)}</span>}
                  <button type="button" className="botao" disabled={!!falhas(j)} onClick={() => concluir(l)}>Concluir jogador</button>
                </div>
              </div>
            )}
          </div>
        );
      })}

      {!punindo && (
        <section className="responder-jogador" aria-label="Resultado sem punição">
          <h4 className="punir-passo">Sem punição? Marque o report</h4>
          <div className="punir-botoes" role="radiogroup" aria-label="Resultado">
            {RESULTADOS.map(([v, t]) => (
              <label key={v}><input type="radio" name={`${pagina.caso}-resultado`} value={v} aria-label={t} checked={semPunicao === v}
                                    onChange={() => { descartar(); setSemPunicao(v as CorpoResultado["decisao"]); }} /><span aria-hidden="true">{t}</span></label>
            ))}
          </div>
          <label className="punir-campo"><span>Motivo (opcional)</span>
            <input className="campo" value={obs} maxLength={300} autoComplete="off" placeholder="Ex.: duplicado, sem prova, prova sem acesso"
                   onChange={(e) => { descartar(); setObs(e.target.value); }} /></label>
        </section>
      )}

      {comBan && (lidos.dados ? <SelecaoMotivoBan cat={lidos.dados} valor={ban} aoMudar={(v) => { descartar(); setMotivoDoBan(v); }} />
        : lidos.erro ? <p className="faixa-erro" role="alert">{lidos.erro}</p> : <p className="texto-3">Lendo os motivos de banimento...</p>)}
      <div className="punir-linha">
        <button type="button" className="botao" aria-expanded={outro} onClick={() => setOutro((x) => !x)}>+ Adicionar outro reportado</button>
        {pagina.reportante.id && (
          <button type="button" className={avisar && punindo ? "botao primario" : "botao"} aria-pressed={avisar && punindo} disabled={!punindo}
                  title={punindo ? "Envia 'Denúncia bem-sucedida' ao reportante, junto da punição" : "Só quando houver punição"}
                  onClick={() => { descartar(); setAvisar((x) => !x); }}>Notificar reportante</button>
        )}
        {/^\d{1,12}$/.test(pagina.partida) && (
          <button type="button" className="botao" aria-expanded={devolver} onClick={() => setDevolver((x) => !x)}>Devolver pontos</button>
        )}
      </div>
      {outro && (
        <section className="responder-jogador" aria-label="Outro reportado">
          <p className="texto-3 pequeno">Punição à parte, com a própria confirmação: não entra no resultado gravado neste report.</p>
          <TelaPunir aba="toxicidade" inicial={{ reportante: pagina.reportante.id, partida: pagina.partida, prova: pagina.links[0] ?? "" }} />
        </section>
      )}
      {devolver && (
        <section className="responder-jogador" aria-label="Devolver pontos da partida">
          <PorPartida cliente={cliente} partidaInicial={pagina.partida} reportados={pagina.jogadores.map((j) => j.id)}
                      nomes={Object.fromEntries([pagina.reportante, ...pagina.jogadores].filter((j) => j.id && j.nick).map((j) => [j.id, j.nick]))} />
        </section>
      )}

      <div className="punir-linha responder-rodape">
        <label className="punir-campo curto"><span>Staff</span>
          <input className="campo" value={staff} maxLength={LIMITE_DADO} autoComplete="off" onChange={(e) => { descartar(); setStaff(e.target.value); }} /></label>
        <span className="texto-2 pequeno">{falta || "Pronto para concluir: o app confere o site antes."}</span>
        <button type="button" className="botao primario" disabled={!!falta || preparando} onClick={pedir}>Concluir</button>
      </div>
      {preparando && <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo o site...</p>}
      {desfecho && <p className="faixa-erro" role="alert">{desfecho.texto}</p>}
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
                <label><input type="checkbox" checked={entendi} onChange={(e) => setEntendi(e.target.checked)} />{CONFIRMACAO}</label>
                <button type="button" className="botao perigo-cheio" disabled={!entendi} onClick={gravar}>Confirmar</button>
              </div>
            )}
        </div>
      )}
    </section>
  );
}
