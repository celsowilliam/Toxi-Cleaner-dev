import { useMemo, useState, type ReactNode } from "react";
import { LoaderCircle, Search } from "lucide-react";
import { ErroApi } from "../api";
import Copiar from "../Copiar";
import { AbrirPerfil } from "../replay/Abrir";
import { useCliente } from "../contexto";
import { useLeituraDaChave } from "../reports/dados";
import {
  FILTROS, MAX_LIMITE, emAndamento, mensagemScanner, ouVazio, scanner, useEstado, validar,
  type ApiScanner, type Conta, type Estado, type Filtro, type LinhaHw, type LinhaVoz, type Ordem, type Resumo,
} from "./scanner";

// Scanner, SÓ LEITURA: compara contas (Windows, hardware, nome do PC e voz). Nenhum campo de login e nada que aja na conta.

const DO_NAVEGADOR = ["perfil_em_uso", "navegador_ocupado", "navegador_fechado"];

export default function TelaScanner() {
  const cliente = useCliente();
  const api = useMemo(() => (cliente ? scanner(cliente) : null), [cliente]);
  const [texto, setTexto] = useState("");
  const [limite, setLimite] = useState("0");
  const [invisivel, setInvisivel] = useState(true);
  const [vez, setVez] = useState(0);
  const [pedindo, setPedindo] = useState(false);
  const [aviso, setAviso] = useState("");
  const [janela, setJanela] = useState("");             // só vale enquanto espera o login
  const lido = useEstado(api, vez);
  const estado = lido?.dados;
  // sem saber o estado, nada de Iniciar nem Limpar
  const livre = !!estado && !emAndamento(estado) && !pedindo;

  if (!api) return <p className="aviso-fonte" role="status">Abra pelo app para usar o Scanner.</p>;

  /** Um pedido, uma vez: nenhuma recusa é repetida. No 409 de varredura só o estado é lido de novo. */
  const pedir = async (acao: () => Promise<unknown>, relerSeDerCerto = true) => {
    setPedindo(true); setAviso(""); setJanela("");
    try { await acao(); if (relerSeDerCerto) setVez((v) => v + 1); }
    catch (e) {
      setAviso(mensagemScanner(e));
      if (e instanceof ErroApi && e.codigo === "varredura_em_andamento") setVez((v) => v + 1);
    } finally { setPedindo(false); }
  };
  const iniciar = () => {
    if (!livre) return;
    const p = validar(texto, limite, invisivel);
    if (typeof p === "string") { setAviso(p); return; }
    pedir(() => api.iniciar(p));
  };
  const trazer = () => pedir(async () => {
    const r = await api.trazerJanela();
    setJanela(r.pedido ? "Pedi para a janela do navegador vir para a frente."
      : "A varredura não está mais esperando o login.");
  }, false);

  return (
    <div className="tela-hist tela-scanner">
      <form className="detalhe scanner-form" onSubmit={(e) => { e.preventDefault(); iniciar(); }}>
        <label className="scanner-entradas">Contas (uma por linha: Steam64, ID da GC ou URL; de 1 a 12)
          <textarea className="campo mono" rows={4} value={texto} onChange={(e) => setTexto(e.target.value)} spellCheck={false}
                    autoComplete="off" />
        </label>
        <div className="scanner-opcoes">
          <label>Limite (0 a {MAX_LIMITE})
            <input className="campo scanner-limite" inputMode="numeric" value={limite} onChange={(e) => setLimite(e.target.value)} />
          </label>
          <span className="texto-3 pequeno">0 = só as informadas, quando há 2 ou mais</span>
          <label className="marcar"><input type="checkbox" checked={invisivel} onChange={(e) => setInvisivel(e.target.checked)} />Navegador invisível</label>
          <button className="botao primario" type="submit" disabled={!livre}><Search size={15} aria-hidden="true" />Iniciar</button>
          <button className="botao" type="button" disabled={!livre} onClick={() => pedir(() => api.limpar())}>Limpar</button>
        </div>
      </form>
      {aviso && <p className="aviso-fonte" role="status" aria-label="Aviso">{aviso}</p>}
      {lido?.erro && (
        <p className="faixa-erro" role="alert">Estado da varredura: {lido.erro}{" "}
          <button className="botao" onClick={() => setVez((v) => v + 1)}>Atualizar estado</button></p>
      )}
      {!lido ? <Lendo /> : estado && <Andamento e={estado} aoTrazer={trazer} ocupado={pedindo} janela={janela} />}
      {estado?.estado === "pronto" && <Resultados key={vez} api={api} />}
    </div>
  );
}

function Lendo() {
  return <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo...</p>;
}

