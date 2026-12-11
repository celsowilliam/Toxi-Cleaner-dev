import { useEffect, useMemo, useState, type ReactNode } from "react";
import type { ApiScanner, Conta, LinhaHw, Maquina } from "../ferramentas/scanner";
import { ErroApi } from "../api";
import { mensagemScanner } from "../ferramentas/scanner";
import { Lendo } from "../toxi/comum";
import {
  ATE_MIN, DURACAO_MIN, PERIODOS, coincidencias, diaDe, diasComPartida, linhasDeHwid, linhasDeMaquinas, partidasDe, type Periodo,
} from "./cacaLogica";

// Caça de smurf (Comparar contas), 11/12. Só leitura e só fatos: nada aqui diz "bate" ou "é smurf"; a conclusão é do staff.
// Ordem: 1 conta na GC, 2 partidas dos últimos 3 meses, 3 partidas no tempo, 4 hardware, 5 HWID. Nome e e-mail ficam só na tela.

const CHAVE_PERIODO = "toxi.caca_periodo";
const COR = ["a", "b", "c", "d", "e", "f"];
const cor = (letra: string) => `cor-${COR[Math.max(0, "ABCDEFGHIJKLMNOPQRSTUVWXYZ".indexOf(letra)) % COR.length]}`;

const pad = (n: number) => String(n).padStart(2, "0");
const dataBr = (iso: string | null) => { if (!iso) return ""; const d = new Date(iso); return Number.isNaN(d.getTime()) ? iso : `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()}`; };
const horaBr = (iso: string | null) => { if (!iso) return ""; const d = new Date(iso); return Number.isNaN(d.getTime()) ? "" : `${pad(d.getHours())}:${pad(d.getMinutes())}`; };
const hm = (ms: number) => { const d = new Date(ms); return `${pad(d.getHours())}:${pad(d.getMinutes())}`; };

/** "09/06/2023 19:19" ou "2023-06-09 19:19:21" -> ISO local; senão null. */
function paraIso(texto: string): string | null {
  const br = /^(\d{2})\/(\d{2})\/(\d{4})/.exec(texto), en = /^(\d{4})-(\d{2})-(\d{2})/.exec(texto);
  if (br) return `${br[3]}-${br[2]}-${br[1]}T00:00:00`;
  if (en) return `${en[1]}-${en[2]}-${en[3]}T00:00:00`;
  return null;
}
function haQuanto(iso: string | null, agora: Date): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const dias = Math.floor((agora.getTime() - d.getTime()) / 86_400_000);
  if (dias < 0) return "";
  if (dias < 31) return dias === 0 ? "hoje" : `há ${dias} ${dias === 1 ? "dia" : "dias"}`;
  const meses = Math.floor(dias / 30.4);
  if (meses < 12) return `há ${meses} ${meses === 1 ? "mês" : "meses"}`;
  const anos = Math.floor(meses / 12);
  return `há ${anos} ${anos === 1 ? "ano" : "anos"}`;
}

type Dados = { contas: Conta[]; maquinas: Record<string, Maquina[]>; windows: LinhaHw[]; hardware: LinhaHw[] };

function Cabeca({ c }: { c: Conta }) {
  return <th scope="col"><span className="caca-conta"><i className={`caca-chip ${cor(c.letra)}`}>{c.letra}</i><span>{c.nick || "—"}</span></span></th>;
}

function Secao({ n, titulo, sub, children }: { n: number; titulo: string; sub?: ReactNode; children: ReactNode }) {
  return (
    <section className="caca-sec" aria-label={titulo}>
      <div className="caca-sec-t"><span className="caca-n">{n}</span><h3>{titulo}</h3>{sub && <span className="caca-sub">{sub}</span>}</div>
      {children}
    </section>
  );
}

