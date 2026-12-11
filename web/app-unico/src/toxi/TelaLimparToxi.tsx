import { Fragment, useMemo, useState , useRef } from "react";
import { LoaderCircle } from "lucide-react";
import type { ClienteApi } from "../api";
import { useCliente } from "../contexto";
import { useLeituraDaChave } from "../reports/dados";
import ParaChecar, { useRacismoSemLink } from "./ParaChecar";
import Resolver from "../reports/Resolver";
import TelaCheia from "../reports/TelaCheia";
import { feito, resumoDe, useConclusoes } from "../reports/feitos";
import CartaoReport from "../reports/CartaoReport";
import { lerPendentes, mensagemVivo, type Pendente } from "../reports/reportVivo";
import { Erro, Lendo } from "./comum";
import { CATEGORIAS, mensagemToxi, mensagemUltimo, toxicidade, type Categoria, type DoDia, type Report } from "./dados";
import { analisarDia, emCurso, iniciar, type CardAnalise, loginDrive, mensagemIniciar, mensagemParar, parar, pausar, staffGuardado, useLimpeza, type Limpeza } from "./limpeza";

// ToxiCleaner > Limpar Toxi, como no antigo: o último dia limpo da equipe, a data (vem com hoje) e o botão Limpar. Um
// clique em Limpar roda o motor no Python (um report por vez, com andamento e Parar) e, no fim, mostra os cards do dia.
// "Analisar" lê UM report ao vivo, só no clique; o report em revisão se resolve aqui mesmo (Resolver).

type Api = ReturnType<typeof toxicidade>;

export default function TelaLimparToxi() {
  const cliente = useCliente();
  const api = useMemo(() => (cliente ? toxicidade(cliente) : null), [cliente]);
  return (
    <div className="tela-hist">
      {api && cliente ? <Conteudo api={api} cliente={cliente} />
        : <p className="aviso-fonte" role="status">Sem conexão com o app.</p>}
    </div>
  );
}

/** "21/11/2026" <-> o valor do campo de data ("2026-11-21"). */
const paraCampo = (d: string) => d.split("/").reverse().join("-");
const doCampo = (v: string) => (/^\d{4}-\d{2}-\d{2}$/.test(v) ? v.split("-").reverse().join("/") : "");

const dois = (n: number) => String(n).padStart(2, "0");
/** "dd/mm/aaaa" de uma data local (nunca UTC: à noite o UTC já é o dia seguinte). */
export const diaDe = (d: Date) => `${dois(d.getDate())}/${dois(d.getMonth() + 1)}/${d.getFullYear()}`;
export function vizinho(dia: string, passo: number) {
  const [d, m, a] = dia.split("/").map(Number);
  return diaDe(new Date(a, m - 1, d + passo));
}

function UltimoLimpo({ api }: { api: Api }) {
  const lido = useLeituraDaChave(() => api.ultimo(), "ultimo", mensagemUltimo);
  if (lido.carregando) return <p className="texto-3">Lendo o último dia limpo da equipe...</p>;
  // falha nunca vira "não limpo": é o erro na tela
  if (lido.erro || !lido.dados) return <Erro texto={lido.erro ?? "Não consegui ler o último dia limpo."} />;
  const u = lido.dados;
  if (u.dia === null) return <p className="ultimo-limpo texto-2" role="status">A equipe ainda não registrou nenhum dia limpo.</p>;
  return (
    <div className="ultimo-limpo" role="status" aria-label="Último dia limpo">
      <span className="texto-2">Último dia limpo da equipe</span>
      <b>{u.dia}</b>
      <span className="texto-3 pequeno">{[u.por && `por ${u.por}`, u.quando && `em ${u.quando}`].filter(Boolean).join(" ")}</span>
    </div>
  );
}

