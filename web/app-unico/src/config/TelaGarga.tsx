import Verificado from "../Verificado";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { LoaderCircle, RefreshCw } from "lucide-react";
import type { ClienteApi } from "../api";
import { useCliente } from "../contexto";
import Copiar from "../Copiar";
import { mensagemRegistros, registros } from "../punir/registros";
import { useLeituraDaChave } from "../reports/dados";
import { configGarga, mensagemConfig, type Config, type Equipe } from "./garga";

// Peças das Configurações (F8), como no Clássico: modo fantasma, ID de admin, planilha, pasta dos logs e código da equipe
// (tudo vale só neste PC), e o fim do log das punições com os segredos mascarados pelo app.

type Api = ReturnType<typeof configGarga>;
type Aviso = { texto: string; erro: boolean } | null;

function Lendo() {
  return <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo...</p>;
}

function Recado({ aviso }: { aviso: Aviso }) {
  return aviso ? <p className={aviso.erro ? "faixa-erro" : "texto-2"} role={aviso.erro ? "alert" : "status"}>{aviso.texto}</p> : null;
}

/** Um pedido por vez em cada bloco; enquanto não responde, outro clique não sai. */
function usePedido() {
  const [ocupado, setOcupado] = useState(false);
  const [aviso, setAviso] = useState<Aviso>(null);
  const voando = useRef(false);
  const pedir = (fazer: () => Promise<string>) => {
    if (voando.current) return;
    voando.current = true; setOcupado(true); setAviso(null);
    fazer().then((texto) => setAviso({ texto, erro: false }), (e) => setAviso({ texto: mensagemConfig(e), erro: true }))
      .finally(() => { voando.current = false; setOcupado(false); });
  };
  return { ocupado, aviso, pedir, limpar: () => setAviso(null) };
}

/** Lê a configuração uma vez; sem ler, não há formulário com padrão. */
export function ComConfig({ children }: { children: (api: Api, dados: Config) => ReactNode }) {
  const cliente = useCliente();
  return cliente ? <Lida cliente={cliente}>{children}</Lida> : <p className="aviso-tela">Sem conexão com o app.</p>;
}

function Lida({ cliente, children }: { cliente: ClienteApi; children: (api: Api, dados: Config) => ReactNode }) {
  const api = useMemo(() => configGarga(cliente), [cliente]);
  const [vez, setVez] = useState(0);
  const [lido, setLido] = useState<{ dados?: Config; erro?: string }>({});
  useEffect(() => {
    let vivo = true;
    setLido({});
    api.ler().then((dados) => { if (vivo) setLido({ dados }); }, (e) => { if (vivo) setLido({ erro: mensagemConfig(e) }); });
    return () => { vivo = false; };
  }, [api, vez]);
  if (lido.erro) {
    return (
      <>
        <p className="faixa-erro" role="alert">{lido.erro}</p>
        <div><button type="button" className="botao" onClick={() => setVez((v) => v + 1)}>Tentar de novo</button></div>
      </>
    );
  }
  return lido.dados ? <>{children(api, lido.dados)}</> : <Lendo />;
}

export function LogDasPunicoes() {
  const cliente = useCliente();
  const api = useMemo(() => (cliente ? configGarga(cliente) : null), [cliente]);
  return cliente && api ? <Log cliente={cliente} api={api} /> : <p className="aviso-tela">Sem conexão com o app.</p>;
}

export function Preferencias({ api, inicial }: { api: Api; inicial: Config }) {
  const [salvo, setSalvo] = useState({ invisivel: inicial.invisivel, admin_id: inicial.admin_id, planilha: inicial.planilha });
  const [v, setV] = useState(salvo);
  const { ocupado, aviso, pedir, limpar } = usePedido();
  const mudar = (x: Partial<typeof v>) => { limpar(); setV((a) => ({ ...a, ...x })); };
  const mudou = Object.fromEntries((Object.keys(v) as (keyof typeof v)[]).filter((k) => v[k] !== salvo[k]).map((k) => [k, v[k]]));
  const adminRuim = v.admin_id !== salvo.admin_id && !/^[1-9]\d{0,11}$/.test(v.admin_id);
  return (
    <section className="detalhe fila-replay" aria-label="Preferências do Garga">
      <h3 className="hist-titulo">Preferências</h3>
      <form className="caso-decidir" onSubmit={(e) => {
        e.preventDefault();
        if (adminRuim || !Object.keys(mudou).length) return;
        const pedido = v;
        pedir(async () => { await api.salvar(mudou); setSalvo(pedido); return "Salvo neste PC."; });
      }}>
        <label className="marcar"><input type="checkbox" checked={v.invisivel} disabled={ocupado} onChange={(e) => mudar({ invisivel: e.target.checked })} />Modo fantasma</label>
        <label>ID de admin<input className="campo mono" inputMode="numeric" maxLength={12} value={v.admin_id} disabled={ocupado}
                                 onChange={(e) => mudar({ admin_id: e.target.value.trim() })} /></label>
        <label>Planilha
          <select className="campo" value={v.planilha} disabled={ocupado} onChange={(e) => mudar({ planilha: e.target.value })}>
            {inicial.planilhas.map((p) => <option key={p}>{p}</option>)}
          </select>
        </label>
        <button type="submit" className="botao primario" disabled={ocupado || adminRuim || !Object.keys(mudou).length}>Salvar</button>
      </form>
      {adminRuim && <p className="texto-3 pequeno">O ID de admin tem só números e não começa com zero.</p>}
      <Recado aviso={aviso} />
    </section>
  );
}