export default function Caca({ api, aoLer, agora }: { api: ApiScanner; aoLer: (steams: string[]) => void; agora?: Date }) {
  const hoje = useMemo(() => agora ?? new Date(), [agora]);
  const [dados, setDados] = useState<Dados | null>(null);
  const [erro, setErro] = useState("");
  const [periodo, setPeriodo] = useState<Periodo>(() => {
    try { const v = localStorage.getItem(CHAVE_PERIODO); return v === "3meses" || v === "tudo" || v === "ult3" ? v : "ult3"; } catch { return "ult3"; }
  });
  const [dia, setDia] = useState(-1);

  useEffect(() => {
    let vivo = true;
    (async () => {
      const [c, m, w, h] = await Promise.all([api.contas(), api.maquinas(), api.matriz("windows", "acesso"), api.matriz("hardware", "acesso")]);
      if (!vivo) return;
      if (w.filtro === "voz" || h.filtro === "voz") throw new Error("matriz");
      setDados({ contas: c.contas, maquinas: m.contas, windows: w.linhas, hardware: h.linhas });
      aoLer(c.contas.map((x) => x.steam_id).filter(Boolean));
    })().catch((e) => { if (vivo && !(e instanceof ErroApi && e.codigo === "sem_resultado")) setErro(mensagemScanner(e)); });
    return () => { vivo = false; };
  }, [api, aoLer]);

  const partidas = useMemo(() => (dados ? partidasDe(dados.contas) : []), [dados]);
  const dias = useMemo(() => diasComPartida(partidas), [partidas]);
  const todas = useMemo(() => coincidencias(partidas), [partidas]);
  const diasJuntos = useMemo(() => new Set(todas.map((x) => diaDe(x.a.inicio))), [todas]);
  const atual = dia >= 0 && dia < dias.length ? dia : dias.length - 1;

  const mudarPeriodo = (p: Periodo) => { setPeriodo(p); try { localStorage.setItem(CHAVE_PERIODO, p); } catch { /* vale só agora */ } };

  if (erro) return <p className="faixa-erro" aria-label="Erro da caça de smurf">{erro}</p>;
  if (!dados) return erro === "" ? <Lendo /> : null;
  const { contas } = dados;
  if (!contas.length) return <p className="texto-3">Sem resultado.</p>;
  const letras = contas.map((c) => c.letra);
  const maxMes = Math.max(1, ...contas.flatMap((c) => c.partidas_meses.map(([, n]) => n)));
  const maquinas = linhasDeMaquinas(dados.maquinas, periodo, hoje);
  const ids = linhasDeHwid(dados.windows, dados.hardware, periodo, hoje);
  const seletor = (
    <div className="caca-periodo" role="group" aria-label="Período do hardware e do HWID">
      {PERIODOS.map(([p, t]) => (
        <button key={p} type="button" className={p === periodo ? "caca-seg on" : "caca-seg"} aria-pressed={p === periodo} onClick={() => mudarPeriodo(p)}>{t}</button>
      ))}
    </div>
  );

  return (
    <div className="caca">
      <Secao n={1} titulo="Conta na GC">
        <div className="caca-card"><table>
          <thead><tr><th scope="col" /> {contas.map((c) => <Cabeca key={c.letra} c={c} />)}</tr></thead>
          <tbody>
            <tr><th scope="row">Level</th>{contas.map((c) => <td key={c.letra}>{c.level || "—"}</td>)}</tr>
            <tr><th scope="row">Horas no CS</th>{contas.map((c) => <td key={c.letra}>{c.horas_cs ? `${c.horas_cs} h` : "—"}</td>)}</tr>
            <tr><th scope="row">Membro desde</th>{contas.map((c) => {
              const iso = paraIso(c.criado_em);
              return <td key={c.letra}>{iso ? dataBr(iso) : c.criado_em || "—"}{iso && <span className="caca-rel">{haQuanto(iso, hoje)}</span>}</td>;
            })}</tr>
            <tr><th scope="row">Nome</th>{contas.map((c) => <td key={c.letra}>{c.nome || "—"}</td>)}</tr>
            <tr><th scope="row">E-mail</th>{contas.map((c) => <td key={c.letra}>{c.email || "—"}</td>)}</tr>
          </tbody>
        </table></div>
      </Secao>

      <Secao n={2} titulo="Partidas nos últimos 3 meses">
        <div className="caca-card"><table>
          <thead><tr><th scope="col" /> {contas.map((c) => <Cabeca key={c.letra} c={c} />)}</tr></thead>
          <tbody>
            <tr><th scope="row">Mês a mês</th>{contas.map((c) => (
              <td key={c.letra}>{c.partidas_meses.length === 0 ? <span className="caca-vazio">não li</span> : (
                <div className="caca-barras">{c.partidas_meses.map(([mes, n]) => (
                  <div key={mes} className="caca-mes"><span>{mes}</span><div className="caca-tr"><i className={cor(c.letra)} style={{ width: `${(n / maxMes) * 100}%` }} /></div><b>{n}</b></div>
                ))}</div>
              )}</td>
            ))}</tr>
            <tr><th scope="row">Total</th>{contas.map((c) => <td key={c.letra}><b>{c.partidas_meses.reduce((s, [, n]) => s + n, 0)}</b></td>)}</tr>
          </tbody>
        </table></div>
      </Secao>

      <Secao n={3} titulo="Partidas no tempo" sub={`só o início é conhecido: barra cheia = ${DURACAO_MIN} min, pontilhada = pode ter acabado até ${ATE_MIN} min`}>
        {dias.length === 0 ? (
          <p className="caca-aviso" role="status">O horário das partidas não veio nesta leitura. Leia as contas de novo; se continuar assim, a aba Partidas (lobby) do admin não abriu.</p>
        ) : (
          <Linha dias={dias} atual={atual} aoMudar={setDia} partidas={partidas} coinc={todas} letras={letras} juntos={diasJuntos} />
        )}
      </Secao>

      <Secao n={4} titulo="Hardware (EMAC)" sub={seletor}>
        <div className="caca-card caca-rola"><table>
          <thead><tr><th scope="col">CPU</th><th scope="col">GPU</th><th scope="col">RAM</th><th scope="col">Windows</th><th scope="col">Nome do PC</th>
            {contas.map((c) => <th key={c.letra} scope="col" className="caca-ac"><i className={`caca-chip ${cor(c.letra)}`}>{c.letra}</i></th>)}</tr></thead>
          <tbody>
            {maquinas.length === 0 && <tr><td colSpan={5 + contas.length} className="caca-vazio">Nenhuma máquina lida no EMAC.</td></tr>}
            {maquinas.map((l) => (
              <tr key={l.chave}><td>{l.cpu || "—"}</td><td>{l.gpu || "—"}</td><td>{l.ram || "—"}</td><td>{l.windows || "—"}</td><td>{l.nome || "—"}</td>
                {letras.map((x) => <td key={x} className="caca-c">{l.porConta[x] !== undefined ? <span className={`caca-cel ${cor(x)}`}>{dataBr(l.porConta[x])}<small>{horaBr(l.porConta[x])}</small></span> : <span className="caca-vazio">—</span>}</td>)}</tr>
            ))}
          </tbody>
        </table></div>
        <p className="caca-nota">Cada célula é o login mais recente da conta com aquele conjunto de máquina.</p>
      </Secao>

      <Secao n={5} titulo="HWID" sub="Windows primeiro · cada célula: primeira vez → última vez">
        <div className="caca-card caca-rola"><table>
          <thead><tr><th scope="col">Tipo</th><th scope="col">HWID</th>
            {contas.map((c) => <th key={c.letra} scope="col" className="caca-ac"><i className={`caca-chip ${cor(c.letra)}`}>{c.letra}</i></th>)}</tr></thead>
          <tbody>
            {ids.length === 0 && <tr><td colSpan={2 + contas.length} className="caca-vazio">Nenhum HWID lido no EMAC.</td></tr>}
            {ids.map((l) => (
              <tr key={`${l.tipo}|${l.valor}`} className={l.generica ? "caca-gen" : ""}>
                <td className="caca-tipo">{l.rotulo}</td><td className="caca-mono">{l.valor}{l.generica && <small> valor de fábrica</small>}</td>
                {letras.map((x) => { const c = l.celulas[x]; return (
                  <td key={x} className="caca-c">{c ? <span className={`caca-cel ${cor(x)}`}>{dataBr(c.primeiro)}<small>→ {dataBr(c.ultimo) || "?"}</small></span> : <span className="caca-vazio">—</span>}</td>
                ); })}
              </tr>
            ))}
          </tbody>
        </table></div>
      </Secao>
    </div>
  );
}