function Conteudo({ api, cliente }: { api: Api; cliente: ClienteApi }) {
  const limpeza = useLimpeza(cliente);
  const l = limpeza.dados;
  const [escolhido, setEscolhido] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [aviso, setAviso] = useState("");
  const rodando = !!l && emCurso(l);
  const data = escolhido ?? (rodando ? l.data : null) ?? diaDe(new Date());
  // sem saber o andamento não se começa outra
  const pode = !!data && !!l && !rodando && !enviando;

  const limpar = () => {
    if (!pode) return;
    setEnviando(true); setAviso("");
    staffGuardado(cliente)
      .then((staff) => {
        if (!staff) { setAviso("Seu nome não está guardado: salve em Configurações > Garga (Equipe)."); return undefined; }
        return iniciar(cliente, data, staff);
      })
      .catch((e) => setAviso(mensagemIniciar(e)))
      .finally(() => { setEnviando(false); limpeza.reler(); });
  };
  const analisar = () => {
    if (!pode) return;
    setEnviando(true); setAviso("");
    analisarDia(cliente, data).catch(() => setAviso("Não consegui começar a análise. Nada foi gravado."))
      .finally(() => { setEnviando(false); limpeza.reler(); });
  };
  const pedirParada = () => {
    setAviso("");
    parar(cliente).catch((e) => setAviso(mensagemParar(e))).finally(limpeza.reler);
  };

  const pedirPausa = (retomar: boolean) => {
    setAviso("");
    pausar(cliente, retomar).catch(() => setAviso(retomar ? "Não consegui retomar." : "Não consegui pausar.")).finally(limpeza.reler);
  };

  return (
    <div className="limpar-grade">
      <aside className="limpar-lateral"><ParaChecar cliente={cliente} /></aside>
      <div className="limpar-principal">
      {/* relê quando uma limpeza termina */}
      <UltimoLimpo key={l?.estado === "terminou" ? `fim|${l.data}|${limpeza.vez}` : "inicial"} api={api} />
      {/* Enter no campo da data não faz nada: só o clique em Limpar grava no site */}
      <form className="linha-dia" onSubmit={(e) => e.preventDefault()}>
        <button type="button" className="botao" aria-label="Dia anterior" disabled={!data} onClick={() => setEscolhido(vizinho(data, -1))}>‹</button>
        <label>Dia
          <input type="date" className="campo" value={data ? paraCampo(data) : ""} onChange={(e) => setEscolhido(doCampo(e.target.value))} />
        </label>
        <button type="button" className="botao" aria-label="Dia seguinte" disabled={!data} onClick={() => setEscolhido(vizinho(data, 1))}>›</button>
        <button type="button" className="botao primario" disabled={!pode} onClick={limpar}>Limpar</button>
        <button type="button" className="botao" disabled={!pode} onClick={analisar}
                title="Só lê os reports do site deste dia. Não grava nem notifica.">Analisar</button>
      </form>
      {aviso && <Erro texto={aviso} />}
      {limpeza.erro ? <Erro texto="Não consegui ler o andamento da limpeza." />
        : !l ? <Lendo /> : <Andamento l={l} aoParar={pedirParada} aoPausar={pedirPausa} />}
      {l?.drive_sem_login && (
        <div className="caso-decidir" role="status" aria-label="Login do Google Drive">
          <span>Faça o login no Google do Drive para conferir provas em link do Drive. Sem isso, o report vai para revisão manual.</span>
          <button type="button" className="botao" disabled={rodando} title={rodando ? "Disponível quando a limpeza acabar" : undefined}
                  onClick={() => { setAviso(""); loginDrive(cliente).catch(() => setAviso("Não consegui abrir a tela de login.")).finally(limpeza.reler); }}>
            Abrir login do Google
          </button>
        </div>
      )}
      {l?.analise && (!escolhido || escolhido === l.data) && <Analise cards={l.cards ?? []} data={l.data ?? ""} cliente={cliente} rodando={rodando} />}
      {l && !l.analise && (l.estado === "terminou" || l.estado === "parou" || (rodando && l.feitos > 0)) && l.data && (!escolhido || escolhido === l.data)
        && <DoDiaEscolhido rodada={l.reports} rodando={rodando} key={`${l.data}|${limpeza.vez}`} versao={`${l.estado}|${l.feitos}`} api={api} cliente={cliente} data={l.data} />}
      </div>
    </div>
  );
}

// códigos de app_unico/limpar_toxi_job.py; outro texto aparece como veio
const MOTIVOS_LIMPEZA: Record<string, string> = {
  leitura_falhou: "Não consegui ler os reports do dia.", parado_pelo_staff: "Parada pedida por você.",
  sem_resposta: "Um report ficou sem resposta: confira no site.", lote_falhou: "O motor de limpeza falhou.", incerta: "",
};
const reports = (n: number) => `${n} ${n === 1 ? "report" : "reports"}`;

