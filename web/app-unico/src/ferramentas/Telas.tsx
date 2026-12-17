import { useEffect, useMemo, useState } from "react";
import { LoaderCircle, RefreshCw, Search, Trash2, TriangleAlert, X } from "lucide-react";
import { useCliente } from "../contexto";
import { ferramentas, mb, mensagemFerramenta, type Diagnostico, type EstadoReplay, type PreviaAntigos } from "./dados";

// Ferramentas (passo 4). Quem apaga segue SEMPRE: lista -> escolha -> confirmação na tela -> token de uso único. Mudou algo no
// meio: o servidor recusa e a tela pede a lista de novo.

function useApi() {
  const cliente = useCliente();
  return useMemo(() => (cliente ? ferramentas(cliente) : null), [cliente]);
}

function AvisoReplay({ estado }: { estado?: EstadoReplay }) {
  if (estado === "aberto") return <p className="destaque destaque-acento"><TriangleAlert size={16} aria-hidden="true" />O Replay está aberto: partidas na fila ou gerando nunca entram na limpeza.</p>;
  if (estado === "ilegivel") return <p className="destaque destaque-aviso"><TriangleAlert size={16} aria-hidden="true" />Não consegui saber o que o Replay está fazendo. Por segurança, apagar fica bloqueado.</p>;
  return null;
}

// ------------------------------------------------------------------ Espaço no PC (arquivos antigos)
// Cada linha tem o seu X e há o "Excluir todas". Excluir é ação real: o clique pede o token de uso único (antigos_preparar) e
// usa na hora (antigos_apagar), depois de a pessoa confirmar na própria tela. O servidor recalcula tudo; só vão ids.
type Alvo = { kind: "d" | "p" | "todos"; id?: string };

