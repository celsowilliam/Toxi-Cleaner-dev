import { useMemo, useRef, useState } from "react";
import { LoaderCircle, RefreshCw } from "lucide-react";
import type { ClienteApi } from "../api";
import { useCliente } from "../contexto";
import Copiar from "../Copiar";
import { useEscrita, VistaEscrita } from "./Escrita";
import { configGarga, mensagemConfig } from "../config/garga";
import { AbrirPerfil } from "../replay/Abrir";
import { useLeituraDaChave } from "../reports/dados";
import { mensagemRegistros, registros, type Linha, type Registros } from "./registros";

// Punir > Registros (F1, F7), como no Garga: o placar do dia, a sessão e os links, dos arquivos deste PC. Atualizar com
// a nuvem, Corrigir número e Enviar mostram o que mudaria e gravam só com Preparar e Confirmar. A planilha fica salva.

export default function TelaRegistros() {
  const cliente = useCliente();
  if (!cliente) return <p className="aviso-tela">Abra pelo app para ver os registros.</p>;
  return <Carrega cliente={cliente} />;
}

function Carrega({ cliente }: { cliente: ClienteApi }) {
  const api = useMemo(() => registros(cliente), [cliente]);
  const [vez, setVez] = useState(0);
  const lido = useLeituraDaChave(() => api.ler(), `registros|${vez}`, mensagemRegistros);
  return (
    <div className="tela-hist">
      <div className="caso-decidir">
        <button type="button" className="botao" onClick={() => setVez((v) => v + 1)}><RefreshCw size={14} aria-hidden="true" />Ler de novo</button>
        {lido.dados && <span className="texto-3 pequeno">Lido às {lido.dados.lido_em}, só deste PC.</span>}
      </div>
      {lido.carregando ? <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo...</p>
        : lido.erro || !lido.dados ? <p className="faixa-erro" role="alert">{lido.erro ?? "Não consegui ler."}</p>
        : <Vista cliente={cliente} r={lido.dados} />}
    </div>
  );
}

const ABAS = { Smurf: ["Placar do dia", "Sessão", "Links"], Toxicidade: ["Resumo de hoje", "Sessão", "Links"] } as const;
type Grupo = keyof typeof ABAS;

function Vista({ cliente, r }: { cliente: ClienteApi; r: Registros }) {
  const [grupo, setGrupo] = useState<Grupo>("Smurf");
  const [aba, setAba] = useState(0);
  const dados = grupo === "Smurf" ? r.smurf : r.toxicidade;
  const abas = (nome: string, itens: readonly string[], atual: number, escolher: (i: number) => void) => (
    <div className="abas filtros" role="tablist" aria-label={nome}>
      {itens.map((t, i) => (
        <button key={t} type="button" role="tab" aria-selected={i === atual} className={i === atual ? "aba atual" : "aba"} onClick={() => escolher(i)}>{t}</button>
      ))}
    </div>
  );
  return (
    <>
      <Incertas lista={r.incertas} />
      {abas("Registros de", Object.keys(ABAS), grupo === "Smurf" ? 0 : 1, (i) => { setGrupo(i ? "Toxicidade" : "Smurf"); setAba(0); })}
      {abas("Vista", ABAS[grupo], aba, setAba)}
      <section className="detalhe fila-replay" aria-label={`${grupo}: ${ABAS[grupo][aba]}`}>
        {aba === 0 && grupo === "Smurf" && <Placar cliente={cliente} r={r} />}
        {aba === 0 && grupo === "Toxicidade" && <Resumo r={r} />}
        {aba === 1 && <Tabela linhas={dados.sessao} vazio="Nada registrado desde que o app abriu." />}
        {aba === 2 && (
          <>
            {dados.total_links > dados.links.length && <p className="texto-3 pequeno">Mostrando os {dados.links.length} mais novos de {dados.total_links}.</p>}
            <Tabela linhas={dados.links} vazio="Nenhum link registrado neste PC." />
          </>
        )}
      </section>
    </>
  );
}

const MODALIDADES: Record<string, string> = {
  smurf: "Smurf e punir a principal", smurf_sem_punicao: "Smurf sem punir a principal", inversao: "Inverter punição",
  compartilhamento: "Compartilhamento de conta", toxicidade: "Toxicidade", alerta: "Alerta",
};