function Andamento({ l, aoParar, aoPausar }: { l: Limpeza; aoParar: () => void; aoPausar: (retomar: boolean) => void }) {
  if (l.estado === "parado") return null;
  if (emCurso(l)) {
    return (
      <div className="caso-decidir" role="status" aria-label="Limpeza em andamento">
        {l.estado !== "pausado" && <LoaderCircle size={15} className="girando" aria-hidden="true" />}
        <span>{l.estado === "pausado" ? "Pausado" : l.analise ? "Analisando" : "Limpando"} {l.data}: {reports(l.feitos)} {l.feitos === 1 ? "feito" : "feitos"}.</span>
        {l.estado !== "parando" ? <>
          <button type="button" className="botao" onClick={() => aoPausar(l.estado === "pausado")}>{l.estado === "pausado" ? "Retomar" : "Pausar"}</button>
          <button type="button" className="botao" onClick={aoParar}>Parar</button>
        </> : <span className="texto-2">Parando ao fim do report atual.</span>}
      </div>
    );
  }
  const dito = l.motivo ? MOTIVOS_LIMPEZA[l.motivo] ?? l.motivo : "";
  const motivo = dito ? ` ${dito}` : "";
  if (l.analise) {
    const texto = `Análise de ${l.data}: ${reports(l.feitos)}. Nada foi gravado.${motivo}`;
    return l.estado === "terminou" ? <p className="texto-2" role="status">{texto}</p> : <Erro texto={texto} />;
  }
  if (l.estado === "terminou") {
    return (
      <>
        <p className="texto-2" role="status">Limpeza de {l.data} concluída: {reports(l.feitos)}.</p>
        {l.ultimo_dia_gravado === false && <Erro texto="A limpeza foi feita, mas o último dia limpo não foi gravado na equipe." />}
      </>
    );
  }
  if (l.estado === "incerta") {
    return <Erro texto={`Resultado incerto na limpeza de ${l.data}, depois de ${reports(l.feitos)}: confira no site, não repita.${motivo}`} />;
  }
  if (l.estado === "parou") return <Erro texto={`A limpeza de ${l.data} parou depois de ${reports(l.feitos)}. Os seguintes não rodaram.${motivo}`} />;
  return <Erro texto={`A limpeza de ${l.data} não começou.${motivo}`} />;
}

const GRUPOS = { valido: ["Válido", "valido"], invalido: ["Inválido", "invalido"], revisao: ["Revisão manual", "revisao"] } as const;

/** Os reports do SITE analisados: nada aqui grava; o staff resolve um a um no site. */
function Analise({ cards, data, cliente, rodando }: { cards: CardAnalise[]; data: string; cliente: ClienteApi; rodando: boolean }) {
  const [aberto, setAberto] = useState<Pendente | null>(null);   // um report por vez
  const conclusoes = useConclusoes(cliente, cards.map((c) => c.numero), aberto ? 1 : 0);
  if (!cards.length) return null;
  return (
    <section className="toxi-dia" aria-label={`Análise dos reports do site de ${data}`}>
      <h3 className="hist-titulo">Reports do site (análise)</h3>
      {rodando && <p className="semana-aviso" role="note">{ROBO_RODANDO}</p>}
      <ul className="cards-report">
        {cards.map((c) => (
          <Fragment key={c.numero}>
          <CartaoReport cliente={cliente} numero={c.numero} categoria={GRUPOS[c.grupo][1]} situacao={GRUPOS[c.grupo][0]} motivo={c.motivo} feito={conclusoes[c.numero] ? resumoDe(conclusoes[c.numero]) : !!c.caso && feito(cliente, c.caso)}
            aoClicar={c.caso ? () => setAberto((a) => (a?.caso === c.caso ? null : { numero: c.numero, caso: c.caso!, grupo: "analise" })) : undefined}
            acoes={c.caso && (
              <button type="button" className="botao primario" aria-label={`Analisar o report ${c.numero}`} aria-expanded={aberto?.caso === c.caso}
                      onClick={() => setAberto((a) => (a?.caso === c.caso ? null : { numero: c.numero, caso: c.caso!, grupo: "analise" }))}>
                Analisar
              </button>
            )} />
          </Fragment>
        ))}
      </ul>
      {aberto && (
        <TelaCheia cliente={cliente} atual={aberto} aoTrocar={setAberto} aoVoltar={() => setAberto(null)}
                   itens={cards.filter((c) => c.caso).map((c) => ({ numero: c.numero, caso: c.caso!, grupo: "analise" as const }))} />
      )}
    </section>
  );
}