function Andamento({ e, aoTrazer, ocupado, janela }: { e: Estado; aoTrazer: () => void; ocupado: boolean; janela: string }) {
  if (e.estado === "parado") return null;
  if (e.estado === "erro") {
    return (
      <div className="faixa-erro" role="alert">
        <p>{e.mensagem}</p>
        {DO_NAVEGADOR.includes(e.codigo) && <p>O Painel Clássico pode estar com o PerfilGarga. O app não reabre nada sozinho.</p>}
      </div>
    );
  }
  return (
    <div className="scanner-andamento" role="status" aria-label="Andamento">
      {e.estado !== "pronto" && <LoaderCircle size={15} className="girando" aria-hidden="true" />}
      <span>{e.mensagem}{e.estado === "lendo" ? ` ${e.feitos} de ${e.total}` : ""}</span>
      {e.estado === "login" && <button className="botao primario" onClick={aoTrazer} disabled={ocupado}>Trazer janela</button>}
      {e.estado === "login" && janela && <span className="texto-3">{janela}</span>}
    </div>
  );
}

/** Como `useLeituraDaChave`, com as frases das rotas do Scanner. */
function useLido<T>(ler: () => Promise<T>, chave: string) {
  const r = useLeituraDaChave(
    () => ler().then((dados) => ({ dados, erro: "" }), (e) => ({ dados: undefined, erro: mensagemScanner(e) })), chave);
  return { carregando: r.carregando, dados: r.dados?.dados, erro: r.dados?.erro || r.erro };
}

function Resultados({ api }: { api: ApiScanner }) {
  const [filtro, setFiltro] = useState<Filtro>("windows");
  const [ordem, setOrdem] = useState<Ordem>("acesso");
  const base = useLido(async () => {
    const [c, r] = await Promise.all([ouVazio(api.contas()), ouVazio(api.resumo())]);
    return c && r ? { contas: c.contas, resumo: r } : null;
  }, "base");
  if (base.carregando) return <Lendo />;
  if (base.erro) return <p className="faixa-erro" role="alert">{base.erro}</p>;
  if (!base.dados || base.dados.contas.length === 0) return <p className="texto-3">Sem resultado.</p>;
  const { contas, resumo } = base.dados;
  return (
    <>
      <section className="detalhe scanner-bloco" aria-label="Contas"><TabelaContas contas={contas} /></section>
      <section className="detalhe scanner-bloco" aria-label="Comparação">
        <div className="scanner-opcoes">
          <nav className="abas" aria-label="Filtro da comparação">
            {FILTROS.map(([id, nome]) => (
              <button key={id} className={id === filtro ? "aba atual" : "aba"} aria-current={id === filtro ? "true" : undefined}
                      onClick={() => setFiltro(id)}>{nome} ({resumo.batem[id]})</button>
            ))}
          </nav>
          {filtro !== "voz" && (
            <label>Ordem
              <select className="campo" value={ordem} onChange={(e) => setOrdem(e.target.value as Ordem)}>
                <option value="acesso">Último acesso</option><option value="nome">Nome</option>
              </select>
            </label>
          )}
        </div>
        <Comparacao key={`${filtro}|${ordem}`} api={api} filtro={filtro} ordem={ordem} letras={contas.map((c) => c.letra)} />
      </section>
      <section className="detalhe scanner-bloco" aria-label="Resumo"><VistaResumo r={resumo} /></section>
    </>
  );
}