export function DaEquipe({ api, inicial }: { api: Api; inicial: Equipe }) {
  const [equipe, setEquipe] = useState(inicial);
  const [codigo, setCodigo] = useState("");
  const [gcid, setGcid] = useState(inicial.gcid);
  const [nome, setNome] = useState(inicial.nome);
  const [saindo, setSaindo] = useState(false);
  const { ocupado, aviso, pedir } = usePedido();
  // sem conexão não há código guardado para manter
  const falta = !gcid.trim() || !nome.trim() || (!equipe.conectada && !codigo.trim());
  const conectar = () => {
    if (falta) return;
    const enviado = codigo;
    setCodigo(""); setSaindo(false);          // o código sai da tela assim que vai, dê certo ou não
    pedir(async () => { setEquipe(await api.conectar(enviado, gcid.trim(), nome.trim())); return "Conectado à equipe."; });
  };
  return (
    <section className="detalhe fila-replay" aria-label="Equipe">
      <h3 className="hist-titulo">Equipe</h3>
      <p className="texto-2">{equipe.conectada && <Verificado />}{equipe.conectada ? `Conectado como ${equipe.nome} (GCID ${equipe.gcid}).` : "Este PC não está conectado à equipe."}</p>
      <form className="caso-decidir" onSubmit={(e) => { e.preventDefault(); conectar(); }}>
        <label>Código da equipe<input className="campo" type="password" autoComplete="off" maxLength={2000} value={codigo}
                                      placeholder={equipe.conectada ? "vazio mantém o atual" : ""} onChange={(e) => setCodigo(e.target.value)} /></label>
        <label>GCID<input className="campo mono" inputMode="numeric" maxLength={12} value={gcid} onChange={(e) => setGcid(e.target.value)} /></label>
        <label>Nome<input className="campo" maxLength={60} autoComplete="off" value={nome} onChange={(e) => setNome(e.target.value)} /></label>
        <button type="submit" className="botao" disabled={ocupado || falta}>{equipe.conectada ? "Atualizar conexão" : "Conectar"}</button>
        {equipe.conectada && (saindo
          ? <button type="button" className="botao perigo" disabled={ocupado} onClick={() => {
              setSaindo(false); setCodigo("");
              pedir(async () => { setEquipe(await api.desconectar()); return "Desconectado: o código saiu deste PC."; });
            }}>Confirmar desconexão</button>
          : <button type="button" className="botao" disabled={ocupado} onClick={() => setSaindo(true)}>Desconectar</button>)}
      </form>
      <Recado aviso={aviso} />
    </section>
  );
}

function Log({ cliente, api }: { cliente: ClienteApi; api: Api }) {
  const leitor = useMemo(() => registros(cliente), [cliente]);
  const [vez, setVez] = useState(0);
  const lido = useLeituraDaChave(() => leitor.log(200), `log|${vez}`, mensagemRegistros);
  const { ocupado, aviso, pedir } = usePedido();
  return (
    <section className="detalhe fila-replay" aria-label="Log das punições">
      <div className="detalhe-topo">
        <h3 className="hist-titulo">Log das punições</h3>
        <div className="caso-decidir">
          <button type="button" className="botao" disabled={ocupado} onClick={() => pedir(async () => { await api.abrirLogs(); return "Pasta aberta."; })}>Abrir a pasta dos logs</button>
          <button type="button" className="botao" onClick={() => setVez((v) => v + 1)}><RefreshCw size={14} aria-hidden="true" />Ler de novo</button>
        </div>
      </div>
      <Recado aviso={aviso} />
      {lido.carregando ? <Lendo />
        : lido.erro || !lido.dados ? <p className="faixa-erro" role="alert">{lido.erro ?? "Não consegui ler."}</p>
        : !lido.dados.existe ? <p className="texto-2">Ainda não há log neste PC.</p>
        : (
          <>
            <div><Copiar texto={lido.dados.texto} rotulo="Copiar o log" /></div>
            <pre className="texto-cru log-texto" tabIndex={0}>{lido.dados.texto}</pre>
          </>
        )}
    </section>
  );
}
