import { useMemo, useState, type ReactNode } from "react";
import { LoaderCircle } from "lucide-react";
import { useCliente } from "../contexto";
import type { ClienteApi } from "../api";
import Copiar from "../Copiar";
import { registros } from "../punir/registros";
import { AbrirPerfil } from "../replay/Abrir";
import Analisar from "../reports/Analisar";
import CartaoReport from "../reports/CartaoReport";
import Resolver from "../reports/Resolver";
import { lerPendentes, type Pendente } from "../reports/reportVivo";
import { toxicidade } from "../toxi/dados";
import {
  ACOES, PERIODOS, ROTULO_ACAO, historico, hojeIso, useLeitura, type LinhaPlacar, type RegistroEquipe, type ReportsGc,
} from "./dados";

// Telas do Histórico (passo 3). Só leitura. Listas mostram contagens, staff, datas e número de caso; o que identifica
// jogador (alvo, nick) só aparece no detalhe de um registro aberto.

function useApi() {
  const cliente = useCliente();
  return useMemo(() => (cliente ? historico(cliente) : null), [cliente]);
}

function Estado({ carregando, erro, children }: { carregando: boolean; erro?: string; children: ReactNode }) {
  if (erro) return <p className="aviso-fonte" role="status">{erro}</p>;
  if (carregando) return <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo...</p>;
  return <>{children}</>;
}

function Kpi({ rotulo, valor, detalhe }: { rotulo: string; valor: ReactNode; detalhe?: string }) {
  return (
    <div className="kpi">
      <span className="kpi-rotulo">{rotulo}</span>
      <span className="kpi-valor">{valor}</span>
      {detalhe && <span className="kpi-detalhe">{detalhe}</span>}
    </div>
  );
}

