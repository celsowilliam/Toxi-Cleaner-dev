import { useCallback, useEffect, useState } from "react";
import { AcaoIndisponivel, ErroApi, type ClienteApi } from "../api";
import { useCliente } from "../contexto";
import { Erro } from "./comum";
import { enviarRp } from "./rp";

// ToxiCleaner > Devolver RP > Por partida, como no antigo: ID ou URL da partida, os dois times, o motivo e o botão. O envio
// pede UMA confirmação; quem manda é o motor em Python (app_unico/secoes/devolver_rp), que pula quem já recebeu.

type Jogador = { id: number; time: string; pontos: number | null; sugestao: number | null };
type Estado = {
  fase: "parado" | "buscando" | "login" | "pronta" | "enviando" | "terminou" | "erro" | "incerta";
  partida: number | null; jogadores: Jogador[]; progresso: string; erro: string | null; limite: number;
  resultados: { jogador: number; quantidade: number; estado: string; detalhe: string }[];
  resumo: { sucesso: number; erro: number; pulados: number } | null; motivos: { valor: string; rotulo: string }[];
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
  if (aba === "jogador") return <div className="tela-hist"><p className="aviso-fonte" role="status">Devolver RP por jogador ainda não está disponível.</p></div>;
  return <div className="tela-hist">{cliente ? <PorPartida cliente={cliente} /> : <p className="aviso-fonte" role="status">Sem conexão com o app.</p>}</div>;
}

function PorPartida({ cliente }: { cliente: ClienteApi }) {
  const [estado, setEstado] = useState<Estado | null>(null);
  const [partida, setPartida] = useState("");
  const [valores, setValores] = useState<Record<number, string>>({});
  const [motivo, setMotivo] = useState("");
  const [confirmando, setConfirmando] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [aviso, setAviso] = useState("");

  const ler = useCallback(() => cliente.ler<Estado>("/api/devolver_rp/estado", {})
    .then((r) => { if (r && FASES.includes(r.fase) && Array.isArray(r.jogadores) && Array.isArray(r.motivos)) setEstado(r); else setEstado(null); })
    .catch(() => setEstado(null)), [cliente]);
  const fase = estado?.fase;
  const andando = fase === "buscando" || fase === "login" || fase === "enviando";
  useEffect(() => { void ler(); }, [ler]);
  useEffect(() => {
    if (!andando) return;
    const t = setInterval(() => void ler(), 1500);
    return () => clearInterval(t);
  }, [andando, ler]);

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
  const pronto = fase === "pronta" && quantos > 0 && !invalido && !enviando;

  const enviar = async () => {
    if (!pronto || !estado) return;
    setConfirmando(false); setEnviando(true); setAviso("");
    try { await enviarRp(cliente, { partida: String(estado.partida), quantidades, motivo }); } catch (e) { setAviso(dizer(e)); }
    setEnviando(false); void ler();
  };

  return (
    <>
      <form className="linha-dia" onSubmit={(e) => { e.preventDefault(); if (partida.trim() && !andando) buscar(); }}>
        <label>ID ou URL da partida<input className="campo" value={partida} maxLength={300} autoComplete="off" onChange={(e) => setPartida(e.target.value)} /></label>
        <button type="submit" className="botao primario" disabled={!estado || andando || !partida.trim()}>Buscar</button>
        {(fase === "buscando" || fase === "login") && <button type="button" className="botao" onClick={() => void pedir("cancelar", {})}>Cancelar</button>}
      </form>
      {!estado && <p className="texto-3" role="status">Lendo...</p>}
      {fase === "buscando" && <p role="status">Buscando a partida {estado?.partida}...</p>}
      {fase === "login" && <p role="status">Faça o login na janela do navegador; continuo sozinho.</p>}
      {fase === "enviando" && <p role="status">{estado?.progresso || "Enviando..."}</p>}
      {fase === "erro" && <Erro texto={estado?.erro ?? "Não consegui."} />}
      {fase === "incerta" && <Erro texto={`Resultado incerto: confira na GC antes de repetir. ${estado?.erro ?? ""}`} />}
      {aviso && <Erro texto={aviso} />}
      {estado && fase === "pronta" && (
        <>
          <div className="punir-linha">
            {["A", "B"].map((time) => (
              <table key={time} aria-label={`Time ${time}`}>
                <caption>Time {time}</caption>
                <thead><tr><th>Jogador</th><th>Pontos</th><th>RP a adicionar</th></tr></thead>
                <tbody>
                  {estado.jogadores.filter((j) => (time === "A" ? j.time !== "B" : j.time === "B")).map((j) => (
                    <tr key={j.id}>
                      <td className="mono">{j.id}</td><td>{j.pontos ?? "—"}</td>
                      <td><input className="campo mono" inputMode="numeric" aria-label={`RP de ${j.id}`} value={valores[j.id] ?? ""} maxLength={7}
                                 onChange={(e) => { mexer(); setValores((v) => ({ ...v, [j.id]: e.target.value })); }} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ))}
          </div>
          <div className="linha-dia">
            <label>Motivo
              <select className="campo" value={motivo} onChange={(e) => { mexer(); setMotivo(e.target.value); }}>
                {estado.motivos.map((m) => <option key={m.valor} value={m.valor}>{m.rotulo}</option>)}
              </select>
            </label>
            <button type="button" className="botao" onClick={() => { mexer(); setValores(Object.fromEntries(estado.jogadores.filter((j) => j.sugestao).map((j) => [j.id, String(j.sugestao)]))); }}>Preencher quem perdeu</button>
            <button type="button" className="botao" onClick={() => { mexer(); setValores({}); }}>Limpar</button>
            <button type="button" className="botao primario" disabled={!pronto || confirmando} onClick={() => setConfirmando(true)}>Devolver RP</button>
          </div>
          {motivo && <p className="texto-3 pequeno">Este motivo notifica o jogador.</p>}
          {invalido && <Erro texto={`Use números inteiros diferentes de zero, até ${estado.limite}.`} />}
          {confirmando && pronto && (
            <div className="caso-decidir" role="group" aria-label="Confirmar a devolução">
              <span>Partida {estado.partida}: {quantos} jogador(es), total {total > 0 ? `+${total}` : total} RP. Não pode ser desfeito.</span>
              <button type="button" className="botao perigo-cheio" onClick={() => void enviar()}>Confirmar</button>
              <button type="button" className="botao" onClick={() => setConfirmando(false)}>Cancelar</button>
            </div>
          )}
        </>
      )}
      {estado && estado.resultados.length > 0 && (
        <ul aria-label="Resultado por jogador">
          {estado.resultados.map((r) => <li key={r.jogador}><span className="mono">{r.jogador}</span>: {r.quantidade > 0 ? `+${r.quantidade}` : r.quantidade}, {r.estado}. {r.detalhe}</li>)}
        </ul>
      )}
      {estado?.resumo && <p role="status">Fim: {estado.resumo.sucesso} recebeu, {estado.resumo.pulados} pulado(s), {estado.resumo.erro} erro(s).</p>}
    </>
  );
}