export function TelaArquivos() {
  const cliente = useCliente();
  const api = useApi();
  const [previa, setPrevia] = useState<PreviaAntigos | null>(null);
  const [lendo, setLendo] = useState(true);
  const [msg, setMsg] = useState("");
  const [alvo, setAlvo] = useState<Alvo | null>(null);
  const [apagando, setApagando] = useState(false);
  const [feito, setFeito] = useState("");

  const verPrevia = async () => {
    if (!api) return;
    setLendo(true); setMsg("");
    try { setPrevia(await api.antigosPrevia()); }
    catch (e) { setPrevia(null); setMsg(mensagemFerramenta(e)); }
    finally { setLendo(false); }
  };
  useEffect(() => { verPrevia(); }, [api]);   // eslint-disable-line react-hooks/exhaustive-deps

  const corpoDe = (a: Alvo): Record<string, unknown> =>
    a.kind === "todos" ? { todos: true } : a.kind === "d" ? { demos: [a.id] } : { partidas: [a.id] };
  const excluir = async () => {
    if (!cliente || !alvo || apagando) return;
    const corpo = corpoDe(alvo);
    setApagando(true); setMsg(""); setFeito("");
    try {
      const p = await cliente.ler<{ token?: unknown }>("/api/ferramentas_replay/antigos_preparar", corpo);
      if (typeof p.token !== "string") throw new Error("sem_token");
      const r = await cliente.agir<{ demos?: number; partidas?: number; mb?: number; sem_resumo?: string[] }>("/api/ferramentas_replay/antigos_apagar", corpo, p.token);
      const n = (r.demos ?? 0) + (r.partidas ?? 0);
      setFeito(n > 0 ? `${n} ${n === 1 ? "item excluído" : "itens excluídos"} (${mb(r.mb ?? 0)} liberados).` : "Nada foi excluído.");
      if (r.sem_resumo?.length) setMsg("Alguns itens ficaram, porque ainda não tinham resumo guardado.");
    } catch (e) { setMsg(mensagemFerramenta(e)); }
    finally { setApagando(false); setAlvo(null); verPrevia(); }
  };

  if (!api) return <p className="aviso-tela">Sem conexão com o app.</p>;
  const itens = previa ? previa.demos.length + previa.partidas.length : 0;
  const bloqueado = previa?.replay_classico === "ilegivel";
  const linha = (kind: "d" | "p", id: string, titulo: string, motivo: string, tamanho: number) => (
    <tr key={`${kind}${id}`}>
      <td>{titulo}</td><td className="texto-2">{motivo}</td><td className="num">{mb(tamanho)}</td>
      <td className="num">
        <button type="button" className="botao" disabled={bloqueado || apagando} aria-label={`Excluir ${titulo}`} title="Excluir só este"
                onClick={() => { setFeito(""); setAlvo({ kind, id }); }}><X size={14} aria-hidden="true" /></button>
      </td>
    </tr>
  );
  const nomeDoAlvo = alvo?.kind === "todos" ? `todas as ${itens} (${mb(previa?.total_mb ?? 0)})`
    : alvo?.kind === "d" ? "esta demo" : "este replay";
  return (
    <div className="tela-hist">
      <div className="barra-busca">
        <span className="texto-2">Demos e replays que passaram do prazo de guarda neste PC. Excluir tira só o arquivo pesado: o resumo, as provas e os vereditos ficam.</span>
        <button className="botao" onClick={verPrevia} disabled={lendo || apagando}><RefreshCw size={14} aria-hidden="true" />Atualizar a lista</button>
      </div>
      {lendo && <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Montando a lista...</p>}
      {msg && <p className="aviso-fonte" role="status">{msg}</p>}
      {feito && <p className="aviso-fonte" role="status">{feito}</p>}
      {previa && !lendo && (
        <>
          <AvisoReplay estado={previa.replay_classico} />
          <section className="detalhe" aria-label="Arquivos antigos">
            {itens === 0 ? <p className="texto-3">Nada passou do prazo.</p> : (
              <>
                <div className="detalhe-topo">
                  <p className="texto-2">{itens} {itens === 1 ? "item" : "itens"} · {mb(previa.total_mb)}</p>
                  <button type="button" className="botao" disabled={bloqueado || apagando} onClick={() => { setFeito(""); setAlvo({ kind: "todos" }); }}>
                    <Trash2 size={14} aria-hidden="true" />Excluir todas
                  </button>
                </div>
                {alvo && (
                  <div className="punir-simulacao previa" role="alertdialog" aria-label="Confirmar exclusão">
                    <p><b>Excluir {nomeDoAlvo}?</b> Não dá para desfazer.</p>
                    <div className="comparar-acoes">
                      <button type="button" className="botao primario" disabled={apagando} onClick={excluir}>
                        {apagando ? <LoaderCircle size={14} className="girando" aria-hidden="true" /> : <Trash2 size={14} aria-hidden="true" />}Excluir
                      </button>
                      <button type="button" className="botao" disabled={apagando} onClick={() => setAlvo(null)}>Cancelar</button>
                    </div>
                  </div>
                )}
                <table className="tabela">
                  <thead><tr><th>Item</th><th>Por quê</th><th className="num">Tamanho</th><th className="num"><span className="so-leitor">Excluir</span></th></tr></thead>
                  <tbody>
                    {previa.demos.map((d) => linha("d", d.id, `Demo ${d.nome || d.id}`, d.motivo, d.mb))}
                    {previa.partidas.map((x) => linha("p", x.id, `Replay da partida ${x.id}`, x.motivo, x.mb))}
                  </tbody>
                </table>
              </>
            )}
            {previa.bloqueadas_sem_resumo.length > 0 && (
              <p className="ficha-falha">Ficam sem apagar (ainda sem resumo guardado): {previa.bloqueadas_sem_resumo.map((i) => `#${i}`).join(", ")}.</p>
            )}
          </section>
        </>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ Diagnóstico de voz
export function TelaDiagnostico() {
  const api = useApi();
  const [partida, setPartida] = useState("");
  const [r, setR] = useState<Diagnostico | null>(null);
  const [msg, setMsg] = useState("");
  const [lendo, setLendo] = useState(false);
  const valida = /^\d{4,12}$/.test(partida.trim());
  const ver = async () => {
    if (!api || !valida) return;
    setLendo(true); setMsg(""); setR(null);
    try { setR(await api.diagnostico(partida.trim())); } catch (e) { setMsg(mensagemFerramenta(e)); }
    finally { setLendo(false); }
  };
  if (!api) return <p className="aviso-tela">Sem conexão com o app.</p>;
  return (
    <div className="tela-hist">
      <section className="detalhe diag-ajuda" aria-label="Para que serve">
        <h3 className="hist-titulo">Para que serve</h3>
        <p>Use quando a voz ou o texto de um jogador não aparecer numa partida já gerada.</p>
        <p className="texto-2">Mostra, por jogador (sem nick), se tem áudio, voz na demo e frases transcritas, e quanto da fala virou texto.</p>
        <p className="texto-2">Não muda nada. Se faltar, gere a partida de novo ou extraia a voz do jogador; se persistir, mande o
          resultado a quem cuida do app.</p>
      </section>
      <form className="barra-busca" onSubmit={(e) => { e.preventDefault(); ver(); }}>
        <label>Partida<input className="campo mono" inputMode="numeric" value={partida} onChange={(e) => setPartida(e.target.value)} placeholder="Número da partida" maxLength={12} /></label>
        <button className="botao primario" type="submit" disabled={!valida || lendo}>
          {lendo ? <LoaderCircle size={15} className="girando" aria-hidden="true" /> : <Search size={15} aria-hidden="true" />}Diagnosticar
        </button>
      </form>
      {msg && <p className="aviso-fonte" role="status">{msg}</p>}
      {r && (
        <section className="detalhe" aria-label="Diagnóstico">
          <h3 className="hist-titulo">Partida #{r.partida}</h3>
          {r.texto && <p className="texto-2">{r.texto}</p>}
          <ul className="diag-linhas">{r.linhas.map((l, i) => <li key={i}>{l}</li>)}</ul>
        </section>
      )}
    </div>
  );
}
