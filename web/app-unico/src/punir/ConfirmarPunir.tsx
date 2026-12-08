import { createContext, useContext, useEffect, useRef, useState } from "react";
import { Gavel, LoaderCircle, Send } from "lucide-react";
import type { ClienteApi } from "../api";
import Copiar from "../Copiar";
import { DESLIGADA, confirmar, erroAoPreparar, type Desfecho } from "../reports/acaoReal";
import { ENVIADA } from "../reports/PassosReais";
import { lerAndamento, prepararPunicao, type Andamento, type PreparadoPunir } from "./acaoPunir";
import type { Rascunho } from "./dados";
import { ROTULO_BAN } from "./MotivoBan";
import { PUNIU } from "./Ultimos";
import Demos from "./Demos";
import { naFila, useNicks } from "./nicks";

// Punir e acompanhar conta por conta. Toxicidade (08/12): o nick é lido enquanto o formulário é preenchido e o botão libera
// quando ele chega; o mesmo clique confere de novo no site e grava; o que não bater não grava. Demais modalidades: ao abrir, as contas são
// conferidas ao vivo e o botão mostra o nick. Sem a chave deste PC o app responde 501. Enviada ou incerta, as contas travam.

export const PUNIR_DESLIGADO = "Punir está indisponível neste PC (a chave desta punição está desligada): nada foi feito.";
export const INTERVALO_ANDAMENTO_MS = 1500;
export const ARMAR = { ms: 600 };      // botão que acabou de aparecer ou mudar de texto ainda não aceita clique

/** Punir pelo report: o ID e o nick já vêm dos dados do Replay (nada é lido ao abrir); o clique lê e compara. */
export const NickEsperado = createContext<Record<string, string> | null>(null);
const chaveNick = (s: string) => {
  const e = document.createElement("textarea");
  e.innerHTML = s;
  const t = e.value.trim().normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  return t.replace(/[^\p{L}\p{N}]/gu, "") || t;
};

type LinhaViva = PreparadoPunir["resumo"]["linhas"][number];
const bane = (l: LinhaViva) => /^Banir|^Ban permanente/.test(l.acao);

/** O que o botão faz, com o nick lido agora. */
export function rotulo(linhas: LinhaViva[], alerta: boolean): string {
  const um = linhas.length === 1 ? linhas[0].nick || `ID ${linhas[0].id}` : "";
  if (alerta) return um ? `Enviar alerta a ${um}` : `Enviar alerta a ${linhas.length} jogadores`;
  const bans = linhas.filter(bane).length;
  if (bans === linhas.length) return um ? `Banir ${um}` : `Banir ${bans} contas`;
  if (um) return `Punir ${um}: ${linhas[0].acao}`;
  return bans ? `Aplicar: ${bans} ${bans === 1 ? "ban" : "bans"} e mais ${linhas.length - bans}` : `Punir ${linhas.length} contas`;
}

type Trava = { desfecho: Desfecho; caso: string; letras: Record<string, string>; linhas: LinhaViva[]; textos: Record<string, string> };
// por conta (o que foi digitado e o ID lido ao vivo): um rascunho novo da mesma conta não libera punir de novo.
// Só em memória; o registro do app é quem barra depois de fechar.
const travas = new WeakMap<ClienteApi, Map<string, Trava>>();
function travasDe(cliente: ClienteApi) {
  let t = travas.get(cliente);
  if (!t) travas.set(cliente, (t = new Map()));
  return t;
}