// ------------------------------------------------------------------ Meu trabalho: reports GC por período
export function TelaMeuTrabalho() {
  const api = useApi();
  const [periodo, setPeriodo] = useState("mes");
  const [modalidade, setModalidade] = useState("");       // "" = todas
  const r = useLeitura(api ? () => api.reportsGc(periodo) : null, periodo);
  const d = r.dados && filtrar(r.dados, modalidade);
  const maximo = Math.max(1, ...(d?.barras ?? []).map((b) => soma(b.grupos)));
  return (
    <div className="tela-hist">
      <div className="barra-busca">
        <div className="abas" role="tablist" aria-label="Período">
          {PERIODOS.map(([v, rot]) => (
            <button key={v} role="tab" aria-selected={periodo === v} className={periodo === v ? "aba atual" : "aba"} onClick={() => setPeriodo(v)}>{rot}</button>
          ))}
        </div>
      </div>
      <Estado carregando={r.carregando} erro={r.erro}>
        {d && (
          <>
            <div className="abas filtros-modalidade" role="radiogroup" aria-label="Modalidade">
              {[{ chave: "", rotulo: "Todas" }, ...d.grupos].map((g) => (
                <button key={g.chave} type="button" role="radio" aria-checked={g.chave === modalidade} className={g.chave === modalidade ? "aba atual" : "aba"}
                        onClick={() => setModalidade(g.chave)}>{g.rotulo}</button>
              ))}
            </div>
            <div className="kpis">
              <Kpi rotulo="Reports" valor={d.kpis.total} />
              <Kpi rotulo="Média" valor={d.kpis.media.toFixed(1).replace(".", ",")} detalhe="por período" />
              <Kpi rotulo="Pico" valor={d.kpis.pico_valor} detalhe={d.kpis.pico_rotulo} />
              {modalidade
                ? <Kpi rotulo="Do total" valor={r.dados!.kpis.total ? `${Math.round((d.kpis.total * 100) / r.dados!.kpis.total)}%` : "—"}
                       detalhe={`${r.dados!.kpis.total} no período`} />
                : <Kpi rotulo="Aprovados" valor={d.kpis.aprovados}
                       detalhe={d.kpis.total ? `${Math.round((d.kpis.aprovados * 100) / d.kpis.total)}% do total` : ""} />}
            </div>
            <div className="hist-duas">
              <section className="detalhe" aria-label="Reports por período">
                <h3 className="hist-titulo">Reports por período</h3>
                {d.barras.length === 0 ? <p className="texto-3">Nenhum report neste período.</p> : (
                  <ul className="barras">
                    {d.barras.map((b) => {
                      const t = soma(b.grupos);
                      return (
                        <li key={b.rotulo} title={d.grupos.filter((g) => b.grupos[g.chave]).map((g) => `${g.rotulo}: ${b.grupos[g.chave]}`).join("\n")}>
                          <span className="barra-rotulo">{b.rotulo}</span>
                          <span className="barra-trilho"><span className="barra" style={{ width: `${(t * 100) / maximo}%` }} /></span>
                          <span className="barra-valor">{t}</span>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </section>
              <section className="detalhe" aria-label="Por resultado">
                <h3 className="hist-titulo">Por resultado</h3>
                <table className="tabela">
                  <tbody>
                    {d.grupos.filter((g) => !modalidade || g.chave === modalidade).map((g) => (
                      <tr key={g.chave}><td>{g.rotulo}</td><td className="num">{d.kpis.por_grupo[g.chave] ?? 0}</td></tr>
                    ))}
                  </tbody>
                </table>
              </section>
            </div>
          </>
        )}
      </Estado>
    </div>
  );
}

/** Uma modalidade só: barras, total, média e pico recontados dos mesmos números que o app mandou. */
function filtrar(d: ReportsGc, chave: string): ReportsGc {
  if (!chave) return d;
  const barras = d.barras.map((b) => ({ rotulo: b.rotulo, grupos: { [chave]: b.grupos[chave] ?? 0 } }));
  const totais = barras.map((b) => ({ rotulo: b.rotulo, valor: soma(b.grupos) }));
  const total = totais.reduce((s, x) => s + x.valor, 0);
  const pico = totais.reduce((m, x) => (x.valor > m.valor ? x : m), { rotulo: "—", valor: 0 });
  return { ...d, barras, kpis: { ...d.kpis, total, media: totais.length ? total / totais.length : 0, pico_valor: pico.valor, pico_rotulo: pico.rotulo } };
}

function soma(g: Record<string, number>) {
  return Object.values(g).reduce((a, b) => a + (Number(b) || 0), 0);
}

// ------------------------------------------------------------------ Limpezas por dia
/** No Histórico o responder só aparece com a linha aberta, e só começa no clique. */
function Responde({ cliente, numero, caso, pendente }: { cliente: ClienteApi; numero: string; caso: string | null; pendente?: Pendente }) {
  const [aberto, setAberto] = useState(false);
  if (!aberto) return <button type="button" className="botao primario" onClick={() => setAberto(true)}>Responder</button>;
  return caso ? <Resolver cliente={cliente} pedido={{ caso, numero }} aoFechar={() => setAberto(false)} />
    : <Analisar cliente={cliente} pendente={pendente!} aoFechar={() => setAberto(false)} />;
}

export function TelaLimpezas() {
  const api = useApi();
  const dias = useLeitura(api ? () => api.dias() : null, "dias");
  const [data, setData] = useState<string | null>(null);
  const [resultado, setResultado] = useState("");
  const doApp = useCliente();
  const dia = useLeitura(doApp && data ? () => toxicidade(doApp).dia(data) : null, data ?? "");
  const pendentes = useLeitura(doApp && data ? () => lerPendentes(doApp, data) : null, `p|${data}`);
  const reports = dia.dados?.reports ?? [];
  const resultados = [...new Set(reports.map((x) => limparEmoji(x.situacao)))];
  const mostrar = reports.filter((x) => !resultado || limparEmoji(x.situacao) === resultado);
  return (
    <Estado carregando={dias.carregando} erro={dias.erro}>
      <div className="lista-detalhe largo">
        <div className="lista" role="listbox" aria-label="Dias">
          {(dias.dados?.dias ?? []).length === 0 ? <p className="lista-vazia texto-3">Nenhuma limpeza registrada.</p>
            : dias.dados!.dias.map((x) => (
              <button key={x.data} role="option" aria-selected={x.data === data} className={x.data === data ? "item atual" : "item"} onClick={() => { setData(x.data); setResultado(""); }}>
                <span className="item-titulo">{x.data}</span>
                <span className="item-passo">{x.quantidade} reports</span>
              </button>
            ))}
        </div>
        <article className="detalhe" aria-label="Reports do dia">
          {!data ? <p className="texto-3">Escolha um dia.</p> : (
            <Estado carregando={dia.carregando} erro={dia.erro}>
              <h3 className="hist-titulo">{data}</h3>
              <div className="barra-busca">
                <label>Modalidade
                  <select className="campo" value={resultado} onChange={(e) => setResultado(e.target.value)}>
                    <option value="">Todas ({reports.length})</option>
                    {resultados.map((x) => <option key={x} value={x}>{x}</option>)}
                  </select>
                </label>
              </div>
              <ul className="cards-report">
                {doApp && mostrar.map((x) => {
                  const p = pendentes.dados?.find((y) => y.numero === x.numero);
                  return (
                    <CartaoReport key={`${data}|${x.numero}`} cliente={doApp} numero={x.numero} categoria={x.categoria}
                      situacao={limparEmoji(x.situacao)} motivo={x.motivo}
                      responder={(x.em_revisao || p) && <Responde cliente={doApp} numero={x.numero} caso={x.em_revisao ? x.caso : null} pendente={p} />} />
                  );
                })}
              </ul>
            </Estado>
          )}
        </article>
      </div>
    </Estado>
  );
}

function limparEmoji(t: string) {
  return t.replace(/[☀-➿️\u{1F300}-\u{1FAFF}]/gu, "").trim();
}

// ------------------------------------------------------------------ Registros: a equipe (nuvem) e este PC, num lugar só
const TIPOS = [["todos", "Todos"], ["toxi", "Toxicidade"], ["smurf", "Smurf"]] as const;

/** O filtro pelo tipo gravado pelo motor (modulos/garga/core.py, INFO_*). Alerta e o resto só aparecem em "Todos". */
export function grupoDoTipo(tipo: string): "toxi" | "smurf" | "" {
  return /^(toxicidade|resultado)/i.test(tipo) ? "toxi" : /^(smurf|principal|compartilhamento)/i.test(tipo) ? "smurf" : "";
}

export function TelaRegistrosDaEquipe() {
  const cliente = useCliente();
  const [fonte, setFonte] = useState<"equipe" | "pc">("equipe");
  const [tipo, setTipo] = useState<string>("todos");
  const [acao, setAcao] = useState("todos");
  const [texto, setTexto] = useState("");
  const [busca, setBusca] = useState("");
  const [vez, setVez] = useState(0);
  return (
    <div className="tela-hist">
      <div className="barra-busca">
        <div className="abas" role="tablist" aria-label="Tipo">
          {TIPOS.map(([v, rot]) => (
            <button key={v} type="button" role="tab" aria-selected={tipo === v} className={tipo === v ? "aba atual" : "aba"} onClick={() => setTipo(v)}>{rot}</button>
          ))}
        </div>
        <form className="equipe-busca" onSubmit={(e) => { e.preventDefault(); setBusca(texto.trim()); setVez((v) => v + 1); }}>
          <input className="campo" type="search" value={texto} maxLength={80} aria-label="Buscar" placeholder="ID, admin, report ou motivo"
                 onChange={(e) => setTexto(e.target.value)} />
          <button type="submit" className="botao">Buscar</button>
          <button type="button" className="botao" onClick={() => setVez((v) => v + 1)}>Atualizar</button>
        </form>
        <label>De onde
          <select className="campo" value={fonte} onChange={(e) => setFonte(e.target.value as "equipe" | "pc")}>
            <option value="equipe">Equipe</option>
            <option value="pc">Só este PC</option>
          </select>
        </label>
      </div>
      {fonte === "equipe" ? <DaEquipe key={`${busca}|${vez}`} tipo={tipo} busca={busca} acao={acao} aoAcao={setAcao} />
        : cliente ? <DestePc key={`${tipo}|${vez}`} cliente={cliente} tipo={tipo} busca={busca} /> : <p className="aviso-fonte" role="status">Sem conexão com o app.</p>}
    </div>
  );
}

function DaEquipe({ tipo, busca, acao, aoAcao }: { tipo: string; busca: string; acao: string; aoAcao: (a: string) => void }) {
  const api = useApi();
  const r = useLeitura(api ? () => api.equipe(acao, busca) : null, acao);
  const [aberto, setAberto] = useState<RegistroEquipe | null>(null);
  const lista = (r.dados?.registros ?? []).filter((x) => tipo === "todos" || grupoDoTipo(x.tipo) === tipo);
  return (
    <>
      <label>Ação
        <select className="campo" value={acao} onChange={(e) => { aoAcao(e.target.value); setAberto(null); }}>
          {ACOES.map(([v, rot]) => <option key={v} value={v}>{rot}</option>)}
        </select>
      </label>
      <Estado carregando={r.carregando} erro={r.erro}>
        <div className="lista-detalhe largo">
          <div className="lista" role="listbox" aria-label="Registros">
            {lista.length === 0 ? <p className="lista-vazia texto-3">Nenhum registro.</p>
              : lista.map((x) => (
                // a lista não mostra o alvo: só o tipo, a ação, quem fez e quando
                <button key={x.id} type="button" role="option" aria-selected={aberto?.id === x.id} className={aberto?.id === x.id ? "item atual" : "item"}
                        onClick={() => setAberto(x)}>
                  <span className="item-titulo">{x.tipo ? `${x.tipo} · ` : ""}{ROTULO_ACAO[x.acao] ?? "Registro"} · {x.quem || "—"}</span>
                  <span className="item-passo">{x.quando}</span>
                </button>
              ))}
          </div>
          <article className="detalhe" aria-label="Registro aberto">
            {!aberto ? <p className="texto-3">Abra um registro para ver o caso.</p> : (
              <>
                <div className="detalhe-topo"><h2>{aberto.titulo}</h2><span className="selo">{ROTULO_ACAO[aberto.acao] ?? aberto.tipo}</span></div>
                <p className="texto-3 pequeno">{aberto.quem} · {aberto.quando}</p>
                <ul className="hist-detalhes">{aberto.detalhes.map((t) => <li key={t}>{t}</li>)}</ul>
              </>
            )}
          </article>
        </div>
      </Estado>
    </>
  );
}

function DestePc({ cliente, tipo, busca }: { cliente: ClienteApi; tipo: string; busca: string }) {
  const api = useMemo(() => registros(cliente), [cliente]);
  const lido = useLeitura(() => api.ler(), "pc");
  const [aberto, setAberto] = useState<number | null>(null);
  const q = busca.toLowerCase();
  const d = lido.dados;
  const todas = d ? [...(tipo === "smurf" ? [] : d.toxicidade.links), ...(tipo === "toxi" ? [] : d.smurf.links)] : [];
  const lista = todas.filter((l) => !q || [l.id, l.tipo, l.status, l.data, l.prova].join(" ").toLowerCase().includes(q));
  const linha = aberto === null ? undefined : lista[aberto];
  const perfil = linha ? /\/player\/(\d{1,12})$/.exec(linha.perfil)?.[1] ?? "" : "";
  return (
    <Estado carregando={lido.carregando} erro={lido.erro}>
      <div className="lista-detalhe largo">
        <div className="lista" role="listbox" aria-label="Registros">
          {lista.length === 0 ? <p className="lista-vazia texto-3">Nenhum registro.</p>
            : lista.map((l, i) => (
              <button key={`${l.id}|${l.data}|${i}`} type="button" role="option" aria-selected={aberto === i} className={aberto === i ? "item atual" : "item"}
                      onClick={() => setAberto(i)}>
                <span className="item-titulo">{l.tipo} · {l.status}</span>
                <span className="item-passo">{l.data}</span>
              </button>
            ))}
        </div>
        <article className="detalhe" aria-label="Registro aberto">
          {!linha ? <p className="texto-3">Abra um registro para ver o caso.</p> : (
            <>
              <div className="detalhe-topo"><h2 className="mono">{linha.id}</h2><span className="selo">{linha.tipo}</span></div>
              <p className="texto-3 pequeno">{linha.status} · {linha.data}{linha.nivel ? ` · nível ${linha.nivel}` : ""}</p>
              <div className="caso-decidir">
                {perfil === linha.id && <AbrirPerfil jogador={perfil} nome={`Abrir o perfil de ${linha.id}`} />}
                <Copiar texto={linha.perfil} rotulo="Copiar link" nome={`Copiar o link do perfil de ${linha.id}`} />
                {linha.prova && <Copiar texto={linha.prova} rotulo="Copiar prova" nome={`Copiar a prova de ${linha.id}`} />}
              </div>
            </>
          )}
        </article>
      </div>
    </Estado>
  );
}

// ------------------------------------------------------------------ Placar da equipe
export function TelaPlacar() {
  const api = useApi();
  const hoje = hojeIso();
  const [desde, setDesde] = useState(hojeIso(new Date(Date.now() - 6 * 86400000)));
  const [ate, setAte] = useState(hoje);
  const valido = /^\d{4}-\d{2}-\d{2}$/.test(desde) && /^\d{4}-\d{2}-\d{2}$/.test(ate) && desde <= ate;
  const r = useLeitura(api && valido ? () => api.placar(desde, ate) : null, `${desde}|${ate}|${valido}`);
  const totais = useMemo(() => somarPorPessoa(r.dados?.linhas ?? []), [r.dados]);
  return (
    <div className="tela-hist">
      <div className="barra-busca">
        <label>De<input type="date" value={desde} max={ate} onChange={(e) => setDesde(e.target.value)} /></label>
        <label>Até<input type="date" value={ate} max={hoje} onChange={(e) => setAte(e.target.value)} /></label>
        {!valido && <span className="barra-info texto-3">O começo tem de ser antes do fim.</span>}
      </div>
      {valido && (
        <Estado carregando={r.carregando} erro={r.erro}>
          <section className="detalhe" aria-label="Placar">
            {totais.length === 0 ? <p className="texto-3">Ninguém pontuou neste período.</p> : (
              <table className="tabela">
                <thead><tr><th>Staff</th><th className="num">Smurfs</th><th className="num">Principais</th><th className="num">Total</th></tr></thead>
                <tbody>
                  {totais.map((t) => (
                    <tr key={t.nome}><td>{t.nome}</td><td className="num">{t.smurfs}</td><td className="num">{t.principais}</td><td className="num forte">{t.smurfs + t.principais}</td></tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </Estado>
      )}
    </div>
  );
}

export function somarPorPessoa(linhas: LinhaPlacar[]) {
  const m = new Map<string, { nome: string; smurfs: number; principais: number }>();
  for (const l of linhas) {
    const nome = String(l.nome || "—");
    const t = m.get(nome) ?? { nome, smurfs: 0, principais: 0 };
    t.smurfs += Number(l.smurfs) || 0;
    t.principais += Number(l.principais) || 0;
    m.set(nome, t);
  }
  return [...m.values()].sort((a, b) => b.smurfs + b.principais - (a.smurfs + a.principais) || a.nome.localeCompare(b.nome));
}

// ------------------------------------------------------------------ Replay: quadro do time e decisões
export function TelaReplay() {
  const api = useApi();
  const resumo = useLeitura(api ? () => api.resumoReplay() : null, "resumo");
  const semanas = useLeitura(api ? () => api.semanasReplay() : null, "semanas");
  const quadro = useLeitura(api ? () => api.quadro("semana") : null, "quadro");
  return (
    <div className="tela-hist">
      <Estado carregando={resumo.carregando} erro={resumo.erro}>
        {resumo.dados && (
          <div className="kpis">
            <Kpi rotulo="Casos" valor={resumo.dados.casos} />
            <Kpi rotulo="Partidas" valor={resumo.dados.partidas} />
            <Kpi rotulo="Jogadores" valor={resumo.dados.jogadores} />
            <Kpi rotulo="Sem veredito" valor={resumo.dados.sem_veredito} detalhe={resumo.dados.importado_em ? `Importado em ${resumo.dados.importado_em}` : ""} />
          </div>
        )}
      </Estado>
      <div className="hist-duas">
        <section className="detalhe" aria-label="Semanas">
          <h3 className="hist-titulo">Semanas</h3>
          <Estado carregando={semanas.carregando} erro={semanas.erro}>
            <table className="tabela">
              <thead><tr><th>Semana</th><th className="num">Casos</th><th className="num">Jogadores</th><th className="num">Com veredito</th></tr></thead>
              <tbody>
                {(semanas.dados?.semanas ?? []).map((s) => (
                  <tr key={s.semana}><td>{s.semana}</td><td className="num">{s.casos}</td><td className="num">{s.jogadores}</td>
                    <td className="num">{s.com_veredito}/{s.casos}</td></tr>
                ))}
              </tbody>
            </table>
          </Estado>
        </section>
        <section className="detalhe" aria-label="Quadro do time">
          <h3 className="hist-titulo">Quadro do time</h3>
          <Estado carregando={quadro.carregando} erro={quadro.erro}>
            <table className="tabela">
              <thead><tr><th>Semana</th><th>Quem</th><th>Fez</th><th className="num">Analisados</th><th>Decisões</th></tr></thead>
              <tbody>
                {(quadro.dados?.quadro ?? []).map((l, i) => (
                  <tr key={`${l.ident}-${l.pessoa}-${l.fonte}-${i}`}>
                    <td>{l.semana || l.ident}</td><td>{l.pessoa}</td><td className="texto-2">{l.fonte}{l.estado ? ` · ${l.estado}` : ""}</td>
                    <td className="num">{l.n_analisados}</td><td className="texto-2">{contarDecisoes(l.decisoes)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Estado>
        </section>
      </div>
    </div>
  );
}

/** Só a contagem por decisão (o ID do jogador de cada decisão não sai do detalhe do caso). */
export function contarDecisoes(d: Record<string, { decisao: string }>) {
  const c: Record<string, number> = {};
  for (const v of Object.values(d || {})) {
    const k = v?.decisao || "sem decisão";
    c[k] = (c[k] ?? 0) + 1;
  }
  const partes = Object.entries(c).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${k}: ${n}`);
  return partes.length ? partes.join(" · ") : "—";
}
