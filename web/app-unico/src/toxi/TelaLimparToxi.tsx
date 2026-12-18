import { Fragment, useEffect, useMemo, useState, useRef } from "react";
import { Check, Download, ExternalLink, LoaderCircle } from "lucide-react";
import { CartaoFinal, cartoes } from "../reports/cartaoFinal";
import type { ClienteApi } from "../api";
import { useCliente } from "../contexto";
import { useLeituraDaChave } from "../reports/dados";
import ParaChecar, { useRacismoSemLink } from "./ParaChecar";
import Resolver from "../reports/Resolver";
import TelaCheia from "../reports/TelaCheia";
import Analisar from "../reports/Analisar";
import { Aviso } from "../replay/Fila";
import { replay, usePedido } from "../replay/dados";
import "./analise.css";
import { feito, resumoDe, useConclusoes } from "../reports/feitos";
import CartaoReport from "../reports/CartaoReport";
import { lerPendentes, mensagemVivo, type Pendente } from "../reports/reportVivo";
import { Erro, Lendo } from "./comum";
import { CATEGORIAS, mensagemToxi, mensagemUltimo, toxicidade, type Categoria, type DoDia, type Report } from "./dados";
import { abrirReport, analisarDia, emCurso, iniciar, type CardAnalise, loginDrive, mensagemIniciar, mensagemParar, parar, pausar, staffGuardado, useLimpeza, type Limpeza } from "./limpeza";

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
  if (lido.erro === "") return null;                  // a equipe não tem esse dado: não há o que mostrar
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
  // dia já limpo (ou sendo limpo) nesta tela: Analisar não lê o site de novo, só mostra os válidos que o robô já separou
  const temLimpeza = !!l && !l.analise && !!l.data && l.data === data && !enviando
    && (l.estado === "terminou" || l.estado === "parou" || (rodando && l.feitos > 0));
  const [foco, setFoco] = useState(0);
  const analisar = () => {
    if (temLimpeza) { setFoco((n) => n + 1); return; }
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
        <button type="button" className="botao" disabled={!pode && !temLimpeza} onClick={analisar}
                title={temLimpeza ? "Mostra os válidos que a limpeza já separou. Não lê o site de novo."
                  : "Só lê os reports do site deste dia. Não grava nem notifica."}>Analisar</button>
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
        && <DoDiaEscolhido foco={foco} rodada={l.reports} rodando={rodando} key={`${l.data}|${limpeza.vez}`} versao={`${l.estado}|${l.feitos}`} api={api} cliente={cliente} data={l.data} />}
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

/** Os reports do SITE analisados: nada aqui grava; o staff resolve um a um. Lista à esquerda e o report aberto à direita, na mesma tela. */
type Filtro = "Pendentes" | "Todos" | "Concluídos" | "Sem demo";
const FILTROS: Filtro[] = ["Pendentes", "Todos", "Concluídos", "Sem demo"];