function Linha({ dias, atual, aoMudar, partidas, coinc, letras, juntos }: {
  dias: string[]; atual: number; aoMudar: (i: number) => void; partidas: ReturnType<typeof partidasDe>; coinc: ReturnType<typeof coincidencias>;
  letras: string[]; juntos: Set<string>;
}) {
  const dia = dias[atual];
  const doDia = partidas.filter((p) => diaDe(p.inicio) === dia);
  const cDia = coinc.filter((x) => diaDe(x.a.inicio) === dia || diaDe(x.b.inicio) === dia);
  const ini = Math.floor((Math.min(...doDia.map((p) => p.inicio)) - 30 * 60_000) / 3_600_000) * 3_600_000;
  const fim = Math.ceil((Math.max(...doDia.map((p) => p.inicio)) + (ATE_MIN + 30) * 60_000) / 3_600_000) * 3_600_000;
  const T = fim - ini;
  const x = (ms: number) => `${((ms - ini) / T) * 100}%`;
  const larg = (min: number) => `${((min * 60_000) / T) * 100}%`;
  const horas: number[] = [];
  for (let t = ini; t <= fim; t += 3_600_000) horas.push(t);
  const [a0, m0, d0] = dia.split("-");
  const certas = cDia.filter((c) => c.tipo === "certa");
  const tecla = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowLeft" && atual > 0) aoMudar(atual - 1);
    if (e.key === "ArrowRight" && atual < dias.length - 1) aoMudar(atual + 1);
  };
  return (
    <div className="caca-card caca-tempo" tabIndex={0} onKeyDown={tecla} aria-label="Linha do tempo das partidas (setas do teclado mudam o dia)">
      <div className="caca-tl-topo">
        <button type="button" className="caca-seta" aria-label="Dia anterior" disabled={atual === 0} onClick={() => aoMudar(atual - 1)}>◀</button>
        <div className="caca-dia">{`${d0}/${m0}/${a0}`}</div>
        <button type="button" className="caca-seta" aria-label="Próximo dia" disabled={atual === dias.length - 1} onClick={() => aoMudar(atual + 1)}>▶</button>
        <div className="caca-dias">{dias.map((d, i) => (
          <button key={d} type="button" className={`caca-dchip${i === atual ? " at" : ""}${juntos.has(d) ? " junto" : ""}`} aria-pressed={i === atual}
                  title={juntos.has(d) ? "Há partidas de contas diferentes no mesmo horário" : undefined} onClick={() => aoMudar(i)}>{`${d.slice(8)}/${d.slice(5, 7)}`}</button>
        ))}</div>
      </div>
      <div className="caca-tl">
        {letras.map((l) => (
          <div key={l} className="caca-lane"><i className={`caca-chip ${cor(l)}`}>{l}</i>
            <div className="caca-trilha">
              {certas.map((c, i) => <div key={i} className="caca-com" style={{ left: x(Math.max(c.a.inicio, c.b.inicio)), width: larg(c.minutos) }} />)}
              {doDia.filter((p) => p.conta === l).map((p) => (
                <div key={p.lobby} className="caca-part" style={{ left: x(p.inicio), width: larg(ATE_MIN) }}
                     title={`Partida ${p.lobby}\nInício ${hm(p.inicio)} · fim estimado ${hm(p.inicio + DURACAO_MIN * 60_000)} (até ${hm(p.inicio + ATE_MIN * 60_000)})`}>
                  <span className={`caca-cheia ${cor(l)}`} style={{ width: `${(DURACAO_MIN / ATE_MIN) * 100}%` }}>{hm(p.inicio)}</span>
                  <span className={`caca-ponto ${cor(l)}`} />
                </div>
              ))}
            </div>
          </div>
        ))}
        <div className="caca-eixo"><span /><div>{horas.map((t) => <span key={t} style={{ left: x(t) }}>{hm(t)}</span>)}</div></div>
      </div>
      <div className="caca-res">
        {cDia.length === 0 ? <span>Nenhuma partida de contas diferentes no mesmo horário neste dia.</span> : cDia.map((c, i) => (
          <span key={i}><b>{c.a.conta} × {c.b.conta}</b> {c.tipo === "certa" ? `${hm(Math.max(c.a.inicio, c.b.inicio))}, ${c.minutos} min em comum` : "só pela janela até 55 min (provável)"} · partidas {c.a.lobby} e {c.b.lobby}</span>
        ))}
      </div>
    </div>
  );
}