export default function ConfirmarPunir({ cliente, r, aoEnviar }: { cliente: ClienteApi; r: Rascunho; aoEnviar: (sim: boolean, nadaFeito?: boolean) => void }) {
  const [preparando, setPreparando] = useState(false);
  const [preparado, setPreparado] = useState<PreparadoPunir | null>(null);
  const [desfecho, setDesfecho] = useState<Desfecho | null>(null);
  const [, redesenhar] = useState(0);
  const [aplicando, setAplicando] = useState(false);
  const alerta = r.modalidade === "alerta";
  // alerta não tem pré-conferência nem leitura de nick: o clique envia (a conta é conferida no próprio envio)
  const direto = alerta || r.modalidade === "toxicidade";
  const esperado = useContext(NickEsperado);
  // jogador que mudou de nome: o 1º clique só avisa; o 2º vale para ESTE ID e ESTE nick lido (formulário novo = peça nova)
  const [mudou, setMudou] = useState<{ id: string; entrada: string; nick: string } | null>(null);
  const nicks = useNicks(direto && !alerta && !esperado ? cliente : null, r.contas.map((c) => c.entrada));
  const lidas = r.contas.map((c) => ({ c, n: esperado ? (c.entrada in esperado ? { id: c.entrada, nick: esperado[c.entrada] } : { erro: "Conta fora deste report." }) : nicks.de(c.entrada) }));
  const semNick = lidas.find((x) => x.n.erro);
  // sem conseguir ler o nick (sem abrir login), o botão libera só com o ID; o envio confere a conta na GC
  const prontas = alerta || lidas.every((x) => x.n.id || (!esperado && x.n.erro));
  const [nomes, setNomes] = useState<Record<string, string> | null>(null);   // enviado: o andamento vale mesmo com erro
  const vivo = useRef(true);
  const enviou = useRef(false);
  const iniciou = useRef(false);
  const desde = useRef(Date.now());
  const enviadas = useRef<LinhaViva[]>([]);
  const pedirRef = useRef<() => void>();
  useEffect(() => { vivo.current = true; return () => { vivo.current = false; }; }, []);
  // o que vai acontecer já está na tela: conferir as contas agora é parte do mesmo clique; só punir pede a confirmação
  useEffect(() => { if (!iniciou.current) { iniciou.current = true; if (!direto) pedirRef.current?.(); } }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  const minhas = travasDe(cliente);
  const contas = [...r.contas.map((c) => c.entrada), ...(preparado?.resumo.linhas.map((l) => l.id) ?? [])];
  const trava = contas.map((c) => minhas.get(c)).find(Boolean);

  if (desfecho?.desligada) return <p className="texto-2" role="status">{PUNIR_DESLIGADO}</p>;
  if (trava) {
    return (
      <>
        <p className={trava.desfecho.erro ? "faixa-erro" : "texto-2"} role={trava.desfecho.erro ? "alert" : "status"}>{r.modalidade === "alerta" && trava.desfecho === ENVIADA ? "Enviando os alertas, pode levar alguns minutos. Não feche o app." : trava.desfecho.texto}</p>
        <Acompanhar cliente={cliente} caso={trava.caso} emVoo={trava.desfecho === ENVIADA} entradas={trava.letras}
                    alerta={r.modalidade === "alerta"} desfecho={trava.desfecho} linhas={trava.linhas} textos={trava.textos} />
        {r.modalidade === "alerta" && trava.desfecho !== ENVIADA && (
          // alerta é só mensagem: o resultado fica na tela e o staff libera outro envio sem fechar o app
          <div><button type="button" className="botao" onClick={() => {
            minhas.clear(); enviou.current = false; setNomes(null); setPreparado(null); setDesfecho(null); setAplicando(false); redesenhar((n) => n + 1);
          }}>Liberar novo envio</button></div>
        )}
      </>
    );
  }

  const pedir = () => {
    if (preparando) return;
    setPreparando(true); setPreparado(null); setDesfecho(null);
    // saiu da tela antes da vez: nem lê
    naFila(cliente, async () => (vivo.current ? prepararPunicao(cliente, r) : null)).then(((x) => x ?? new Promise<never>(() => {}))).then(
      (p) => { if (vivo.current) { enviou.current = false; desde.current = Date.now(); setPreparando(false); setPreparado(p); } },
      (e) => { if (vivo.current) { setPreparando(false); setDesfecho(erroAoPreparar(e)); } });
  };
  pedirRef.current = pedir;
  const gravar = () => {
    const p = preparado;
    if (!p?.token || enviou.current || Date.now() - desde.current < ARMAR.ms) return;
    enviou.current = true;
    enviar(p);
  };
  // um clique: confere no site (sessão, conta, repetida, Steam) e grava no mesmo envio; qualquer dúvida para sem gravar
  const aplicar = () => {
    if (!prontas || enviou.current || Date.now() - desde.current < ARMAR.ms) return;
    enviou.current = true;
    setAplicando(true); setDesfecho(null); aoEnviar(true);
    const parou = (d: Desfecho | null, p?: PreparadoPunir) => {
      enviou.current = false; aoEnviar(false, true);
      if (!vivo.current) return;
      desde.current = Date.now(); setAplicando(false); setDesfecho(d); if (p) setPreparado(p);
    };
    naFila(cliente, () => prepararPunicao(cliente, r)).then((p) => {
      if (!vivo.current) return parou(null);                       // saiu da tela antes de gravar: não grava
      if (esperado) {
        if (p.resumo.linhas.some((l) => l.id !== l.entrada || !(l.entrada in esperado) || !l.nick.trim()))
          return parou({ texto: "Nada foi aplicado: não confirmei no site a conta deste report.", erro: true, trava: false });
        const novo = p.resumo.linhas.find((l) => chaveNick(l.nick) !== chaveNick(esperado[l.entrada])
          && !(mudou && mudou.id === l.id && mudou.nick === l.nick));
        if (novo) { setMudou({ id: novo.id, entrada: novo.entrada, nick: novo.nick }); return parou(null); }
      }
      if (!alerta && !esperado && p.resumo.linhas.some((l) => { const n = nicks.de(l.entrada); return !n.erro && (n.id !== l.id || n.nick !== l.nick); }))
        return parou({ texto: "Nada foi aplicado: a conta lida no envio não é a do nick mostrado. Confira o ID.", erro: true, trava: false });
      if (p.resumo.linhas.some((l) => minhas.has(l.id))) return parou(null, p);   // mesma conta já enviada, digitada de outro jeito
      if (p.recente) return parou(null, p);                        // já recebeu ação há pouco: só com um segundo clique
      setAplicando(false);
      enviar(p);
    }, (e) => parou(erroAoPreparar(e)));
  };
  const enviar = (p: PreparadoPunir) => {
    const todas = [...p.resumo.linhas.map((l) => l.entrada), ...p.resumo.linhas.map((l) => l.id)];
    const letras = Object.fromEntries(p.resumo.linhas.map((l) => [l.letra, `${l.nick || "nick não lido"} (ID ${l.id})`]));
    const marcar = (d: Desfecho) => todas.forEach((c) => minhas.set(c, { desfecho: d, caso: p.corpo.caso, letras, linhas: p.resumo.linhas, textos: r.textos }));
    marcar(ENVIADA);
    aoEnviar(true);
    setNomes(letras);
    enviadas.current = p.resumo.linhas;
    redesenhar((n) => n + 1);
    naFila(cliente, () => confirmar(cliente, { corpo: p.corpo, token: p.token })).then((d) => {
      aoEnviar(false, !d.trava);
      window.dispatchEvent(new Event(PUNIU));
      if (d.trava) marcar(d); else todas.forEach((c) => minhas.delete(c));
      if (vivo.current) { setPreparado(null); setDesfecho({ ...d }); redesenhar((n) => n + 1); }
    });
  };

  return (
    <>
      {preparando && <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Conferindo as contas no site...</p>}
      {desfecho && <p className="faixa-erro" role="alert">{desfecho.texto === DESLIGADA ? PUNIR_DESLIGADO : desfecho.texto}</p>}
      {!direto && !preparando && !preparado && desfecho && <div><button type="button" className="botao" onClick={pedir}>Conferir de novo</button></div>}
      {direto && !preparado && !nomes && semNick && (
        <p className="semana-aviso" role="note">{semNick.n.erro} (ID {semNick.c.entrada}) {esperado ? "" : "Dá para aplicar assim: confira o ID."}</p>
      )}
      {direto && !preparado && !nomes && mudou && esperado && (
        <p className="semana-aviso" role="status">Nick mudou: {esperado[mudou.entrada]} agora é {mudou.nick} (ID {mudou.id}). Nada foi aplicado.</p>
      )}
      {direto && !preparado && !nomes && (
        <div className="caso-decidir">
          {!alerta && lidas.length > 1 && <p className="texto-2">{lidas.map(({ c, n }) => `${n.nick || "..."} (${c.entrada})`).join(", ")}</p>}
          {r.textos.motivo_ban && <p className="texto-2">{ROTULO_BAN}: <b>{r.textos.motivo_ban}</b></p>}
          <button type="button" className={alerta ? "botao primario" : "botao perigo-cheio"} disabled={aplicando || !prontas} onClick={(e) => { if (e.detail < 2) aplicar(); }}>
            <Gavel size={15} aria-hidden="true" />
            {aplicando ? (alerta ? "Enviando..." : "Aplicando...") : mudou ? `Aplicar mesmo assim em ${mudou.nick}` : rotulo(lidas.map(({ c, n }) => ({ letra: c.letra, entrada: c.entrada, id: n.id ?? c.entrada, nick: n.nick ?? "", acao: c.acao }) as LinhaViva), alerta)}</button>
          <span className="texto-3 pequeno">{alerta ? "Um clique envia. Não dá para desfazer." : "Um clique aplica. Não pode ser desfeita."}</span>
        </div>
      )}
      {preparado && (
        <div role="region" aria-label="Conferência">
          <p className="texto-2">{preparado.resumo.nome} · ID de admin <span className="mono">{preparado.resumo.admin_id}</span> · lido ao vivo</p>
          {preparado.recente && <p className="semana-aviso" role="note">{preparado.recente}</p>}
          {r.textos.motivo_ban && <p className="texto-2">{ROTULO_BAN}: <b>{r.textos.motivo_ban}</b></p>}
          <ul className="punir-contas">
            {preparado.resumo.linhas.map((l) => (
              <li key={l.letra} className={bane(l) ? "ban" : undefined}><b>{l.nick || "Nick não lido"}</b> <span className="mono">{l.id}</span> <span>{l.acao}</span></li>
            ))}
          </ul>
          <div className="caso-decidir">
            <button type="button" className={r.modalidade === "alerta" ? "botao primario aviso" : "botao perigo-cheio"}
                    onClick={(e) => { if (e.detail < 2) gravar(); }}>
              {r.modalidade === "alerta" ? <Send size={15} aria-hidden="true" /> : <Gavel size={15} aria-hidden="true" />}
              {rotulo(preparado.resumo.linhas, r.modalidade === "alerta")}</button>
            <span className="texto-3 pequeno">Um clique aplica. Não pode ser desfeita.</span>
          </div>
        </div>
      )}
      {nomes && desfecho && <Acompanhar cliente={cliente} caso={r.caso} emVoo={false} entradas={nomes} alerta={r.modalidade === "alerta"}
                                        desfecho={desfecho} linhas={enviadas.current} textos={r.textos} />}
    </>
  );
}

const ESTADO_ALVO: Record<string, string> = {
  pendente: "Na fila", executando: "Executando", concluido: "Concluído", ignorado: "Ignorado", falhou: "Falhou", interrompido: "Interrompido",
};

/** O andamento DESTE rascunho (o de outro nunca aparece). Lê enquanto a confirmação não responde ou o robô roda. */
function Acompanhar({ cliente, caso, emVoo, entradas, alerta, desfecho, linhas, textos }: {
  cliente: ClienteApi; caso: string; emVoo: boolean; entradas: Record<string, string>; alerta: boolean;
  desfecho: Desfecho; linhas: LinhaViva[]; textos: Record<string, string>;
}) {
  const [a, setA] = useState<Andamento | null>(null);
  const [erro, setErro] = useState(false);
  useEffect(() => {
    let vivo = true;
    let relogio: number | undefined;
    const ler = () => {
      lerAndamento(cliente).then((x) => {
        if (!vivo) return;
        setErro(false);
        if (x.caso === caso) setA(x);
        if (emVoo || (x.caso === caso && x.estado === "executando")) relogio = window.setTimeout(ler, INTERVALO_ANDAMENTO_MS);
      }, () => {
        if (!vivo) return;
        setErro(true);
        if (emVoo) relogio = window.setTimeout(ler, INTERVALO_ANDAMENTO_MS);
      });
    };
    ler();
    return () => { vivo = false; window.clearTimeout(relogio); };
  }, [cliente, caso, emVoo]);
  const prints = a?.alertas ?? [];                  // na ordem de envio
  // conta que parou no meio pode ter recebido a mensagem sem entrar na lista
  const falhou = !!a && alerta && a.estado !== "executando" && (a.estado === "erro" || a.alvos.some((x) => x.estado !== "concluido"));
  return (
    <>
      {erro && <p className="faixa-erro" role="alert">Não consegui ler o andamento: confira no site.</p>}
      {desfecho !== ENVIADA && <Resultado desfecho={desfecho} a={a} linhas={linhas} alerta={alerta} textos={textos} />}
      {desfecho !== ENVIADA && !desfecho.erro && linhas.some(bane) && <Demos cliente={cliente} />}
      {a && (
        <div role="region" aria-label="Andamento">
          {a.mensagem && <p className="texto-2 texto-cru">{a.mensagem}</p>}
          <table className="tabela">
            <thead><tr><th>Letra</th><th>Conta</th><th>Estado</th><th>Detalhe</th></tr></thead>
            <tbody>
              {a.alvos.map((x) => (
                <tr key={x.letra}><td>{x.letra}</td><td>{entradas[x.letra] ?? ""}</td><td>{ESTADO_ALVO[x.estado] ?? x.estado}</td><td>{x.detalhe}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {falhou && <p className="semana-aviso">Alguma conta não terminou: a mensagem pode ter ido sem aparecer abaixo. Confira no site.</p>}
      {prints.length > 0 && (
        <div role="region" aria-label="Alertas enviados">
          <h3 className="hist-titulo">Alertas enviados ({prints.length})</h3>
          <ul className="semana-provas">
            {prints.map((x) => (
              <li key={`${x.letra}|${x.print}`}>{x.letra} · {entradas[x.letra] ?? ""} · {x.nome} <span className="mono">{x.print}</span>{" "}
                <Copiar texto={x.print} rotulo="Copiar o print" nome={`Copiar o print da conta ${x.letra}`} /></li>
            ))}
          </ul>
          <Copiar texto={prints.map((x) => `${entradas[x.letra] ?? x.letra}: ${x.print}`).join("\n")} rotulo="Copiar todos" />
        </div>
      )}
    </>
  );
}

/** O que ficou de fato: só diz BANIDO/PUNIDO com o resultado confirmado; falha e dúvida nunca parecem sucesso. */
function Resultado({ desfecho, a, linhas, alerta, textos }: {
  desfecho: Desfecho; a: Andamento | null; linhas: LinhaViva[]; alerta: boolean; textos: Record<string, string>;
}) {
  const como = (l: LinhaViva) => {
    const alvo = a?.alvos.find((x) => x.letra === l.letra);
    if (alvo?.estado === "concluido") return "ok";
    if (!desfecho.erro) return alvo ? "incerto" : "ok";
    return desfecho.trava ? "incerto" : "nao";
  };
  const feito = (l: LinhaViva) => (alerta ? "RECEBEU O ALERTA" : bane(l) ? "BANIDO"
    : /só observação/.test(l.acao) ? "RECEBEU OBSERVAÇÃO" : `PUNIDO: ${l.acao}`);
  return (
    <div className="punir-resultado" role="region" aria-label="Resultado">
      {linhas.map((l) => {
        const x = como(l);
        const motivo = bane(l) ? textos.motivo_ban : textos.motivo;
        return (
          <p key={l.letra} className={x}>
            JOGADOR <b>{l.nick || "nick não lido"}</b> (ID {l.id}){" "}
            <strong>{x === "ok" ? feito(l) : x === "nao" ? "NÃO APLICADO" : "INCERTO: confira no site"}</strong>
            {x === "ok" && !alerta && motivo ? <> por {motivo}</> : null}
          </p>
        );
      })}
    </div>
  );
}