function TabelaContas({ contas }: { contas: Conta[] }) {
  const campos: [string, (c: Conta) => ReactNode][] = [
    ["Nick", (c) => c.nick || "—"],
    ["Steam64", (c) => <span className="mono">{c.steam_id || "—"}</span>],
    ["ID da GC", (c) => <span className="mono">{c.gc_id || "—"}</span>],
    // abre no navegador do PC (a tela não navega para fora); o link também pode ser copiado
    ["Perfil na GC", (c) => /^\d{1,12}$/.test(c.gc_id)
      ? <div className="caso-decidir">
          <AbrirPerfil jogador={c.gc_id} nome={`Abrir o perfil da conta ${c.letra}`} />
          <Copiar texto={`https://gamersclub.com.br/player/${c.gc_id}`} rotulo="Copiar link" nome={`Copiar o link do perfil da conta ${c.letra}`} />
        </div>
      : "—"],
    ["Login Steam", (c) => c.login_steam || "—"],
    ["Criada em", (c) => c.criado_em || "—"],
    ["Horas de CS", (c) => c.horas_cs || "—"],
    ["Verificada", (c) => (c.verificado ? "Sim" : "Não")],
    ["Assinante", (c) => c.assinante],
    ["Banimento", (c) => c.ban ? <span title={c.ban.detalhe}>{c.ban.rotulo}{c.ban.data ? ` · ${c.ban.data}` : ""}</span> : "Nenhum"],
    ["Partidas", (c) => c.partidas_meses.length ? c.partidas_meses.map(([m, n]) => `${m}: ${n}`).join(" · ") : "—"],
    ["Contas ligadas", (c) => c.contas_ligadas],
    ["Voz", (c) => `${c.voz.texto}${c.voz.confirmados ? ` (${c.voz.confirmados} com smurf confirmado)` : ""}`],
  ];
  return (
    <div className="scanner-rola">
      <table className="tabela">
        <thead><tr><th>Conta</th>{contas.map((c) => <th key={c.letra}>{c.letra}</th>)}</tr></thead>
        <tbody>
          {campos.map(([nome, valor]) => (
            <tr key={nome}><th scope="row">{nome}</th>{contas.map((c) => <td key={c.letra}>{valor(c)}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Comparacao({ api, filtro, ordem, letras }: { api: ApiScanner; filtro: Filtro; ordem: Ordem; letras: string[] }) {
  const r = useLido(() => ouVazio(api.matriz(filtro, ordem)), `${filtro}|${ordem}`);
  if (r.carregando) return <Lendo />;
  if (r.erro) return <p className="faixa-erro" role="alert">{r.erro}</p>;
  const m = r.dados;
  if (!m) return <p className="texto-3">Sem resultado.</p>;
  if (m.linhas.length === 0) return <p className="texto-3">Nada neste filtro.</p>;
  return (
    <div className="scanner-rola">
      <table className="tabela">
        <thead><tr><th>{m.filtro === "voz" ? "Voz parecida com" : "Item"}</th>{letras.map((l) => <th key={l}>{l}</th>)}</tr></thead>
        <tbody>
          {m.filtro === "voz" ? m.linhas.map((l) => <Voz key={l.parceiro} l={l} letras={letras} />)
            : m.linhas.map((l) => <Hardware key={`${l.tipo}|${l.valor}`} l={l} letras={letras} />)}
        </tbody>
      </table>
    </div>
  );
}

const dia = (iso: string | null) => (iso ? iso.slice(0, 10).split("-").reverse().join("/") : "");

function Hardware({ l, letras }: { l: LinhaHw; letras: string[] }) {
  return (
    <tr className={l.bate ? "scanner-bate" : ""}>
      <th scope="row" title={l.valor}>{l.rotulo} <span className="mono">{l.curto}</span>
        {l.bate && <span className="etiqueta-aviso">Bate</span>}{l.generica && <span className="texto-3 pequeno"> genérico</span>}</th>
      {letras.map((letra) => {
        const c = l.celulas[letra];
        return <td key={letra} title={c?.detalhe || undefined}>{c ? dia(c.ultimo) || dia(c.primeiro) || "sem data" : ""}</td>;
      })}
    </tr>
  );
}

function Voz({ l, letras }: { l: LinhaVoz; letras: string[] }) {
  return (
    <tr className={l.bate ? "scanner-bate" : ""}>
      <th scope="row" title={l.parceiro}>{l.rotulo}{l.bate && <span className="etiqueta-aviso">Bate</span>}</th>
      {letras.map((letra) => {
        const p = l.pares[letra];
        return (
          <td key={letra}>{p ? [p.score === null ? "sem nota" : p.score.toFixed(3), p.status, p.hwid ? "mesmo HWID" : "",
            p.ip ? "mesmo IP" : "", p.data].filter(Boolean).join(" · ") : ""}</td>
        );
      })}
    </tr>
  );
}

function VistaResumo({ r }: { r: Resumo }) {
  const g = r.ligadas;
  return (
    <>
      <p className="texto-2">Contas ligadas no EMAC: {g.grupo} no grupo · {g.recentes} com acesso nos últimos {g.meses} meses ·{" "}
        {g.lidas} lidas · {g.pendentes} por ler ({g.pendentes_recentes} recentes).
        {g.pendentes_recentes > 0 && g.sugestao <= MAX_LIMITE ? ` Para ler as recentes, use o limite ${g.sugestao}.` : ""}</p>
      {r.vinculos.length === 0 ? <p className="texto-3">Nenhum vínculo de Windows, hardware ou nome de PC.</p> : (
        <ul>{r.vinculos.map((v) => (
          <li key={`${v.a}|${v.b}`}>{v.a} e {v.b}: Windows {v.windows} · hardware {v.hardware} · nome do PC {v.pcs}</li>
        ))}</ul>
      )}
      <div><Copiar texto={r.texto} rotulo="Copiar resumo" /></div>
      <pre className="texto-cru scanner-texto">{r.texto}</pre>
    </>
  );
}
