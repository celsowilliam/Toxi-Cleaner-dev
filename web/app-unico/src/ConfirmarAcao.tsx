import { useEffect, useRef, useState } from "react";
import { LoaderCircle } from "lucide-react";
import type { ClienteApi } from "./api";
import { RespostaEstranha } from "./reports/dados";
import { CONFIRMACAO, DESLIGADA, confirmar, erroAoPreparar, type Desfecho } from "./reports/acaoReal";
import { ENVIADA } from "./reports/PassosReais";

// Preparar e Confirmar de uma escrita de um alvo só (placar, planilha, EMAC e as do Replay), nos mesmos dois passos da
// punição (CONTRATO_8C.md): token de uso único, texto de confirmação, andamento. O que o preparar devolve tem de ser
// IGUAL à prévia mostrada. 501 = a chave desta ação não está ligada neste PC. Enviada ou incerta, o alvo fica travado:
// nada se repete sozinho.

export const INTERVALO_MS = 1500;

export type Passo = { estado: "executando" | "feito" | "erro"; mensagem: string; link: string };

export type Acao = {
  tipo: string;
  decisao: string;
  caso: string;                                          // o rascunho desta prévia
  acao: string;
  foto: Record<string, unknown>;                         // o que a prévia mostrou
  alvo: string;                                          // o que fica travado: o mesmo alvo numa prévia nova também
  desligada: string;
  recusas: Record<string, string>;                       // códigos em que o app garante que nada foi feito
  andamento: (cliente: ClienteApi, caso: string) => Promise<Passo | null>;   // null: nada deste rascunho ainda
  depois?: (cliente: ClienteApi, caso: string, passo: Passo) => JSX.Element | null;
};

export const MUDOU = "O que mudaria agora é diferente da prévia. Peça a prévia de novo.";

type Trava = { desfecho: Desfecho; caso: string };
// só em memória; depois de fechar o app quem barra é o registro de ações
const travas = new WeakMap<ClienteApi, Map<string, Trava>>();
function travasDe(cliente: ClienteApi) {
  let t = travas.get(cliente);
  if (!t) travas.set(cliente, (t = new Map()));
  return t;
}

type Obj = Record<string, unknown>;
const obj = (v: unknown): v is Obj => v !== null && typeof v === "object" && !Array.isArray(v);

async function preparar(cliente: ClienteApi, a: Acao) {
  const corpo = { tipo: a.tipo, caso: a.caso, decisao: a.decisao, letras: ["A"] };
  const r = await cliente.ler<unknown>("/api/acao/preparar", corpo);
  if (!obj(r) || r.bloqueado !== undefined || typeof r.token !== "string" || !r.token || typeof r.expira_em !== "number"
      || !obj(r.resumo) || r.resumo.rascunho !== a.caso || r.resumo.acao !== a.acao) throw new RespostaEstranha();
  const resumo = r.resumo;
  const igual = Object.entries(a.foto).every(([k, v]) => JSON.stringify(resumo[k]) === JSON.stringify(v));
  return { corpo, token: igual ? r.token : null, recente: typeof r.recente === "string" ? r.recente : "" };
}

type Preparado = Awaited<ReturnType<typeof preparar>>;

