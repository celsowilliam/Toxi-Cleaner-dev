import { ArrowLeftRight } from "lucide-react";
import { Bloco, Cabecalho } from "../formulario";
import "./rp.css";
import { useCallback, useEffect, useRef, useState } from "react";
import { AcaoIndisponivel, ErroApi, type ClienteApi } from "../api";
import { useCliente } from "../contexto";
import { Erro } from "./comum";
import { enviarRp, enviarRpJogador } from "./rp";

// ToxiCleaner > Devolver RP > Por partida, como no antigo: ID ou URL da partida, os dois times, o motivo e o botão. O envio
// pede UMA confirmação; quem manda é o motor em Python (app_unico/secoes/devolver_rp), que pula quem já recebeu.

type Jogador = { id: number; time: string; pontos: number | null; sugestao: number | null };
type Estado = {
  fase: "parado" | "buscando" | "login" | "pronta" | "enviando" | "terminou" | "erro" | "incerta";
  partida: number | null; jogadores: Jogador[]; progresso: string; erro: string | null; limite: number;
  resultados: { jogador: number; quantidade: number; estado: string; detalhe: string }[];
  resumo: { sucesso: number; erro: number; pulados: number } | null; motivos: { valor: string; rotulo: string }[];
  jogador?: number | null; ficha?: { id: number; rating: number | null; desafio: number | null; freeze: number | null } | null;
  motivos_jogador?: { valor: string; rotulo: string }[];
};
const FASES = ["parado", "buscando", "login", "pronta", "enviando", "terminou", "erro", "incerta"];
const MENSAGENS: Record<string, string> = {
  partida_invalida: "Informe o número ou o link da partida.", ocupado: "O navegador está ocupado: espere terminar.",
  busque_de_novo: "Busque a partida de novo.", quantidade_invalida: "Valor inválido ou acima do limite.", sem_valores: "Preencha o RP de pelo menos um jogador.",
  ja_registrado: "Um destes jogadores já tem devolução registrada ou sem confirmação nesta partida. Nada foi enviado.",
  motor_indisponivel: "O motor de devolução não está disponível: nada foi feito.", pedido_vencido: "O pedido venceu: confirme de novo.",
};
const dizer = (e: unknown) => (e instanceof AcaoIndisponivel ? "Devolver RP está com o programa antigo neste PC. Nada foi enviado."
  : e instanceof ErroApi && MENSAGENS[e.codigo] ? MENSAGENS[e.codigo] : "Não consegui falar com o app. Confira antes de repetir.");

export default function TelaDevolverRp({ aba }: { aba?: string }) {
  const cliente = useCliente();
  const Tela = aba === "jogador" ? PorJogador : PorPartida;
  return <div className="tela-hist">{cliente ? <Tela key={aba ?? "partida"} cliente={cliente} /> : <p className="aviso-fonte" role="status">Sem conexão com o app.</p>}</div>;
}

function useEstadoRp(cliente: ClienteApi) {
  const [estado, setEstado] = useState<Estado | null>(null);
  const ler = useCallback(() => cliente.ler<Estado>("/api/devolver_rp/estado", {})
    .then((r) => { if (r && FASES.includes(r.fase) && Array.isArray(r.jogadores) && Array.isArray(r.motivos)) setEstado(r); else setEstado(null); })
    .catch(() => setEstado(null)), [cliente]);
  const andando = estado?.fase === "buscando" || estado?.fase === "login" || estado?.fase === "enviando";
  useEffect(() => { void ler(); }, [ler]);
  useEffect(() => {
    if (!andando) return;
    const t = setInterval(() => void ler(), 1500);
    return () => clearInterval(t);
  }, [andando, ler]);
  return { estado, ler, andando };
}

function Situacao({ estado }: { estado: Estado | null }) {
  const fase = estado?.fase;
  return (
    <>
      {!estado && <p className="texto-3" role="status">Lendo...</p>}
      {fase === "buscando" && <p role="status">Buscando {estado?.partida ? `a partida ${estado.partida}` : `o jogador ${estado?.jogador}`}...</p>}
      {fase === "login" && <p role="status">Faça o login na janela do navegador; continuo sozinho.</p>}
      {fase === "enviando" && <p role="status">{estado?.progresso || "Enviando..."}</p>}
      {fase === "erro" && <Erro texto={estado?.erro ?? "Não consegui."} />}
      {fase === "incerta" && <Erro texto={`Resultado incerto: confira na GC antes de repetir. ${estado?.erro ?? ""}`} />}
    </>
  );
}

