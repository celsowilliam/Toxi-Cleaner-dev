import { useState } from "react";
import { FolderOpen, Pause, Play, RefreshCw, Square, X } from "lucide-react";
import type { Andamento, ApiReplay, useFila } from "./dados";
import { usePedido } from "./dados";

// A fila do Replay GC: o que está rodando, o que espera e o que acabou. Parar pede confirmação (apaga o replay pela
// metade; a demo nunca).

const TIPOS: Record<string, string> = { partida: "Partida", extrair: "Extração", planilha: "Planilha", voz: "Voz" };
const nome = (x: { id: string; tipo: string }) => `${TIPOS[x.tipo] ?? "Tarefa"} ${x.id}`.trim();

export function Aviso({ aviso }: { aviso: { texto: string; erro: boolean } | null }) {
  if (!aviso) return null;
  return <p className={aviso.erro ? "faixa-erro" : "texto-2"} role={aviso.erro ? "alert" : "status"}>{aviso.texto}</p>;
}

export default function Fila({ api, fila }: { api: ApiReplay; fila: ReturnType<typeof useFila> }) {
  const { dados, erro, reler } = fila;
  const { ocupado, aviso, pedir } = usePedido(reler);
  const [parando, setParando] = useState<"" | "atual" | "fila">("");
  const mandar = (rota: string, corpo: Record<string, unknown>) => pedir(() => api.mandar(rota, corpo));
  const atualizar = <button type="button" className="botao" onClick={reler}><RefreshCw size={14} aria-hidden="true" />Atualizar a fila</button>;

  return (
    <section className="detalhe fila-replay" aria-label="Fila do Replay">
      <div className="detalhe-topo"><h3 className="hist-titulo">Fila do Replay</h3>{atualizar}</div>
      {erro ? <p className="aviso-fonte" role="status">{erro}</p> : !dados ? <p className="texto-3">Lendo a fila...</p> : (
        <>
          {dados.atual ? <Atual a={dados.atual} /> : <p className="texto-3">Nada rodando agora.</p>}
          {(dados.atual || dados.fila.length > 0) && (
            <div className="caso-decidir">
              <button type="button" className="botao" disabled={ocupado} onClick={() => mandar("pausa", { pausar: !dados.pausada })}>
                {dados.pausada ? <Play size={14} aria-hidden="true" /> : <Pause size={14} aria-hidden="true" />}
                {dados.pausada ? "Continuar a fila" : "Pausar a fila"}
              </button>
              {dados.atual && <button type="button" className="botao" disabled={ocupado} onClick={() => setParando("atual")}><Square size={14} aria-hidden="true" />Parar a atual</button>}
              <button type="button" className="botao" disabled={ocupado} onClick={() => setParando("fila")}>Parar tudo</button>
            </div>
          )}
          {parando && (
            <div className="confirmar" role="alertdialog" aria-label="Confirmar parada">
              <p>{parando === "atual" ? "Parar a tarefa atual" : "Parar tudo e esvaziar a fila"} apaga o replay pela metade. A demo não é apagada.</p>
              <div className="comparar-acoes">
                <button type="button" className="botao" onClick={() => setParando("")}>Continuar rodando</button>
                <button type="button" className="botao perigo-cheio" disabled={ocupado}
                        onClick={() => { mandar("parar", { alcance: parando }); setParando(""); }}>Parar</button>
              </div>
            </div>
          )}
          {dados.fila.length > 0 && (
            <ul className="fila-itens" aria-label="Na fila">
              {dados.fila.map((x) => (
                <li key={`${x.tipo}|${x.id}`}>
                  <span>{nome(x)}</span>
                  {x.tipo === "partida" && x.id && (
                    <>
                      <button type="button" className="botao" disabled={ocupado} onClick={() => mandar("frente", { partidas: [x.id] })}>Passar à frente</button>
                      <button type="button" className="botao" disabled={ocupado || dados.atual?.id === x.id} aria-label={`Tirar a partida ${x.id} da fila`}
                              onClick={() => mandar("cancelar", { partida: x.id })}><X size={14} aria-hidden="true" />Tirar</button>
                    </>
                  )}
                </li>
              ))}
            </ul>
          )}
          {dados.feitas.length > 0 && (
            <ul className="fila-itens" aria-label="Terminadas">
              {dados.feitas.map((x, i) => (
                <li key={`${x.tipo}|${x.id}|${i}`}>
                  <span>{nome(x)} · {x.erro ? <span className="aviso">{x.erro}</span> : "pronta"}
                    {x.tipo === "partida" && dados.prontas[x.id]?.sem_log && <span className="aviso"> · Sem log do admin</span>}</span>
                  {x.tipo === "partida" && x.id && !x.erro && (
                    <>
                      <button type="button" className="botao" disabled={ocupado} aria-label={`Assistir a partida ${x.id}`}
                              onClick={() => mandar("abrir_replay", { partida: x.id })}><Play size={14} aria-hidden="true" />Assistir</button>
                      <button type="button" className="botao" disabled={ocupado} aria-label={`Mostrar a demo da partida ${x.id}`}
                              onClick={() => mandar("mostrar_demo", { partida: x.id })}><FolderOpen size={14} aria-hidden="true" />Demo</button>
                    </>
                  )}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      <Aviso aviso={aviso} />
    </section>
  );
}

function Atual({ a }: { a: Andamento }) {
  const pct = Math.max(0, Math.min(100, Math.round(a.pct)));
  return (
    <div className="fila-atual">
      <p><b>{nome(a)}</b> <span className="texto-2">{a.etapa}</span></p>
      <progress max={100} value={pct} aria-label={`Andamento: ${pct}%`} />
      <span className="texto-3 pequeno">{pct}%</span>
      {a.aviso && <p className="semana-aviso">{a.aviso}</p>}
      {a.erro && <p className="faixa-erro" role="alert">{a.erro}</p>}
    </div>
  );
}