export default function ConfirmarAcao({ cliente, a }: { cliente: ClienteApi; a: Acao }) {
  const [preparando, setPreparando] = useState(false);
  const [preparado, setPreparado] = useState<Preparado | null>(null);
  const [entendi, setEntendi] = useState(false);
  const [desfecho, setDesfecho] = useState<Desfecho | null>(null);
  const [enviado, setEnviado] = useState(false);
  const vivo = useRef(true);
  const enviou = useRef(false);
  const iniciou = useRef(false);
  const pedirRef = useRef<() => void>();
  useEffect(() => { vivo.current = true; return () => { vivo.current = false; }; }, []);
  // a prévia já está na tela: conferir agora é parte do mesmo clique; só gravar pede a confirmação do staff
  useEffect(() => { if (!iniciou.current) { iniciou.current = true; pedirRef.current?.(); } }, []);
  const minhas = travasDe(cliente);
  const trava = minhas.get(a.alvo);

  if (desfecho?.desligada) return <p className="texto-2" role="status">{a.desligada}</p>;
  if (trava) {
    return (
      <>
        <Recado d={trava.desfecho} />
        <Acompanhar cliente={cliente} a={a} caso={trava.caso} emVoo={trava.desfecho === ENVIADA} />
      </>
    );
  }
  if (desfecho?.trava) {                                  // deu certo: esta prévia não se confirma outra vez
    return <><Recado d={desfecho} /><Acompanhar cliente={cliente} a={a} caso={a.caso} emVoo={false} /></>;
  }

  const pedir = () => {
    if (preparando) return;
    setPreparando(true); setPreparado(null); setEntendi(false); setDesfecho(null);
    preparar(cliente, a).then(
      (p) => { if (vivo.current) { enviou.current = false; setPreparando(false); setPreparado(p); } },
      (e) => {
        if (!vivo.current) return;
        const d = erroAoPreparar(e, a.recusas);
        setPreparando(false); setDesfecho(d.texto === DESLIGADA ? { ...d, texto: a.desligada } : d);
      });
  };
  pedirRef.current = pedir;
  const gravar = () => {
    const p = preparado;
    if (!p?.token || enviou.current) return;
    enviou.current = true;
    minhas.set(a.alvo, { desfecho: ENVIADA, caso: a.caso });
    setPreparado(null); setEntendi(false); setEnviado(true);
    confirmar(cliente, { corpo: p.corpo, token: p.token }, a.recusas).then((d) => {
      // só o que ficou sem certeza (ou já estava registrado) segue travado
      if (d.trava && d.erro) minhas.set(a.alvo, { desfecho: d, caso: a.caso }); else minhas.delete(a.alvo);
      if (vivo.current) setDesfecho({ ...d });
    });
  };

  return (
    <>
      {preparando && <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Conferindo agora...</p>}
      {desfecho && <p className="faixa-erro" role="alert">{desfecho.texto}</p>}
      {!preparando && !preparado && desfecho && <div><button type="button" className="botao" onClick={pedir}>Conferir de novo</button></div>}
      {preparado && (preparado.token === null ? <><p className="faixa-erro" role="alert">{MUDOU}</p><div><button type="button" className="botao" onClick={pedir}>Conferir de novo</button></div></> : (<>
        {preparado.recente && <p className="semana-aviso" role="note">{preparado.recente}</p>}
        <div className="caso-decidir" role="group" aria-label="Conferência">
          <span className="texto-2">Conferido agora: igual à prévia.</span>
          <label className="marcar"><input type="checkbox" checked={entendi} onChange={(e) => setEntendi(e.target.checked)} />{CONFIRMACAO}</label>
          <button type="button" className="botao perigo-cheio" disabled={!entendi} onClick={gravar}>Confirmar</button>
        </div>
      </>))}
      {enviado && desfecho && <Acompanhar cliente={cliente} a={a} caso={a.caso} emVoo={false} />}
    </>
  );
}

function Recado({ d }: { d: Desfecho }) {
  return <p className={d.erro ? "faixa-erro" : "texto-2"} role={d.erro ? "alert" : "status"}>{d.texto}</p>;
}

const ESTADOS: Record<Passo["estado"], string> = { executando: "Executando", feito: "Concluído", erro: "Parou com erro" };

/** O andamento deste rascunho: lê enquanto a confirmação não responde ou a ação roda. */
function Acompanhar({ cliente, a, caso, emVoo }: { cliente: ClienteApi; a: Acao; caso: string; emVoo: boolean }) {
  const [passo, setPasso] = useState<Passo | null>(null);
  const [erro, setErro] = useState(false);
  const ler = useRef(a.andamento);
  ler.current = a.andamento;
  useEffect(() => {
    let vivo = true;
    let relogio: number | undefined;
    const uma = () => {
      ler.current(cliente, caso).then((x) => {
        if (!vivo) return;
        setErro(false);
        if (x) setPasso(x);
        if (emVoo || x?.estado === "executando") relogio = window.setTimeout(uma, INTERVALO_MS);
      }, () => {
        if (!vivo) return;
        setErro(true);
        if (emVoo) relogio = window.setTimeout(uma, INTERVALO_MS);
      });
    };
    uma();
    return () => { vivo = false; window.clearTimeout(relogio); };
  }, [cliente, caso, emVoo]);
  return (
    <>
      {erro && <p className="faixa-erro" role="alert">Não consegui ler o andamento: confira antes de repetir.</p>}
      {passo && (
        <div role="region" aria-label="Andamento">
          <p className="texto-2 texto-cru">{ESTADOS[passo.estado]}{passo.mensagem ? `: ${passo.mensagem}` : ""}</p>
          {a.depois?.(cliente, caso, passo)}
        </div>
      )}
    </>
  );
}
