import { AGUARDANDO } from "../AguardandoLogin";
import { pedeLogin } from "../replay/preparar";
import { useEffect, useMemo, useRef, useState } from "react";
import { FolderOpen, Mic, Play, Plus, RefreshCw, Square, X } from "lucide-react";
import { useCliente } from "../contexto";
import type { ClienteApi } from "../api";
import { Aviso } from "../replay/Fila";
import Previa from "../replay/Previa";
import { INTERVALO_FILA_MS, mensagemReplay, replay, usePedido, type ApiReplay } from "../replay/dados";
import { emComum, resumoJogo, vozesSmurf, type Comparacao as Cmp, type PartidaVoz, type PerfilVoz } from "../replay/vozes";
import { LETRAS } from "./dados";

// Smurf > Vozes do Smurf (C3), como a aba /smurf do Replay GC: comparar as vozes de 2 a 4 jogadores. Quem baixa as demos
// e tira a voz é o Replay GC deste PC; a comparação apaga sozinha em 2 h sem uso. A tela fala de LETRAS, nunca de ID.

const MAX = 4;
const PERFIL = /^(#?\d{3,12}|(https:\/\/)?([a-z]+\.)?gamersclub\.com\.br\/(player|admins\/membros\/view)\/\d{3,12}\/?)$/;

export function problemaPerfis(perfis: string[]): string {
  const cheios = perfis.map((p) => p.trim()).filter(Boolean);
  if (cheios.length < 2) return "Preencha pelo menos 2 jogadores.";
  if (!cheios.every((p) => PERFIL.test(p))) return "Use o ID da GC ou o link do perfil.";
  const ids = cheios.map((p) => (p.match(/\d+/g) ?? []).pop());
  return new Set(ids).size === ids.length ? "" : "Há um perfil repetido.";
}

export default function TelaVozes({ intervaloMs = INTERVALO_FILA_MS }: { intervaloMs?: number }) {
  const cliente = useCliente();
  if (!cliente) return <p className="aviso-tela">Sem conexão com o app.</p>;
  return <Vozes cliente={cliente} intervaloMs={intervaloMs} />;
}

type Lida = { comparacoes: Cmp[] } | { erro: string } | null;

function Vozes({ cliente, intervaloMs }: { cliente: ClienteApi; intervaloMs: number }) {
  const api = useMemo(() => replay(cliente), [cliente]);
  const vozes = useMemo(() => vozesSmurf(cliente), [cliente]);
  const [vez, setVez] = useState(0);
  const [lida, setLida] = useState<Lida>(null);
  const [escolhida, setEscolhida] = useState("");
  const relogio = useRef<number>();

  useEffect(() => {
    let vivo = true;
    const ler = () => {
      vozes.comparacoes().then((comparacoes) => {
        if (!vivo) return;
        setLida({ comparacoes });
        if (comparacoes.some((c) => c.rodando)) relogio.current = window.setTimeout(ler, intervaloMs);
      }, (e) => { if (vivo) setLida({ erro: mensagemReplay(e) }); });
    };
    ler();
    return () => { vivo = false; window.clearTimeout(relogio.current); };
  }, [vozes, vez, intervaloMs]);

  const reler = useMemo(() => () => setVez((v) => v + 1), []);
  const lista = lida && "comparacoes" in lida ? lida.comparacoes : [];      // o Replay já manda a mais nova primeiro
  const atual = lista.find((c) => c.id === escolhida) ?? lista[0];

  return (
    <div className="tela-hist">
      <Nova api={api} aoCriar={(id) => { setEscolhida(id); reler(); }} />
      <div className="linha-dias">
        <div className="pilulas" role="listbox" aria-label="Comparações">
          {lista.map((c) => (
            <button key={c.id} type="button" role="option" aria-selected={c.id === atual?.id}
                    className={c.id === atual?.id ? "pilula atual" : "pilula"} onClick={() => setEscolhida(c.id)}>
              {c.perfis.map((p) => p.nick || p.letra).join(" × ")}{c.quando ? ` · ${c.quando}` : ""}{c.rodando ? " · rodando" : ""}
            </button>
          ))}
        </div>
        <button type="button" className="botao" onClick={reler}><RefreshCw size={14} aria-hidden="true" />Atualizar</button>
      </div>
      {!lida ? <p className="texto-3">Lendo as comparações...</p>
        : "erro" in lida ? <p className="faixa-erro" role="alert">{lida.erro}</p>
        : !atual ? <p className="aviso-fonte" role="status">Nenhuma comparação neste PC. Preencha os jogadores acima.</p>
        : <Comparacao key={atual.id} api={api} vozes={vozes} c={atual} depois={reler} />}
    </div>
  );
}

function Nova({ api, aoCriar }: { api: ApiReplay; aoCriar: (id: string) => void }) {
  const [linhas, setLinhas] = useState([{ perfil: "", partidas: "" }, { perfil: "", partidas: "" }]);
  const { ocupado, aviso, pedir } = usePedido();
  const problema = problemaPerfis(linhas.map((l) => l.perfil));
  const mudar = (i: number, campo: "perfil" | "partidas", v: string) =>
    setLinhas((x) => x.map((l, j) => (j === i ? { ...l, [campo]: v } : l)));
  const comparar = () => {
    if (problema) return;
    const perfis = linhas.filter((l) => l.perfil.trim()).map((l) =>
      ({ perfil: l.perfil.trim(), ...(l.partidas.trim() ? { partidas: l.partidas.trim() } : {}) }));
    pedir(async () => {
      const r = await api.mandar("smurf_nova", { perfis });
      aoCriar(String(r.comparacao ?? ""));
    }, "Comparação criada.");
  };
  return (
    <form className="comparar-form" aria-label="Nova comparação de voz" onSubmit={(e) => { e.preventDefault(); comparar(); }}>
      {linhas.map((l, i) => (
        <div key={i} className="voz-linha">
          <span className="letra">{LETRAS[i]}</span>
          <input className="campo" value={l.perfil} onChange={(e) => mudar(i, "perfil", e.target.value)} placeholder="ID da GC ou link do perfil"
                 aria-label={`Jogador ${LETRAS[i]}`} autoComplete="off" spellCheck={false} maxLength={120} />
          <input className="campo largo" value={l.partidas} onChange={(e) => mudar(i, "partidas", e.target.value)}
                 placeholder="Partidas (opcional): IDs ou links" aria-label={`Partidas de ${LETRAS[i]}`} autoComplete="off" maxLength={300} />
          {linhas.length > 2 && (
            <button type="button" className="botao-icone" aria-label={`Tirar jogador ${LETRAS[i]}`}
                    onClick={() => setLinhas((x) => x.filter((_, j) => j !== i))}><X size={14} /></button>
          )}
        </div>
      ))}
      <div className="comparar-acoes">
        <button type="button" className="botao" disabled={linhas.length >= MAX}
                onClick={() => setLinhas((x) => [...x, { perfil: "", partidas: "" }])}><Plus size={14} aria-hidden="true" />Jogador</button>
        <button type="submit" className="botao primario" disabled={Boolean(problema) || ocupado}><Mic size={15} aria-hidden="true" />Comparar vozes</button>
        <span className="texto-3 pequeno">{problema}</span>
      </div>
      <Aviso aviso={aviso} />
    </form>
  );
}

type Vozes_ = ReturnType<typeof vozesSmurf>;
type Mandar = (rota: string, corpo: Record<string, unknown>) => void;

const ANDANDO: Record<string, string> = { fila: "Na fila", lendo: "Abrindo o admin", baixando: "Baixando a demo", extraindo: "Tirando a voz" };
const FIXOS: Record<string, string> = { sem_voz: "Não falou nesta partida", vencida: "Passou dos 7 dias", fora: "Não jogou esta partida" };
const minutos = (s: number) => (s >= 60 ? `${Math.floor(s / 60)}min${String(Math.round(s % 60)).padStart(2, "0")}` : `${Math.round(s)}s`);

function Comparacao({ api, vozes, c, depois }: { api: ApiReplay; vozes: Vozes_; c: Cmp; depois: () => void }) {
  const { ocupado, aviso, pedir } = usePedido(depois);
  const mandar: Mandar = (rota, corpo) => pedir(() => api.mandar(rota, { comparacao: c.id, ...corpo }));
  const comum = emComum(c);
  return (
    <section className="detalhe voz" aria-label="Comparação">
      <div className="caso-decidir">
        <span className="texto-2">{c.rodando ? "Baixando e tirando a voz..." : "Apaga sozinha depois de 2 horas sem uso."}</span>
        <button type="button" className="botao" disabled={ocupado || c.rodando} onClick={() => mandar("smurf_mais", {})}>Baixar mais uma de cada</button>
        {c.rodando && <button type="button" className="botao" disabled={ocupado} onClick={() => mandar("smurf_parar", {})}><Square size={14} aria-hidden="true" />Parar</button>}
        <button type="button" className="botao" disabled={ocupado} onClick={() => mandar("smurf_pasta", {})}><FolderOpen size={14} aria-hidden="true" />Abrir a pasta</button>
      </div>
      <Aviso aviso={aviso} />
      <div className="caso-decidir">
        <Previa pedido={{ acao: "drive_smurf", comparacao: c.id }} rotulo="Enviar ao Drive" />
        <Previa pedido={{ acao: "apagar_smurf", comparacao: c.id }} rotulo="Excluir a comparação" />
      </div>
      {comum && (
        <ul className="voz-comum" aria-label="Em comum">
          {comum.length ? comum.map((t) => <li key={t} className="selo">{t}</li>) : <li className="texto-2">Mira, kit e faca diferentes entre as contas.</li>}
        </ul>
      )}
      <div className="voz-perfis">
        {c.perfis.map((p) => <Perfil key={p.letra} vozes={vozes} id={c.id} p={p} ocupado={ocupado || c.rodando} mandar={mandar} />)}
      </div>
      {comum && <QuadroDeJogo c={c} />}
    </section>
  );
}

function Perfil({ vozes, id, p, ocupado, mandar }: { vozes: Vozes_; id: string; p: PerfilVoz; ocupado: boolean; mandar: Mandar }) {
  const falhou = p.estado === "erro" || p.estado === "parada";
  return (
    <div className="voz-perfil" role="group" aria-label={`Voz ${p.letra}`}>
      <div className="voz-topo">
        <span className="letra">{p.letra}</span><b>{p.nick || "Nick ainda não lido"}</b>
        <span className="texto-2 pequeno">{pedeLogin(p.msg) && !falhou ? AGUARDANDO : p.msg || ANDANDO[p.estado] || (falhou ? "Parou" : "")}</span>
      </div>
      {p.tem_audio ? <Ouvir vozes={vozes} comparacao={id} letra={p.letra} nome="perfil" rotulo="Ouvir tudo" />
        : <p className="texto-3 pequeno">Sem áudio pronto.</p>}
      <ul className="voz-partidas">
        {p.partidas.map((x, i) => <Partida key={`${x.partida}-${i}`} vozes={vozes} id={id} letra={p.letra} x={x} ocupado={ocupado} mandar={mandar} />)}
      </ul>
      <div className="caso-decidir">
        <button type="button" className="botao" disabled={ocupado} onClick={() => mandar("smurf_mais", { letra: p.letra })}>Baixar mais uma</button>
        {falhou && <button type="button" className="botao" disabled={ocupado} onClick={() => mandar("smurf_reler", { letra: p.letra })}>Ler as partidas de novo</button>}
      </div>
    </div>
  );
}

function Partida({ vozes, id, letra, x, ocupado, mandar }: {
  vozes: Vozes_; id: string; letra: string; x: PartidaVoz; ocupado: boolean; mandar: Mandar;
}) {
  const estado = x.estado === "pronta" ? `${minutos(x.segundos)} de fala` : FIXOS[x.estado] ?? ANDANDO[x.estado]
    ?? (x.estado === "lista" ? "Ainda não baixada" : x.estado === "parada" ? "Parada" : x.msg || "Erro");
  return (
    <li>
      <span title={`Partida ${x.partida}`}>{x.mapa || "Partida"} · {x.data || "sem data"}</span>
      <span className={x.estado === "vencida" || x.estado === "erro" ? "aviso" : "texto-3"}>{estado}</span>
      {x.estado === "pronta" && <Ouvir vozes={vozes} comparacao={id} letra={letra} nome={x.partida} rotulo="Ouvir" />}
      {(x.estado === "erro" || x.estado === "parada") && (
        <button type="button" className="botao" disabled={ocupado} onClick={() => mandar("smurf_refazer", { letra, partida: x.partida })}>Tentar de novo</button>
      )}
    </li>
  );
}

function QuadroDeJogo({ c }: { c: Cmp }) {
  const resumos = c.perfis.map((p) => resumoJogo(p));
  // mesma letra = mesmo código de mira (o código em si não ajuda a ler)
  const miras = [...new Set(resumos.map((r) => r?.mira).filter(Boolean))];
  const linhas: [string, (r: NonNullable<(typeof resumos)[number]>) => string][] = [
    ["Mira", (r) => (r.mira ? `Mira ${miras.indexOf(r.mira) + 1}` : "—")],
    ["Kit de música", (r) => (r.kit ? `nº ${r.kit}` : "—")],
    ["Faca", (r) => r.faca || "—"], ["Arma principal", (r) => r.arma || "—"],
    ["Ping médio", (r) => (r.ping ? String(r.ping) : "—")], ["HS médio", (r) => `${r.hs}%`],
  ];
  return (
    <details>
      <summary>Comparação de jogo</summary>
      <table className="tabela">
        <thead><tr><th></th>{c.perfis.map((p) => <th key={p.letra}>{p.letra} {p.nick}</th>)}</tr></thead>
        <tbody>
          {linhas.map(([nome, valor]) => (
            <tr key={nome}><td>{nome}</td>{resumos.map((r, i) => <td key={c.perfis[i].letra}>{r ? valor(r) : "—"}</td>)}</tr>
          ))}
        </tbody>
      </table>
      <p className="texto-3 pequeno">Mesmo número = mesmo código de mira. São só fatos: quem decide é o staff.</p>
    </details>
  );
}

function Ouvir({ vozes, comparacao, letra, nome, rotulo }: { vozes: Vozes_; comparacao: string; letra: string; nome: string; rotulo: string }) {
  const [url, setUrl] = useState("");
  const [erro, setErro] = useState("");
  const ouvir = async () => {
    setErro("");
    try { setUrl(await vozes.audio(comparacao, letra, nome)); }
    catch { setErro("Não consegui abrir o áudio."); }
  };
  if (url) return <audio controls src={url} preload="none" />;
  return (
    <>
      <button type="button" className="botao" onClick={ouvir}><Play size={14} aria-hidden="true" />{rotulo}</button>
      {erro && <span className="ficha-falha">{erro}</span>}
    </>
  );
}
