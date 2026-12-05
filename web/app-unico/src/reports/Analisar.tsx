import { useEffect, useRef, useState } from "react";
import { LoaderCircle, X } from "lucide-react";
import type { ClienteApi } from "../api";
import { CONFIRMACAO, DESLIGADA, LIMITE_DADO, RESULTADOS, confirmar, erroAoPreparar, type Desfecho } from "./acaoReal";
import PassosReais, { ENVIADA, travasDe } from "./PassosReais";
import {
  lerAoVivo, mensagemVivo, prepararResultado, type CorpoResultado, type Pagina, type Pendente, type PreparadoResultado,
} from "./reportVivo";

// "Analisar" UM report do dia (B4): a leitura ao vivo (só porque o staff clicou) e, com o report pendente, gravar só o
// Resultado ou punir, sempre em dois passos. O report em revisão se pune no "Resolver"; o aprovado, aqui mesmo.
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

export default function Analisar({ cliente, pendente, aoFechar }: { cliente: ClienteApi; pendente: Pendente; aoFechar: () => void }) {
  const [lido, setLido] = useState<{ pagina?: Pagina; erro?: string }>({});
  useEffect(() => {
    let vivo = true;
    ler(cliente, pendente).then((pagina) => { if (vivo) setLido({ pagina }); },
                                (e) => { if (vivo) setLido({ erro: e === OUTRA ? OUTRA : mensagemVivo(e) }); });
    return () => { vivo = false; };
  }, [cliente, pendente.caso]);   // eslint-disable-line react-hooks/exhaustive-deps
  const p = lido.pagina;
  return (
    <article className="detalhe resolver" aria-label="Análise do report">
      <div className="detalhe-topo">
        <h3>Report {pendente.numero}</h3>
        <button type="button" className="botao" onClick={aoFechar}><X size={14} aria-hidden="true" />Fechar</button>
      </div>
      {lido.erro ? <p className="faixa-erro" role="alert">{lido.erro}</p>
        : !p ? <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo o site...</p>
        : (
          <>
            <Leitura p={p} />
            {p.situacao === "resolvido" ? <p className="faixa-erro" role="alert">Já resolvido no site: nada a fazer.</p>
              : p.situacao === "duvida" ? <p className="faixa-erro" role="alert">Não deu para ter certeza de que segue pendente. Confira no site.</p>
              : (
                <>
                  <Resultado cliente={cliente} pagina={p} />
                  {pendente.grupo === "aprovados" && !travasDe(cliente).has(p.caso) && (
                    <PassosReais cliente={cliente} caso={{ caso: p.caso, numero: p.numero, estado: "ok", letras: p.jogadores.map((j) => j.letra) }} />
                  )}
                </>
              )}
            {pendente.grupo === "revisao" && <p className="texto-3 pequeno">Para punir, use Resolver neste report.</p>}
          </>
        )}
    </article>
  );
}

function Leitura({ p }: { p: Pagina }) {
  const partes = [p.tipo, p.modo_jogo, p.partida && `partida ${p.partida}`].filter(Boolean).join(" · ");
  return (
    <>
      <p className="texto-3 pequeno">Lido no site às {p.lido_em}{partes ? ` · ${partes}` : ""}</p>
      <table className="tabela">
        <thead><tr><th>Letra</th><th>Nick</th><th>ID GC</th></tr></thead>
        <tbody>
          {p.jogadores.map((j) => <tr key={j.letra}><td>{j.letra}</td><td>{j.nick || "Nick não lido"}</td><td className="mono">{j.id}</td></tr>)}
        </tbody>
      </table>
      <p className="texto-2 pequeno">Denunciante: {p.reportante.nick || "nick não lido"} <span className="mono">{p.reportante.id}</span></p>
      {p.descricao && <p className="texto-cru">{p.descricao}</p>}
      {/* texto, nunca link: o endereço vem do report e ninguém o conferiu */}
      {p.links.length > 0 ? <ul className="semana-provas mono">{p.links.map((u, i) => <li key={`${i}-${u}`}>{u}</li>)}</ul>
        : <p className="texto-2 pequeno texto-cru">Provas: {p.provas || "nenhuma"}</p>}
    </>
  );
}