function Resultados({ estado }: { estado: Estado | null }) {
  return (
    <>
      {estado && estado.resultados.length > 0 && (
        <ul aria-label="Resultado por jogador">
          {estado.resultados.map((r) => <li key={r.jogador}><span className="mono">{r.jogador}</span>: {r.quantidade > 0 ? `+${r.quantidade}` : r.quantidade}, {r.estado}. {r.detalhe}</li>)}
        </ul>
      )}
      {estado?.resumo && <p role="status">Fim: {estado.resumo.sucesso} recebeu, {estado.resumo.pulados} pulado(s), {estado.resumo.erro} erro(s).</p>}
    </>
  );
}

function PorJogador({ cliente }: { cliente: ClienteApi }) {
  const { estado, ler, andando } = useEstadoRp(cliente);
  const [jogador, setJogador] = useState("");
  const [campos, setCampos] = useState({ rp: "", motivo: "", torneio: "", partida: "", desafio: "", freeze: "" });
  const [confirmando, setConfirmando] = useState<{ operacao: "rp" | "desafio" | "freeze"; valor: number } | null>(null);
  const [aviso, setAviso] = useState("");
  const mudar = (c: keyof typeof campos, v: string) => { setConfirmando(null); setAviso(""); setCampos((x) => ({ ...x, [c]: v })); };
  const ficha = estado?.fase === "pronta" ? estado.ficha : null;
  const numero = (t: string) => (/^[+-]?\d{1,6}$/.test(t.trim()) ? Number(t) : null);
  const rpValor = numero(campos.rp);
  const rpOk = rpValor !== null && rpValor !== 0 && Math.abs(rpValor) <= (estado?.limite ?? 0);
  const pedir = (rota: string, corpo: Record<string, unknown>) => cliente.ler(`/api/devolver_rp/${rota}`, corpo).catch((e) => setAviso(dizer(e))).finally(ler);
  const enviar = async () => {
    if (!confirmando || !ficha) return;
    const { operacao, valor } = confirmando;
    setConfirmando(null); setAviso("");
    try {
      await enviarRpJogador(cliente, { jogador: String(ficha.id), operacao, valor, motivo: operacao === "rp" ? campos.motivo : "",
                                       torneio: operacao === "rp" ? campos.torneio : "", partida: operacao === "rp" ? campos.partida : "" });
    } catch (e) { setAviso(dizer(e)); }
    void ler();
  };
  const contador = (rotulo: string, c: "desafio" | "freeze", atual: number | null) => (
    <Bloco titulo={rotulo}>
      <p className="rp-numero"><b>{atual ?? "—"}</b> <span className="texto-3 pequeno">{rotulo} restantes</span></p>
      <label className="punir-campo"><span>Novo valor de {rotulo}</span><input className="campo mono" inputMode="numeric" value={campos[c]} maxLength={4} onChange={(e) => mudar(c, e.target.value)} /></label>
      <button type="button" className="botao primario" disabled={!/^\d{1,3}$|^1000$/.test(campos[c])} onClick={() => setConfirmando({ operacao: c, valor: Number(campos[c]) })}>Alterar {rotulo}</button>
    </Bloco>
  );
  return (
    <div className="form-novo">
      <Cabecalho icone={ArrowLeftRight} titulo="Devolver RP por jogador" sub="Busque o jogador, confira o RP e confirme o envio." />
      <Bloco titulo="Jogador">
      <form className="linha-dia" onSubmit={(e) => { e.preventDefault(); if (jogador.trim() && !andando) { setConfirmando(null); setAviso(""); void pedir("buscar_jogador", { jogador }); } }}>
        <label>ID do jogador (GC ID)<input className="campo" value={jogador} maxLength={300} autoComplete="off" onChange={(e) => setJogador(e.target.value)} /></label>
        <button type="submit" className="botao primario" disabled={!estado || andando || !jogador.trim()}>Buscar</button>
        {(estado?.fase === "buscando" || estado?.fase === "login") && <button type="button" className="botao" onClick={() => void pedir("cancelar", {})}>Cancelar</button>}
      </form>
      </Bloco>
      <Situacao estado={estado} />
      {aviso && <Erro texto={aviso} />}
      {estado && ficha && (
        <>
          <section className="bloco rp-ficha" aria-label="Jogador encontrado">
            <div><span className="texto-3 pequeno">Jogador</span><b className="mono">{ficha.id}</b></div>
            <div><span className="texto-3 pequeno">RP atual</span><b className="rp-atual">{ficha.rating ?? "—"} RP</b></div>
          </section>
          <div className="rp-tres">
            <Bloco titulo="Ajustar RP">
              <label className="punir-campo"><span>RP a adicionar (negativo retira)</span><input className="campo mono" inputMode="numeric" value={campos.rp} maxLength={7} onChange={(e) => mudar("rp", e.target.value)} /></label>
              <label className="punir-campo"><span>Motivo</span>
                <select className="campo" value={campos.motivo} onChange={(e) => mudar("motivo", e.target.value)}>
                  {(estado.motivos_jogador ?? []).map((m) => <option key={m.valor} value={m.valor}>{m.rotulo}</option>)}
                </select>
              </label>
              {campos.motivo === "tournament" && <label className="punir-campo"><span>ID do campeonato</span><input className="campo mono" value={campos.torneio} maxLength={12} onChange={(e) => mudar("torneio", e.target.value)} /></label>}
              {campos.motivo === "cheater" && <label className="punir-campo"><span>ID da partida</span><input className="campo mono" value={campos.partida} maxLength={12} onChange={(e) => mudar("partida", e.target.value)} /></label>}
              {campos.motivo && <p className="texto-3 pequeno">Este motivo notifica o jogador.</p>}
              {rpOk && ficha.rating !== null && <p className={rpValor! > 0 ? "rp-previa soma" : "rp-previa tira"}>de {ficha.rating} para {ficha.rating + rpValor!}</p>}
              <button type="button" className="botao primario" disabled={!rpOk} onClick={() => setConfirmando({ operacao: "rp", valor: rpValor! })}>Enviar</button>
            </Bloco>
            {contador("Desafio RP", "desafio", ficha.desafio)}
            {contador("Freeze RP", "freeze", ficha.freeze)}
          </div>
          {confirmando && (
            <div className="caso-decidir" role="group" aria-label="Confirmar">
              <span>Jogador {ficha.id}: {confirmando.operacao === "rp" ? `${confirmando.valor > 0 ? "+" : ""}${confirmando.valor} RP` : `${confirmando.operacao} = ${confirmando.valor}`}. Não pode ser desfeito.</span>
              <button type="button" className="botao perigo-cheio" onClick={() => void enviar()}>Confirmar</button>
              <button type="button" className="botao" onClick={() => setConfirmando(null)}>Cancelar</button>
            </div>
          )}
        </>
      )}
      <Resultados estado={estado} />
    </div>
  );
}

