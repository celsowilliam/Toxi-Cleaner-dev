import { useEffect, useRef, useState } from "react";
import { Gavel, LoaderCircle, Send } from "lucide-react";
import type { ClienteApi } from "../api";
import Copiar from "../Copiar";
import { DESLIGADA, confirmar, erroAoPreparar, type Desfecho } from "../reports/acaoReal";
import { ENVIADA } from "../reports/PassosReais";
import { lerAndamento, prepararPunicao, type Andamento, type PreparadoPunir } from "./acaoPunir";
import type { Rascunho } from "./dados";
import { ROTULO_BAN } from "./MotivoBan";

// Confirmar a punição e acompanhar conta por conta, como o Garga: ao abrir, as contas são conferidas ao vivo;
// "Confirmar e punir" grava uma vez. Sem a chave deste PC o app responde 501. Enviada ou incerta, as contas travam.

export const PUNIR_DESLIGADO = "Punir está indisponível neste PC (a chave desta punição está desligada): nada foi feito.";
export const INTERVALO_ANDAMENTO_MS = 1500;

type Trava = { desfecho: Desfecho; caso: string; letras: Record<string, string> };
// por conta (o que foi digitado e o ID lido ao vivo): um rascunho novo da mesma conta não libera punir de novo.
// Só em memória; o registro do app é quem barra depois de fechar.
const travas = new WeakMap<ClienteApi, Map<string, Trava>>();
function travasDe(cliente: ClienteApi) {
  let t = travas.get(cliente);
  if (!t) travas.set(cliente, (t = new Map()));
  return t;
}

export default function ConfirmarPunir({ cliente, r, aoEnviar }: { cliente: ClienteApi; r: Rascunho; aoEnviar: (sim: boolean) => void }) {
  const [preparando, setPreparando] = useState(false);
  const [preparado, setPreparado] = useState<PreparadoPunir | null>(null);
  const [desfecho, setDesfecho] = useState<Desfecho | null>(null);
  const [, redesenhar] = useState(0);
  const [nomes, setNomes] = useState<Record<string, string> | null>(null);   // enviado: o andamento vale mesmo com erro
  const vivo = useRef(true);
  const enviou = useRef(false);
  const iniciou = useRef(false);
  const pedirRef = useRef<() => void>();
  useEffect(() => { vivo.current = true; return () => { vivo.current = false; }; }, []);
  // o que vai acontecer já está na tela: conferir as contas agora é parte do mesmo clique; só punir pede a confirmação
  useEffect(() => { if (!iniciou.current) { iniciou.current = true; pedirRef.current?.(); } }, []);
  const minhas = travasDe(cliente);
  const contas = [...r.contas.map((c) => c.entrada), ...(preparado?.resumo.linhas.map((l) => l.id) ?? [])];
  const trava = contas.map((c) => minhas.get(c)).find(Boolean);

  if (desfecho?.desligada) return <p className="texto-2" role="status">{PUNIR_DESLIGADO}</p>;
  if (trava) {
    return (
      <>
        <p className={trava.desfecho.erro ? "faixa-erro" : "texto-2"} role={trava.desfecho.erro ? "alert" : "status"}>{trava.desfecho.texto}</p>
        <Acompanhar cliente={cliente} caso={trava.caso} emVoo={trava.desfecho === ENVIADA} entradas={trava.letras}
                    alerta={r.modalidade === "alerta"} />
      </>
    );
  }

  const pedir = () => {
    if (preparando) return;
    setPreparando(true); setPreparado(null); setDesfecho(null);
    prepararPunicao(cliente, r).then(
      (p) => { if (vivo.current) { enviou.current = false; setPreparando(false); setPreparado(p); } },
      (e) => { if (vivo.current) { setPreparando(false); setDesfecho(erroAoPreparar(e)); } });
  };
  pedirRef.current = pedir;
  const gravar = () => {
    const p = preparado;
    if (!p?.token || enviou.current) return;
    enviou.current = true;
    const todas = [...p.resumo.linhas.map((l) => l.entrada), ...p.resumo.linhas.map((l) => l.id)];
    const letras = Object.fromEntries(p.resumo.linhas.map((l) => [l.letra, `${l.nick || "nick não lido"} (ID ${l.id})`]));
    const marcar = (d: Desfecho) => todas.forEach((c) => minhas.set(c, { desfecho: d, caso: p.corpo.caso, letras }));
    marcar(ENVIADA);
    aoEnviar(true);
    setNomes(letras);
    redesenhar((n) => n + 1);
    confirmar(cliente, { corpo: p.corpo, token: p.token }).then((d) => {
      aoEnviar(false);
      if (d.trava) marcar(d); else todas.forEach((c) => minhas.delete(c));
      if (vivo.current) { setPreparado(null); setDesfecho({ ...d }); redesenhar((n) => n + 1); }
    });
  };

  return (
    <>
      {preparando && <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Conferindo as contas no site...</p>}
      {desfecho && <p className="faixa-erro" role="alert">{desfecho.texto === DESLIGADA ? PUNIR_DESLIGADO : desfecho.texto}</p>}
      {!preparando && !preparado && desfecho && <div><button type="button" className="botao" onClick={pedir}>Conferir de novo</button></div>}
      {preparado && (
        <div role="region" aria-label="Conferência">
          <p className="texto-2">{preparado.resumo.nome} · ID de admin <span className="mono">{preparado.resumo.admin_id}</span> · lido ao vivo</p>
          {preparado.recente && <p className="semana-aviso" role="note">{preparado.recente}</p>}
          {r.textos.motivo_ban && <p className="texto-2">{ROTULO_BAN}: <b>{r.textos.motivo_ban}</b></p>}
          <table className="tabela">
            <thead><tr><th>Letra</th><th>Nick</th><th>ID GC</th><th>O que acontece</th></tr></thead>
            <tbody>
              {preparado.resumo.linhas.map((l) => (
                <tr key={l.letra}><td>{l.letra}</td><td>{l.nick || "Nick não lido"}</td><td className="mono">{l.id}</td><td>{l.acao}</td></tr>
              ))}
            </tbody>
          </table>
          <div className="caso-decidir">
            <span className="semana-aviso">Não pode ser desfeita.</span>
            <button type="button" className={r.modalidade === "alerta" ? "botao primario" : "botao perigo-cheio"} onClick={(e) => { if (e.detail < 2) gravar(); }}>
              {r.modalidade === "alerta" ? <><Send size={15} aria-hidden="true" />Enviar alerta agora</> : <><Gavel size={15} aria-hidden="true" />Confirmar e punir</>}</button>
          </div>
        </div>
      )}
      {nomes && desfecho && <Acompanhar cliente={cliente} caso={r.caso} emVoo={false} entradas={nomes} alerta={r.modalidade === "alerta"} />}
    </>
  );
}

const ESTADO_ALVO: Record<string, string> = {
  pendente: "Na fila", executando: "Executando", concluido: "Concluído", ignorado: "Ignorado", falhou: "Falhou", interrompido: "Interrompido",
};

/** O andamento DESTE rascunho (o de outro nunca aparece). Lê enquanto a confirmação não responde ou o robô roda. */
function Acompanhar({ cliente, caso, emVoo, entradas, alerta }: {
  cliente: ClienteApi; caso: string; emVoo: boolean; entradas: Record<string, string>; alerta: boolean;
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