/** Punições sem report que ficaram sem confirmação. Não há botão de resolver: confira no site. */
function Incertas({ lista }: { lista: Registros["incertas"] }) {
  if (lista === null) return <p className="faixa-erro" role="alert">Não consegui ler o registro de ações: pode haver punição sem confirmação. Confira no site.</p>;
  if (!lista.length) return null;
  return (
    <section className="detalhe fila-replay" aria-label="Punições sem confirmação">
      <p className="faixa-erro" role="alert">Punições sem resultado confirmado: confira no site antes de repetir.</p>
      <table className="tabela">
        <thead><tr><th>Modalidade</th><th>Dia</th><th>Letras</th><th>Desde</th></tr></thead>
        <tbody>
          {lista.map((x) => (
            <tr key={x.id}><td>{MODALIDADES[x.modalidade] ?? x.modalidade}</td><td>{x.dia}</td><td>{x.letras.join(", ") || "Não registradas"}</td><td>{x.desde}</td></tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function Numeros({ itens }: { itens: [string, number][] }) {
  return (
    <div className="kpis">
      {itens.map(([t, n]) => <div className="kpi" key={t}><span className="kpi-rotulo">{t}</span><span className="kpi-valor">{n}</span></div>)}
    </div>
  );
}

function Placar({ cliente, r }: { cliente: ClienteApi; r: Registros }) {
  const { estado, descartar, simular } = useEscrita(cliente);
  const [numero, setNumero] = useState("");
  const [planilha, setPlanilha] = useState(r.planilha);
  const [salvando, setSalvando] = useState(false);
  const [erroPlanilha, setErroPlanilha] = useState("");
  const salva = useRef(r.planilha);
  // a escolha vale neste PC, como no antigo; se não gravar, a lista volta para a que está salva
  const escolher = (nome: string) => {
    descartar(); setErroPlanilha(""); setPlanilha(nome); setSalvando(true);
    configGarga(cliente).salvar({ planilha: nome }).then(
      () => { salva.current = nome; },
      (e) => { setPlanilha(salva.current); setErroPlanilha(mensagemConfig(e)); })
      .finally(() => setSalvando(false));
  };
  const admin = /^[1-9]\d{0,11}$/.test(r.admin_id) ? r.admin_id : "";
  const valor = /^\d{1,6}$/.test(numero.trim()) && Number(numero.trim()) <= 100000 ? Number(numero.trim()) : null;
  return (
    <>
      {r.placar ? (
        <>
          <Numeros itens={[["Smurfs banidas", r.placar.smurfs], ["Principais punidas", r.placar.principais]]} />
          <p className="texto-3 pequeno">De hoje, para o admin {r.admin_id}{r.placar.corrigido ? " (número corrigido à mão)" : ""}.</p>
        </>
      ) : <p className="aviso-fonte" role="status">Sem ID de admin salvo neste PC: não há placar para mostrar.</p>}
      <div className="caso-decidir">
        <button type="button" className="botao" disabled={!admin || !!estado.lendo}
                onClick={() => simular({ acao: "nuvem", admin_id: admin })}>Atualizar com a nuvem</button>
        <label>Número certo de smurfs
          <input className="campo mono" inputMode="numeric" maxLength={6} value={numero} onChange={(e) => { descartar(); setNumero(e.target.value); }} />
        </label>
        <button type="button" className="botao" disabled={!admin || valor === null || !!estado.lendo}
                onClick={() => simular({ acao: "placar", admin_id: admin, smurfs: valor! })}>Corrigir número</button>
        <label>Planilha
          <select className="campo" value={planilha} disabled={salvando} onChange={(e) => escolher(e.target.value)}>
            {r.planilhas.map((p) => <option key={p}>{p}</option>)}
          </select>
        </label>
        <button type="button" className="botao" disabled={!admin || !!estado.lendo || salvando}
                onClick={() => simular({ acao: "planilha", admin_id: admin, planilha })}>Enviar</button>
      </div>
      {erroPlanilha && <p className="faixa-erro" role="alert">{erroPlanilha}</p>}
      <p className="texto-2 pequeno">Atualizar, Corrigir e Enviar mostram primeiro o que mudaria; para gravar, Preparar e Confirmar.</p>
      <VistaEscrita estado={estado} />
    </>
  );
}

function Resumo({ r }: { r: Registros }) {
  const t = r.toxicidade.resumo;
  return (
    <>
      <Numeros itens={[["Punidos", t.punidos], ["Banidos", t.banidos], ["Alertas", t.alertas]]} />
      <table className="tabela" aria-label="Por nível">
        <thead><tr><th>Nível</th><th className="num">Hoje</th></tr></thead>
        <tbody>
          {Object.entries(t.por_nivel).filter(([, n]) => n > 0).map(([k, n]) => (
            <tr key={k}><td>{k === "ban" ? "Ban" : k === "sem" ? "Sem nível" : `Cartão ${k}`}</td><td className="num">{n}</td></tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

function Tabela({ linhas, vazio }: { linhas: Linha[]; vazio: string }) {
  if (!linhas.length) return <p className="texto-2">{vazio}</p>;
  return (
    <div className="scanner-rola">
      <table className="tabela">
        <thead><tr><th>ID</th><th>Tipo</th><th>Status</th><th>Data</th><th>Nível</th><th>Perfil</th><th>Prova</th></tr></thead>
        <tbody>
          {linhas.map((l, i) => {
            const id = /\/player\/(\d{1,12})$/.exec(l.perfil)?.[1] ?? "";
            return (
              <tr key={`${l.id}|${l.data}|${i}`}>
                <td className="mono">{l.id}</td><td>{l.tipo}</td><td>{l.status}</td><td className="texto-2">{l.data}</td><td>{l.nivel || "—"}</td>
                <td><div className="caso-decidir">
                  {id === l.id && <AbrirPerfil jogador={id} nome={`Abrir o perfil de ${l.id}`} />}
                  <Copiar texto={l.perfil} rotulo="Copiar link" nome={`Copiar o link do perfil de ${l.id}`} />
                </div></td>
                <td>{l.prova ? <Copiar texto={l.prova} rotulo="Copiar prova" nome={`Copiar a prova de ${l.id}`} /> : "—"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
