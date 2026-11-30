import { Fragment, useMemo, useState } from "react";
import type { ClienteApi } from "../api";
import { useCliente } from "../contexto";
import { useLeituraDaChave } from "../reports/dados";
import Resolver from "../reports/Resolver";
import Analisar from "../reports/Analisar";
import { lerPendentes, mensagemVivo, type Pendente } from "../reports/reportVivo";
import { Atualizar, Erro, Lendo } from "./comum";
import Lote from "./Lote";
import { CATEGORIAS, mensagemToxi, mensagemUltimo, toxicidade, type Categoria, type DoDia, type Report } from "./dados";

// ToxiCleaner > Limpar Toxi, SÓ LEITURA: o último dia limpo da equipe, o seletor de dia e os cards de UM dia (o que o
// robô já salvou), como a lista "Reports da sessão" antiga.
// Abrir a tela não limpa nem abre navegador. "Analisar" lê UM report ao vivo, só no clique (hoje desligado no app). O
// report em revisão se resolve aqui mesmo, um de cada vez (Resolver).

type Api = ReturnType<typeof toxicidade>;

export default function TelaLimparToxi() {
  const cliente = useCliente();
  const api = useMemo(() => (cliente ? toxicidade(cliente) : null), [cliente]);
  return (
    <div className="tela-hist">
      <Lote cliente={cliente} />
      {api && cliente ? <Conteudo api={api} cliente={cliente} />
        : <p className="aviso-fonte" role="status">Abra pelo app para ver os reports.</p>}
    </div>
  );
}

/** "21/11/2026" <-> o valor do campo de data ("2026-11-21"). */
const paraCampo = (d: string) => d.split("/").reverse().join("-");
const doCampo = (v: string) => (/^\d{4}-\d{2}-\d{2}$/.test(v) ? v.split("-").reverse().join("/") : "");

function UltimoLimpo({ api, aoVer }: { api: Api; aoVer: (d: string) => void }) {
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
      <button type="button" className="botao" onClick={() => aoVer(u.dia)}>Ver este dia</button>
    </div>
  );
}

function Conteudo({ api, cliente }: { api: Api; cliente: ClienteApi }) {
  const [vez, setVez] = useState(0);
  const [escolhido, setEscolhido] = useState("");
  const lidos = useLeituraDaChave(() => api.dias(), `dias|${vez}`, mensagemToxi);
  // sem escolha do staff: o dia mais recente deste PC
  const dia = escolhido || lidos.dados?.[0]?.data || "";
  return (
    <>
      <UltimoLimpo key={vez} api={api} aoVer={setEscolhido} />
      <div className="linha-dia">
        <label>Dia
          <input type="date" className="campo" value={dia ? paraCampo(dia) : ""} onChange={(e) => setEscolhido(doCampo(e.target.value))} />
        </label>
        <Atualizar aoClicar={() => setVez((v) => v + 1)} />
      </div>
      {lidos.carregando ? <Lendo />
        : lidos.erro || !lidos.dados ? <Erro texto={lidos.erro ?? "Não consegui ler."} />
        : !dia ? <p className="aviso-fonte" role="status">Nenhuma limpeza salva neste PC. Escolha um dia.</p>
        : <DoDiaEscolhido key={`${dia}|${vez}`} api={api} cliente={cliente} data={dia} />}
    </>
  );
}

function DoDiaEscolhido({ api, cliente, data }: { api: Api; cliente: ClienteApi; data: string }) {
  const lido = useLeituraDaChave(() => api.dia(data), data, mensagemToxi);
  if (lido.carregando) return <Lendo />;
  if (lido.erro || !lido.dados) return <Erro texto={lido.erro ?? "Não consegui ler."} />;
  return <Reports d={lido.dados} cliente={cliente} />;
}

function Reports({ d, cliente }: { d: DoDia; cliente: ClienteApi }) {
  const [filtro, setFiltro] = useState<Categoria | "todos">("todos");
  const [aberto, setAberto] = useState("");                // id do caso que está sendo resolvido
  const [analise, setAnalise] = useState<Pendente | null>(null);   // um report por vez
  // quais seguem pendentes no site (do que está salvo neste PC; não abre navegador). Falhou: sem "Analisar" e com aviso
  const pendentes = useLeituraDaChave(() => lerPendentes(cliente, d.data), `pendentes|${d.data}`, mensagemVivo);
  const fechar = () => { setAberto(""); setAnalise(null); };
  const [recolhida, setRecolhida] = useState(false);
  const n = (c: Categoria) => d.porCategoria[c] ?? 0;
  // placar do antigo: "passou" = válidos + revisão manual (o robô não invalidou)
  const passou = n("valido") + n("revisao");
  const invalidos = n("hack") + n("smurf") + n("hacksmurf") + n("invalido");
  const filtros: [Categoria | "todos", string, number][] = [["todos", "Todos", d.total],
    ...CATEGORIAS.filter(([c]) => c !== "erro" || n(c)).map(([c, t]): [Categoria, string, number] => [c, t, n(c)])];
  const mostrar = filtro === "todos" ? d.reports : d.reports.filter((r) => r.categoria === filtro);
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
      {d.semNumero > 0 && <Erro texto={`${d.semNumero === 1 ? "1 report ficou" : `${d.semNumero} reports ficaram`} fora da lista (as contagens incluem): não li o número. Confira no Clássico.`} />}
      {pendentes.erro && <Erro texto={`Sem "Analisar": não sei quais reports seguem pendentes. ${pendentes.erro}`} />}
      {mostrar.length === 0 ? (filtro === "todos" ? d.total : n(filtro)) === 0 && <p className="texto-3">Nenhum report nesta categoria.</p> : (
        <ul className="cards-report">
          {mostrar.map((r) => {
            const p = pendentes.dados?.find((x) => x.numero === r.numero);
            return (
              <Fragment key={r.numero}>
                <Cartao r={r} aberto={!!r.caso && r.caso === aberto} analisando={!!p && analise?.caso === p.caso}
                        aoResolver={() => { setAnalise(null); setAberto((a) => (a === r.caso ? "" : r.caso!)); }}
                        aoAnalisar={p && (() => { setAberto(""); setAnalise((a) => (a?.caso === p.caso ? null : p)); })} />
                {r.caso && r.caso === aberto && (
                  <li className="card-resolver">
                    <Resolver key={r.caso} cliente={cliente} pedido={{ caso: r.caso, numero: r.numero }} aoFechar={() => setAberto("")} />
                  </li>
                )}
                {p && analise?.caso === p.caso && (
                  <li className="card-resolver">
                    <Analisar key={p.caso} cliente={cliente} pendente={p} aoFechar={() => setAnalise(null)} />
                  </li>
                )}
              </Fragment>
            );
          })}
        </ul>
      )}
      </>}
    </section>
  );
}

function Cartao({ r, aberto, analisando, aoResolver, aoAnalisar }: {
  r: Report; aberto: boolean; analisando: boolean; aoResolver: () => void; aoAnalisar?: () => void;
}) {
  return (
    <li className={`card-report cat-${r.categoria}`}>
      <span className="ponto" aria-hidden="true" />
      <div className="card-corpo">
        <div><b>#{r.numero}</b> <span className="card-situacao">{r.situacao}</span></div>
        {r.motivo && <p className="texto-2 pequeno texto-cru">{r.motivo}</p>}
      </div>
      {r.hora && <span className="texto-3 pequeno mono">{r.hora}</span>}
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
    </li>
  );
}