/** Só os reports desta rodada, com as contagens deles: o que rodadas anteriores guardaram no mesmo dia fica de fora. */
function soDaRodada(d: DoDia, rodada?: string[]): DoDia {
  if (!rodada) return d;
  const reports = d.reports.filter((r) => rodada.includes(r.numero));
  const porCategoria: DoDia["porCategoria"] = {};
  for (const r of reports) porCategoria[r.categoria] = (porCategoria[r.categoria] ?? 0) + 1;
  return { ...d, reports, porCategoria, total: reports.length, revisao: porCategoria.revisao ?? 0, semNumero: 0 };
}

const ROBO_RODANDO = "O robô ainda está rodando: dá para abrir, ler e preencher; gravar libera quando ele terminar ou for parado.";

function DoDiaEscolhido({ api, cliente, data, rodada, versao, rodando }: {
  api: Api; cliente: ClienteApi; data: string; rodada?: string[]; versao?: string; rodando?: boolean;
}) {
  const lido = useLeituraDaChave(() => api.dia(data), `${data}|${versao ?? ""}`, mensagemToxi);
  const ultimo = useRef<DoDia>();                   // relendo: a lista e o report aberto continuam na tela
  if (lido.dados) ultimo.current = lido.dados;
  if (lido.erro) return <Erro texto={lido.erro} />;
  if (!ultimo.current) return <Lendo />;
  return <>{rodando && <p className="semana-aviso" role="note">{ROBO_RODANDO}</p>}<Reports d={soDaRodada(ultimo.current, rodada)} cliente={cliente} /></>;
}