/** `partidaInicial`: dentro do report (Analisar). Busca sozinho e preenche quem perdeu, menos os reportados. */
export function PorPartida({ cliente, partidaInicial, reportados = [], nomes = {} }: {
  cliente: ClienteApi; partidaInicial?: string; reportados?: string[]; nomes?: Record<string, string>;
}) {
  const { estado, ler, andando } = useEstadoRp(cliente);
  const [partida, setPartida] = useState("");
  const [valores, setValores] = useState<Record<number, string>>({});
  const [motivo, setMotivo] = useState("");
  const [confirmando, setConfirmando] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [aviso, setAviso] = useState("");

  const fase = estado?.fase;
  const daqui = !partidaInicial || String(estado?.partida) === partidaInicial;   // nunca os campos de outra partida
  const perdeu = (js: Jogador[]) => Object.fromEntries(js.filter((j) => j.sugestao && !reportados.includes(String(j.id))).map((j) => [j.id, String(j.sugestao)]));
  const buscou = useRef(false);
  const encheu = useRef(false);
  useEffect(() => {
    if (!partidaInicial || !estado || andando || buscou.current) return;
    buscou.current = true;
    cliente.ler("/api/devolver_rp/buscar", { partida: partidaInicial }).catch((e) => setAviso(dizer(e))).finally(ler);
  }, [partidaInicial, estado, andando, cliente, ler]);
  useEffect(() => {
    if (!partidaInicial || !buscou.current || encheu.current || fase !== "pronta" || !daqui) return;
    encheu.current = true;
    setValores(perdeu(estado!.jogadores));
  });

  const mexer = () => { setConfirmando(false); setAviso(""); };
  const pedir = (rota: string, corpo: Record<string, unknown>) => cliente.ler(`/api/devolver_rp/${rota}`, corpo).catch((e) => setAviso(dizer(e))).finally(ler);
  const buscar = () => { mexer(); setValores({}); setMotivo(""); void pedir("buscar", { partida }); };

  const quantidades: Record<string, number> = {};
  let invalido = false;
  for (const [id, v] of Object.entries(valores)) {
    if (!v.trim()) continue;
    const n = Number(v);
    if (!/^[+-]?\d{1,6}$/.test(v.trim()) || n === 0 || Math.abs(n) > (estado?.limite ?? 0)) invalido = true; else quantidades[id] = n;
  }
  const quantos = Object.keys(quantidades).length;
  const total = Object.values(quantidades).reduce((a, b) => a + b, 0);
  const pronto = daqui && fase === "pronta" && quantos > 0 && !invalido && !enviando;

  const enviar = async () => {
    if (!pronto || !estado) return;
    setConfirmando(false); setEnviando(true); setAviso("");
    try { await enviarRp(cliente, { partida: String(estado.partida), quantidades, motivo }); } catch (e) { setAviso(dizer(e)); }
    setEnviando(false); void ler();
  };

  const sinal = (n: number) => (n > 0 ? `+${n}` : String(n));
  return (
    <div className="form-novo">
      {!partidaInicial && <>
      <Cabecalho icone={ArrowLeftRight} titulo="Devolver RP por partida" sub="Busque a partida, preencha o RP de cada jogador e confirme." />
      <Bloco titulo="Partida">
      <form className="linha-dia" onSubmit={(e) => { e.preventDefault(); if (partida.trim() && !andando) buscar(); }}>
        <label>ID ou URL da partida<input className="campo" value={partida} maxLength={300} autoComplete="off" onChange={(e) => setPartida(e.target.value)} /></label>
        <button type="submit" className="botao primario" disabled={!estado || andando || !partida.trim()}>Buscar</button>
        {(fase === "buscando" || fase === "login") && <button type="button" className="botao" onClick={() => void pedir("cancelar", {})}>Cancelar</button>}
      </form>
      </Bloco>
      </>}
      <Situacao estado={estado} />
      {aviso && <Erro texto={aviso} />}
      {estado && fase === "pronta" && daqui && (
        <div className="rp-colunas">
          <div className="rp-times">
            {["A", "B"].map((time) => (
              <section className="bloco" key={time}>
                <h4 className="punir-passo">Time {time}</h4>
                <table className="rp-tabela" aria-label={`Time ${time}`}>
                  <thead><tr><th>Jogador</th><th>Pontos</th><th>RP a adicionar</th></tr></thead>
                  <tbody>
                    {estado.jogadores.filter((j) => (time === "A" ? j.time !== "B" : j.time === "B")).map((j) => (
                      <tr key={j.id} className={reportados.includes(String(j.id)) ? "reportado" : undefined}>
                        <td>{nomes[j.id] && <b className="rp-nome">{nomes[j.id]}</b>}<span className="mono">{j.id}</span>
                          {reportados.includes(String(j.id)) && <span className="selo selo-perigo">Reportado</span>}</td>
                        <td className={j.pontos === null ? undefined : j.pontos > 0 ? "rp-ganhou" : j.pontos < 0 ? "rp-perdeu" : undefined}>{j.pontos === null ? "—" : sinal(j.pontos)}</td>
                        <td><input className={valores[j.id]?.trim() ? "campo mono cheio" : "campo mono"} inputMode="numeric" aria-label={`RP de ${j.id}`} value={valores[j.id] ?? ""} maxLength={7}
                                   onChange={(e) => { mexer(); setValores((v) => ({ ...v, [j.id]: e.target.value })); }} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
            ))}
          </div>
          <aside className="bloco rp-resumo" aria-label="Resumo da devolução">
            <span className="texto-3 pequeno">Total a devolver</span>
            <b className="rp-total">{sinal(total)} RP</b>
            <span className="texto-2">{quantos} {quantos === 1 ? "jogador" : "jogadores"}</span>
            <label className="punir-campo"><span>Motivo</span>
              <select className="campo" value={motivo} onChange={(e) => { mexer(); setMotivo(e.target.value); }}>
                {estado.motivos.map((m) => <option key={m.valor} value={m.valor}>{m.rotulo}</option>)}
              </select>
            </label>
            {motivo && <p className="texto-3 pequeno">Este motivo notifica o jogador.</p>}
            <button type="button" className="botao" onClick={() => { mexer(); setValores(perdeu(estado.jogadores)); }}>Preencher quem perdeu</button>
            <button type="button" className="botao" onClick={() => { mexer(); setValores({}); }}>Limpar</button>
            {invalido && <Erro texto={`Use números inteiros diferentes de zero, até ${estado.limite}.`} />}
            <button type="button" className="botao primario" disabled={!pronto || confirmando} onClick={() => setConfirmando(true)}>Devolver RP</button>
            {confirmando && pronto && (
              <div className="rp-confirmar" role="group" aria-label="Confirmar a devolução">
                <span>Partida {estado.partida}: {quantos} jogador(es), total {sinal(total)} RP. Não pode ser desfeito.</span>
                <button type="button" className="botao perigo-cheio" onClick={() => void enviar()}>Confirmar</button>
                <button type="button" className="botao" onClick={() => setConfirmando(false)}>Cancelar</button>
              </div>
            )}
          </aside>
        </div>
      )}
      <Resultados estado={estado} />
    </div>
  );
}