function Resultado({ cliente, pagina }: { cliente: ClienteApi; pagina: Pagina }) {
  const [decisao, setDecisao] = useState<"" | CorpoResultado["decisao"]>("");
  const [staff, setStaff] = useState("");
  const [obs, setObs] = useState("");
  const [preparando, setPreparando] = useState(false);
  const [preparado, setPreparado] = useState<PreparadoResultado | null>(null);
  const [entendi, setEntendi] = useState(false);
  const [desfecho, setDesfecho] = useState<Desfecho | null>(null);
  const vez = useRef(0);
  const enviou = useRef(false);
  const minhas = travasDe(cliente);
  const trava = minhas.get(pagina.caso);

  if (desfecho?.desligada) return <p className="texto-2" role="status">{DESLIGADA}</p>;
  if (trava) return <p className={trava.erro ? "faixa-erro" : "texto-2"} role={trava.erro ? "alert" : "status"}>{trava.texto}</p>;

  const descartar = () => { vez.current += 1; setPreparando(false); setPreparado(null); setEntendi(false); setDesfecho(null); };
  const pedir = () => {
    if (!decisao || !staff.trim()) return;
    descartar();
    const n = vez.current;
    setPreparando(true);
    const corpo: CorpoResultado = { tipo: "toxi.resultado", caso: pagina.caso, decisao,
      letras: pagina.jogadores.map((j) => j.letra), dados: { staff, obs } };
    prepararResultado(cliente, pagina, corpo).then(
      (x) => { if (n === vez.current) { enviou.current = false; setPreparando(false); setPreparado(x); } },
      (e) => { if (n === vez.current) { setPreparando(false); setDesfecho(erroAoPreparar(e)); } });
  };
  const gravar = () => {
    const x = preparado;
    if (!x?.token || enviou.current) return;
    if (minhas.has(pagina.caso)) { setPreparado(null); return; }  // o mesmo report já foi enviado pela punição
    enviou.current = true;
    minhas.set(pagina.caso, ENVIADA);
    setPreparado(null); setEntendi(false);
    confirmar(cliente, { corpo: x.corpo, token: x.token }).then((d) => {
      if (d.trava) minhas.set(pagina.caso, d); else minhas.delete(pagina.caso);
      setDesfecho({ ...d });
    });
  };

  return (
    <section className="caso-real caso-acao" aria-label="Resultado sem punição">
      <h3 className="hist-titulo">Resultado sem punição</h3>
      <div className="caso-decidir">
        <label>Resultado
          <select value={decisao} onChange={(e) => { descartar(); setDecisao(e.target.value as typeof decisao); }}>
            <option value="">Escolha</option>
            {RESULTADOS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
          </select>
        </label>
        <label>Staff<input className="caso-campo" maxLength={LIMITE_DADO} autoComplete="off" value={staff}
                           onChange={(e) => { descartar(); setStaff(e.target.value); }} /></label>
        <label>Observação<input className="caso-campo largo" maxLength={LIMITE_DADO} autoComplete="off" value={obs}
                                onChange={(e) => { descartar(); setObs(e.target.value); }} /></label>
        <button type="button" className="botao" disabled={!decisao || !staff.trim() || preparando} onClick={pedir}>Preparar</button>
      </div>
      {preparando && <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo o site...</p>}
      {desfecho && <p className="faixa-erro" role="alert">{desfecho.texto}</p>}
      {preparado && (
        <div role="region" aria-label="Conferência">
          <p className="texto-2">Report {preparado.resumo.numero} · gravar <b>{preparado.resumo.resultado}</b></p>
          {preparado.resumo.comentario && <p className="texto-cru texto-2">{preparado.resumo.comentario}</p>}
          <p className="texto-3 pequeno">{preparado.resumo.letras.map((l) => `${l.letra}: ${l.nick || "nick não lido"} (ID ${l.id})`).join(" · ")}</p>
          {preparado.token === null
            ? <p className="faixa-erro" role="alert">Bloqueado: os jogadores da página não batem com os salvos. Nada a confirmar.</p>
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