function Analise({ cards, data, cliente, rodando }: { cards: CardAnalise[]; data: string; cliente: ClienteApi; rodando: boolean }) {
  const [aberto, setAberto] = useState<Pendente | null>(null);   // um report por vez
  const [filtro, setFiltro] = useState<Filtro>("Todos");
  const [vez, setVez] = useState(0);
  const naTela = useRef(""); naTela.current = aberto?.caso ?? "";
  const conclusoes = useConclusoes(cliente, cards.map((c) => c.numero), vez);
  const baixar = usePedido();
  const motor = useMemo(() => replay(cliente), [cliente]);
  const [qual, setQual] = useState("");                  // ID do report cuja demo o staff quer, com ou sem prova
  const [recusa, setRecusa] = useState("");
  if (!cards.length) return null;
  const pronto = (c: CardAnalise) => !!conclusoes[c.numero] || (!!c.caso && feito(cliente, c.caso));
  const semDemo = cards.filter((c) => c.sem_demo && !pronto(c));
  const partidasSemDemo = [...new Set(semDemo.map((c) => c.partida).filter((x): x is string => !!x))];
  const mostrar = cards.filter((c) => filtro === "Todos" || (filtro === "Pendentes" && !pronto(c)) || (filtro === "Concluídos" && pronto(c))
    || (filtro === "Sem demo" && !!c.sem_demo));
  const baixarDoReport = () => {
    const id = qual.trim().replace(/^#/, ""), c = cards.find((x) => x.numero === id);
    setRecusa(!c ? "Esse report não está nesta lista." : !c.partida ? "Esse report não tem partida para baixar." : "");
    if (c?.partida) baixar.pedir(() => motor.mandar("gerar", { partidas: [c.partida!], transcrever: false }),
      `A demo do report #${id} entrou na fila do Replay. Acompanhe na tela Partida.`);
  };
  const abrir = (c: CardAnalise) => { if (c.caso) setAberto({ numero: c.numero, caso: c.caso, grupo: "analise" }); };
  const itens = cards.filter((c) => c.caso).map((c) => ({ numero: c.numero, caso: c.caso!, grupo: "analise" as const }));
  // gravou sem erro: já abre o próximo, a não ser que o staff tenha ido para outro report enquanto gravava
  const concluiu = (caso: string) => { setVez((n) => n + 1); if (naTela.current === caso) proximo(); };
  const proximo = () => {
    const i = aberto ? itens.findIndex((p) => p.caso === aberto.caso) : -1;
    const outro = [...itens.slice(i + 1), ...itens.slice(0, Math.max(i, 0))].find((p) => !pronto(cards.find((c) => c.caso === p.caso)!));
    if (outro) setAberto(outro);
  };
  return (
    <section className="toxi-dia" aria-label={`Análise dos reports do site de ${data}`}>
      <h3 className="hist-titulo">Reports do site (análise)</h3>
      {rodando && <p className="semana-aviso" role="note">{ROBO_RODANDO}</p>}
      {partidasSemDemo.length > 0 && (
        <div className="an-aviso" role="note">
          <span className="an-aviso-icone" aria-hidden="true"><Download size={18} /></span>
          <div><b>{partidasSemDemo.length} {partidasSemDemo.length === 1 ? "partida sem demo" : "partidas sem demo"}</b>
            <small>Reports sem prova: baixe para ver o replay antes de decidir.</small></div>
          <button type="button" className="botao an-baixar" disabled={baixar.ocupado}
                  onClick={() => baixar.pedir(() => motor.mandar("gerar", { partidas: partidasSemDemo, transcrever: false }),
                    `${partidasSemDemo.length} ${partidasSemDemo.length === 1 ? "partida entrou" : "partidas entraram"} na fila do Replay. Acompanhe na tela Partida.`)}>
            Baixar {partidasSemDemo.length === 1 ? "a demo" : `as ${partidasSemDemo.length} demos`}
          </button>
        </div>
      )}
      <form className="caso-decidir" onSubmit={(e) => { e.preventDefault(); baixarDoReport(); }}>
        <input className="campo mono" aria-label="ID do report para baixar a demo" placeholder="ID do report" inputMode="numeric" maxLength={12}
               value={qual} onChange={(e) => { setQual(e.target.value); setRecusa(""); }} />
        <button type="submit" className="botao" disabled={baixar.ocupado || !qual.trim()}>Baixar demo deste report</button>
      </form>
      {recusa && <p className="semana-aviso" role="status">{recusa}</p>}
      <Aviso aviso={baixar.aviso} />
      <div className="an-grade">
        <nav className="an-lista" aria-label="Reports analisados">
          <div className="an-filtros" role="group" aria-label="Filtrar a lista">
            {FILTROS.map((f) => (
              <button key={f} type="button" className="botao" aria-pressed={f === filtro} onClick={() => setFiltro(f)}>
                {f}{f === "Sem demo" && <small>{cards.filter((c) => c.sem_demo).length}</small>}
              </button>
            ))}
          </div>
          {mostrar.length === 0 && <p className="texto-3 pequeno an-vazio">Nenhum report neste filtro.</p>}
          {mostrar.map((c) => {
            const ok = pronto(c);
            const atual = aberto?.numero === c.numero;
            if (!c.caso) {                       // sem como responder aqui: só abre no site
              return (
                <div key={c.numero} className={`an-item ${c.grupo}`}>
                  <span className="num mono">#{c.numero}</span>
                  <span className="tag">{GRUPOS[c.grupo][0]}</span>
                  <button type="button" className="botao" aria-label={`Abrir o report ${c.numero} no site`} title="Abrir no site"
                          onClick={() => { abrirReport(cliente, c.numero).catch(() => {}); }}><ExternalLink size={14} aria-hidden="true" /></button>
                </div>
              );
            }
            return (
              <button key={c.numero} type="button" aria-current={atual || undefined}
                      className={`an-item ${c.grupo}${c.sem_demo && !ok ? " sem-demo" : ""}${ok ? " feito" : ""}`}
                      aria-label={`Analisar o report ${c.numero}`} onClick={() => abrir(c)}>
                <span className="num mono">#{c.numero}</span>
                <span className="texto-3 pequeno">{conclusoes[c.numero] ? resumoDe(conclusoes[c.numero]) : ""}</span>
                <span className="tag">{ok ? "✓ feito" : c.sem_demo ? "sem demo" : GRUPOS[c.grupo][0]}</span>
              </button>
            );
          })}
        </nav>
        <div className="an-detalhe" key={aberto?.caso ?? "nenhum"}>
          {aberto && conclusoes[aberto.numero] ? (
            <article className="detalhe resolver" aria-label="Report concluído">   {/* respondido (aqui ou em outro PC): mostra o que foi dado, sem ler o site */}
              <h3>Report {aberto.numero}</h3>
              <p><Check size={16} aria-hidden="true" /> {resumoDe(conclusoes[aberto.numero])}</p>
              {cartoes.get(aberto.caso) && <CartaoFinal c={cartoes.get(aberto.caso)!} />}
              <button type="button" className="botao primario" onClick={proximo}>Próximo report</button>
            </article>
          ) : aberto ? <Analisar key={aberto.caso} cliente={cliente} pendente={aberto} aoFechar={() => setAberto(null)} aoConcluir={() => concluiu(aberto.caso)} aoProximo={proximo} rotuloConcluir="Concluir e ir para o próximo" />
            : <p className="texto-3 an-vazio">Clique em um report da lista para analisar aqui mesmo.</p>}
        </div>
      </div>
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

function DoDiaEscolhido({ api, cliente, data, rodada, versao, rodando, foco }: {
  api: Api; cliente: ClienteApi; data: string; rodada?: string[]; versao?: string; rodando?: boolean; foco?: number;
}) {
  const lido = useLeituraDaChave(() => api.dia(data), `${data}|${versao ?? ""}`, mensagemToxi);
  const ultimo = useRef<DoDia>();                   // relendo: a lista e o report aberto continuam na tela
  if (lido.dados) ultimo.current = lido.dados;
  if (lido.erro) return <Erro texto={lido.erro} />;
  if (!ultimo.current) return <Lendo />;
  return <>{rodando && <p className="semana-aviso" role="note">{ROBO_RODANDO}</p>}<Reports d={soDaRodada(ultimo.current, rodada)} cliente={cliente} foco={foco} /></>;
}

function Reports({ d, cliente, foco }: { d: DoDia; cliente: ClienteApi; foco?: number }) {
  const [filtro, setFiltro] = useState<Categoria | "todos" | "racismo">("todos");
  const racismo = useRacismoSemLink(cliente);
  const [aberto, setAberto] = useState("");                // id do caso que está sendo resolvido
  const [analise, setAnalise] = useState<Pendente | null>(null);   // um report por vez
  // quais seguem pendentes no site (do que está salvo neste PC; não abre navegador). Falhou: sem "Analisar" e com aviso
  const pendentes = useLeituraDaChave(() => lerPendentes(cliente, d.data), `pendentes|${d.data}|${d.total}`, mensagemVivo);
  const fechar = () => { setAberto(""); setAnalise(null); };
  const [recolhida, setRecolhida] = useState(false);
  useEffect(() => {                                    // botão Analisar do topo: mostra só os válidos, sem ler o site de novo
    if (!foco) return;
    setAberto(""); setAnalise(null); setRecolhida(false); setFiltro("valido");
  }, [foco]);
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
      aviso={<>{racismo && <span className="selo-racismo">🚩 racismo sem link</span>}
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