function Reports({ d, cliente }: { d: DoDia; cliente: ClienteApi }) {
  const [filtro, setFiltro] = useState<Categoria | "todos" | "racismo">("todos");
  const racismo = useRacismoSemLink(cliente);
  const [aberto, setAberto] = useState("");                // id do caso que está sendo resolvido
  const [analise, setAnalise] = useState<Pendente | null>(null);   // um report por vez
  // quais seguem pendentes no site (do que está salvo neste PC; não abre navegador). Falhou: sem "Analisar" e com aviso
  const pendentes = useLeituraDaChave(() => lerPendentes(cliente, d.data), `pendentes|${d.data}|${d.total}`, mensagemVivo);
  const fechar = () => { setAberto(""); setAnalise(null); };
  const [recolhida, setRecolhida] = useState(false);
  const conclusoes = useConclusoes(cliente, (pendentes.dados ?? []).map((x) => x.numero), analise ? 1 : 0);
  const n = (c: Categoria) => d.porCategoria[c] ?? 0;
  // placar do antigo: "passou" = válidos + revisão manual (o robô não invalidou)
  const passou = n("valido") + n("revisao");
  const invalidos = n("hack") + n("smurf") + n("hacksmurf") + n("invalido");
  const nRacismo = d.reports.filter((r) => racismo.has(r.numero)).length;
  const filtros: [Categoria | "todos" | "racismo", string, number][] = [["todos", "Todos", d.total],
    ...CATEGORIAS.filter(([c]) => c !== "erro" || n(c)).map(([c, t]): [Categoria, string, number] => [c, t, n(c)]),
    ...(nRacismo ? [["racismo", "🚩 Racismo sem link", nRacismo] as ["racismo", string, number]] : [])];
  const mostrar = filtro === "todos" ? d.reports : filtro === "racismo" ? d.reports.filter((r) => racismo.has(r.numero)) : d.reports.filter((r) => r.categoria === filtro);
  if (!d.total) return <p className="aviso-fonte" role="status">Nenhum report salvo em {d.data} neste PC.</p>;
  return (
    <section className="toxi-dia" aria-label={`Reports de ${d.data}`}>
      <div className="placar">
        <div title="Reports que passaram: válidos e revisão manual"><span className="texto-2">Válidos</span><b className="cat-valido">{passou}</b></div>
        <div title="Todos os reports invalidados pelo robô"><span className="texto-2">Inválidos</span><b className="cat-hack">{invalidos}</b></div>
      </div>
      <div className="detalhe-topo">
        <h3 className="hist-titulo">Reports do dia</h3>
        <button type="button" className="botao" aria-expanded={!recolhida} onClick={() => { fechar(); setRecolhida((r) => !r); }}>
          {recolhida ? "Mostrar a lista" : "Recolher a lista"}
        </button>
      </div>
      {!recolhida && <>
      <div className="abas filtros" role="tablist" aria-label="Mostrar somente">
        {filtros.map(([c, t, q]) => (
          <button key={c} type="button" role="tab" aria-selected={c === filtro} className={c === filtro ? "aba atual" : "aba"}
                  onClick={() => { fechar(); setFiltro(c); }}>{t} {q}</button>
        ))}
      </div>
      {d.semNumero > 0 && <Erro texto={`${d.semNumero === 1 ? "1 report ficou" : `${d.semNumero} reports ficaram`} fora da lista (as contagens incluem): não li o número. Confira no site.`} />}
      {pendentes.erro && <Erro texto={`Sem "Analisar": não sei quais reports seguem pendentes. ${pendentes.erro}`} />}
      {mostrar.length === 0 ? (filtro === "todos" ? d.total : filtro === "racismo" ? nRacismo : n(filtro)) === 0 && <p className="texto-3">Nenhum report nesta categoria.</p> : (
        <ul className="cards-report">
          {mostrar.map((r) => {
            const p = pendentes.dados?.find((x) => x.numero === r.numero);
            return (
              <Fragment key={r.numero}>
                <Cartao cliente={cliente} r={r} racismo={racismo.has(r.numero)} concluido={conclusoes[r.numero] ? resumoDe(conclusoes[r.numero]) : !!p && feito(cliente, p.caso)} aberto={!!r.caso && r.caso === aberto} analisando={!!p && analise?.caso === p.caso}
                        aoResolver={() => { setAnalise(null); setAberto((a) => (a === r.caso ? "" : r.caso!)); }}
                        aoAnalisar={p && (() => { setAberto(""); setAnalise((a) => (a?.caso === p.caso ? null : p)); })} />
                {r.caso && r.caso === aberto && (
                  <li className="card-resolver">
                    <Resolver key={r.caso} cliente={cliente} pedido={{ caso: r.caso, numero: r.numero }} aoFechar={() => setAberto("")} />
                  </li>
                )}
              </Fragment>
            );
          })}
        </ul>
      )}
      </>}
      {analise && (
        <TelaCheia cliente={cliente} atual={analise} aoTrocar={setAnalise} aoVoltar={() => setAnalise(null)}
                   itens={pendentes.dados ?? [analise]} />
      )}
    </section>
  );
}

function Cartao({ cliente, r, racismo, concluido, aberto, analisando, aoResolver, aoAnalisar }: {
  cliente: ClienteApi; r: Report; racismo?: boolean; concluido: boolean | string; aberto: boolean; analisando: boolean; aoResolver: () => void; aoAnalisar?: () => void;
}) {
  return (
    <CartaoReport cliente={cliente} numero={r.numero} categoria={r.categoria} situacao={r.situacao} motivo={r.motivo} hora={r.hora} feito={concluido}
      aviso={<>{racismo && <span className="selo-racismo">🚩 RACISMO SEM LINK: passou como válido, conferir à mão</span>}
        {r.categoria === "erro" && !r.motivo.includes("Não sei se gravou") && <span className="pequeno">Não foi salvo: se seguir pendente no site, o Limpar tenta de novo.</span>}</>}
      acoes={<>
        {aoAnalisar && (
          <button type="button" className="botao" aria-label={`Analisar o report ${r.numero}`} aria-expanded={analisando} onClick={aoAnalisar}>
            Analisar
          </button>
        )}
        {r.em_revisao && (
          <button type="button" className="botao" aria-label={`Resolver o report ${r.numero}`} aria-expanded={aberto} onClick={aoResolver}>
            Resolver
          </button>
        )}
      </>} />
  );
}
