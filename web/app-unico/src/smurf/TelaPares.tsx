import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { Gavel, LoaderCircle, Search, X } from "lucide-react";
import { SemSessao } from "../api";
import { useCliente } from "../contexto";
import Ficha from "./Ficha";
import Faixas from "./Faixas";
import {
  ehDoPar, periodoPadrao, periodoValido, smurf, type Faixa, type FotoPar, type FotoPares, type NomeFaixa, type Par,
} from "./dados";

// Smurf > Pares do EMAC (passo 1): SÓ LEITURA. Lista de pares à esquerda, par aberto à direita com as faixas
// Conta / Jogo / Voz e as fichas. Nada aqui pune ou marca: o Punir aparece desligado e o Sim/Não não existe.
// Estado em memória (nada no localStorage): pares, Steam e fichas somem ao fechar.

const INTERVALO_MS = 1000;
const LIMITE_MS = 5 * 60 * 1000;

type Props = { intervaloMs?: number };
type Faixas3 = Partial<Record<NomeFaixa, Faixa | "lendo">>;

export default function TelaPares({ intervaloMs = INTERVALO_MS }: Props) {
  const cliente = useCliente();
  const api = useMemo(() => (cliente ? smurf(cliente) : null), [cliente]);
  const [periodo, setPeriodo] = useState(periodoPadrao);
  const [hwid, setHwid] = useState(true);
  const [ip, setIp] = useState(true);
  const [lista, setLista] = useState<FotoPares | null>(null);
  const [erro, setErro] = useState("");
  const [ativo, setAtivo] = useState(0);
  const [aberto, setAberto] = useState<Par | null>(null);
  const [ficha, setFicha] = useState<FotoPar | null>(null);
  const [faixas, setFaixas] = useState<Faixas3>({});
  const vivo = useRef(true);
  const geracao = useRef(0);               // cada par aberto ganha um número: resposta de par antigo é descartada

  useEffect(() => () => { vivo.current = false; }, []);

  const falhou = useCallback((e: unknown) => {
    if (!vivo.current) return;
    setErro(e instanceof SemSessao ? "A sessão terminou. Abra o app de novo pelo atalho." : "Não consegui falar com o app.");
  }, []);

  // ---- lista de pares: consulta o estado (e repete enquanto a busca roda)
  const acompanharLista = useCallback(async () => {
    if (!api) return;
    const inicio = Date.now();
    for (;;) {
      const foto = await api.estadoPares();
      if (!vivo.current) return;
      setLista(foto);
      if (foto.estado !== "buscando" || Date.now() - inicio > LIMITE_MS) return;
      await dormir(intervaloMs);
    }
  }, [api, intervaloMs]);

  useEffect(() => { acompanharLista().catch(falhou); }, [acompanharLista, falhou]);

  const problemaPeriodo = periodoValido(periodo.desde, periodo.ate);
  const buscar = async () => {
    if (!api || problemaPeriodo) return;
    setErro("");
    try {
      await api.buscarPares({ ...periodo, hwid, ip });
      await acompanharLista();
    } catch (e) { falhou(e); }
  };

  // ---- par aberto: lê as contas, depois as faixas
  const abrir = useCallback(async (par: Par) => {
    if (!api) return;
    const minha = ++geracao.current;
    const atual = () => vivo.current && geracao.current === minha;
    setAberto(par); setFicha(null); setFaixas({}); setErro("");
    try {
      await api.abrirPar(par);
      const inicio = Date.now();
      let foto: FotoPar;
      for (;;) {
        foto = await api.estadoPar();
        if (!atual()) return;
        if (ehDoPar(par, foto) && foto.estado !== "buscando") break;
        if (ehDoPar(par, foto)) setFicha(foto);
        if (Date.now() - inicio > LIMITE_MS) { setErro("A leitura das contas demorou demais."); return; }
        await dormir(intervaloMs);
      }
      setFicha(foto);
      if (foto.estado !== "pronto") return;
      setFaixas({ conta: "lendo", jogo: "lendo", voz: "lendo" });
      const pronta = (nome: NomeFaixa) => (f: Faixa) => { if (atual()) setFaixas((v) => ({ ...v, [nome]: f })); };
      const semLer = (nome: NomeFaixa) => () => {
        if (atual()) setFaixas((v) => ({ ...v, [nome]: { estado: "nao_consegui_ler", porque: "Não consegui ler esta faixa agora.", pares: [] } }));
      };
      api.faixa("conta").then(pronta("conta"), semLer("conta"));
      api.faixa("voz").then(pronta("voz"), semLer("voz"));
      (async () => {
        await api.lerJogo(foto.steams ?? [par.steam_a, par.steam_b]);
        const ini = Date.now();
        for (;;) {
          const j = await api.estadoJogo();
          if (!atual()) return;
          if (j.estado !== "buscando" || Date.now() - ini > LIMITE_MS) break;
          await dormir(intervaloMs);
        }
        pronta("jogo")(await api.faixa("jogo"));
      })().catch(semLer("jogo"));
    } catch (e) { if (atual()) falhou(e); }
  }, [api, falhou, intervaloMs]);

  const pares = lista?.pares ?? [];
  const vistos = useMemo(() => new Set(lista?.vistos ?? []), [lista]);

  const tecla = (e: KeyboardEvent) => {
    if (!pares.length) return;
    if (e.key === "ArrowDown") { e.preventDefault(); setAtivo((a) => Math.min(a + 1, pares.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setAtivo((a) => Math.max(a - 1, 0)); }
    else if (e.key === "Enter") { e.preventDefault(); abrir(pares[ativo]); }
  };

  if (!cliente) return <p className="aviso-tela">Abra pelo app para ver os pares.</p>;

  const buscando = lista?.estado === "buscando";
  return (
    <div className="tela-pares">
      <form className="barra-busca" onSubmit={(e) => { e.preventDefault(); buscar(); }}>
        <label>De<input type="datetime-local" value={periodo.desde} onChange={(e) => setPeriodo({ ...periodo, desde: e.target.value })} /></label>
        <label>Até<input type="datetime-local" value={periodo.ate} onChange={(e) => setPeriodo({ ...periodo, ate: e.target.value })} /></label>
        <label className="marcar"><input type="checkbox" checked={hwid} onChange={(e) => setHwid(e.target.checked)} />HWID</label>
        <label className="marcar"><input type="checkbox" checked={ip} onChange={(e) => setIp(e.target.checked)} />IP</label>
        <button className="botao primario" type="submit" disabled={Boolean(problemaPeriodo) || buscando}>
          {buscando ? <LoaderCircle size={15} className="girando" aria-hidden="true" /> : <Search size={15} aria-hidden="true" />}
          {buscando ? "Buscando..." : "Buscar pares"}
        </button>
        {buscando && (
          <button className="botao" type="button" onClick={() => api?.cancelar().catch(falhou)}>
            <X size={15} aria-hidden="true" />Cancelar
          </button>
        )}
        <span className="barra-info texto-3">
          {problemaPeriodo || (lista?.mensagem ?? "")}
          {buscando && lista?.lidos ? ` · ${lista.lidos} lidos` : ""}
        </span>
      </form>
      {erro && <p className="faixa-erro" role="alert">{erro}</p>}

      <div className="lista-detalhe largo">
        <div className="lista pares" role="listbox" aria-label="Pares do EMAC" tabIndex={0} onKeyDown={tecla}>
          {pares.length === 0 ? (
            <p className="lista-vazia texto-3">{buscando ? "Procurando pares..." : "Nenhum par neste período. Escolha as datas e busque."}</p>
          ) : pares.map((p, i) => {
            const visto = vistos.has(p.steam_a) && vistos.has(p.steam_b);
            const atual = aberto?.id === p.id;
            return (
              <button key={p.id} role="option" aria-selected={atual} tabIndex={-1}
                      className={`item par${atual ? " atual" : ""}${i === ativo ? " foco" : ""}${visto ? " visto" : ""}`}
                      onClick={() => { setAtivo(i); abrir(p); }}>
                <span className="par-steams mono"><span>{p.steam_a}</span><span className="par-x">×</span><span>{p.steam_b}</span></span>
                <span className="item-passo">{visto ? "Visto" : "Par " + (i + 1)}</span>
              </button>
            );
          })}
        </div>

        <article className="detalhe par-aberto" aria-label="Par aberto">
          {!aberto ? (
            <p className="texto-3">Use ↑ ↓ e Enter, ou clique num par, para ver as contas aqui.</p>
          ) : (
            <>
              <div className="detalhe-topo">
                <h2 className="mono">{aberto.steam_a} <span className="par-x">×</span> {aberto.steam_b}</h2>
                <span title="Use a janela Clássica por enquanto">
                  <button className="botao perigo" disabled aria-describedby="punir-aviso"><Gavel size={15} aria-hidden="true" />Punir</button>
                </span>
              </div>
              <p id="punir-aviso" className="texto-3 pequeno">Punir: use a janela Clássica por enquanto.</p>
              {!ficha || ficha.estado === "buscando" ? (
                <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />{ficha?.mensagem || "Lendo as contas..."}</p>
              ) : ficha.estado === "erro" ? (
                <p className="faixa-erro">{ficha.mensagem || "Não consegui ler este par."}</p>
              ) : null}
              {ficha && ficha.estado === "pronto" && <Faixas faixas={faixas} />}
              {ficha && <Ficha foto={ficha} />}
            </>
          )}
        </article>
      </div>
    </div>
  );
}

function dormir(ms: number) {
  return new Promise((r) => setTimeout(r, ms));
}
