import { useEffect, useMemo, useState, type ReactNode } from "react";
import { LoaderCircle, RefreshCw, Search, Trash2, TriangleAlert } from "lucide-react";
import { useCliente } from "../contexto";
import type { ClienteApi } from "../api";
import { reportsSemana, useLeituraDaChave } from "../reports/dados";
import { ABRE_NAVEGADOR, Preparar } from "../replay/AcoesSemana";
import { replay, usePedido } from "../replay/dados";
import { Aviso } from "../replay/Fila";
import { ferramentas, mb, mensagemFerramenta, type Diagnostico, type EstadoReplay, type PreviaAntigos, type PreviaSemana } from "./dados";

// Ferramentas (passo 4). Quem apaga segue SEMPRE: prévia -> escolha -> confirmação na tela ("Entendo que não dá para
// desfazer") -> ação com o mesmo previa_id. Mudou algo no meio: o servidor recusa e a tela pede a prévia de novo.

function useApi() {
  const cliente = useCliente();
  return useMemo(() => (cliente ? ferramentas(cliente) : null), [cliente]);
}

function AvisoReplay({ estado }: { estado?: EstadoReplay }) {
  if (estado === "aberto") return <p className="destaque destaque-acento"><TriangleAlert size={16} aria-hidden="true" />O Replay clássico está aberto: partidas na fila ou gerando nunca entram na limpeza.</p>;
  if (estado === "ilegivel") return <p className="destaque destaque-aviso"><TriangleAlert size={16} aria-hidden="true" />Não consegui saber o que o Replay clássico está fazendo. Por segurança, apagar fica bloqueado.</p>;
  return null;
}

/** Caixa de confirmação comum: resumo do que sai, "Entendo..." e o botão de apagar. */
export function Confirmar({ resumo, aoConfirmar, aoVoltar, ocupado }: { resumo: ReactNode; aoConfirmar: () => void; aoVoltar: () => void; ocupado: boolean }) {
  const [ciente, setCiente] = useState(false);
  return (
    <div className="confirmar" role="alertdialog" aria-label="Confirmar exclusão">
      <p className="confirmar-titulo"><Trash2 size={16} aria-hidden="true" />{resumo}</p>
      <label className="marcar"><input type="checkbox" checked={ciente} onChange={(e) => setCiente(e.target.checked)} />Entendo que não dá para desfazer</label>
      <div className="comparar-acoes">
        <button className="botao" onClick={aoVoltar} disabled={ocupado}>Voltar</button>
        <button className="botao perigo-cheio" onClick={aoConfirmar} disabled={!ciente || ocupado}>
          {ocupado ? <LoaderCircle size={15} className="girando" aria-hidden="true" /> : <Trash2 size={15} aria-hidden="true" />}Apagar
        </button>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ Arquivos antigos
export function TelaArquivos() {
  const api = useApi();
  const [previa, setPrevia] = useState<PreviaAntigos | null>(null);
  const [marcados, setMarcados] = useState<Set<string>>(new Set());
  const [etapa, setEtapa] = useState<"lendo" | "escolha" | "confirmar" | "fim">("lendo");
  const [msg, setMsg] = useState("");
  const [ocupado, setOcupado] = useState(false);

  const verPrevia = async () => {
    if (!api) return;
    setEtapa("lendo"); setMsg("");
    try {
      const p = await api.antigosPrevia();
      setPrevia(p);
      setMarcados(new Set([...p.demos.map((d) => `d:${d.id}`), ...p.partidas.map((x) => `p:${x.id}`)]));
      setEtapa("escolha");
    } catch (e) { setMsg(mensagemFerramenta(e)); setEtapa("fim"); }
  };
  useEffect(() => { verPrevia(); }, [api]);   // eslint-disable-line react-hooks/exhaustive-deps

  const alternar = (k: string) => setMarcados((s) => { const n = new Set(s); if (n.has(k)) n.delete(k); else n.add(k); return n; });
  const escolhidos = previa ? {
    demos: previa.demos.filter((d) => marcados.has(`d:${d.id}`)), partidas: previa.partidas.filter((x) => marcados.has(`p:${x.id}`)),
  } : { demos: [], partidas: [] };
  const mbEscolhido = [...escolhidos.demos, ...escolhidos.partidas].reduce((a, x) => a + (Number(x.mb) || 0), 0);
  const nEscolhido = escolhidos.demos.length + escolhidos.partidas.length;

  const apagar = async () => {
    if (!api || !previa) return;
    setOcupado(true);
    try {
      await api.antigosApagar(escolhidos.demos.map((d) => d.id), escolhidos.partidas.map((x) => x.id), previa.previa_id);
      setMsg("Apagado."); setEtapa("fim");
    } catch (e) { setMsg(mensagemFerramenta(e)); setEtapa("fim"); }
    finally { setOcupado(false); }
  };

  if (!api) return <p className="aviso-tela">Abra pelo app.</p>;
  return (
    <div className="tela-hist">
      <div className="barra-busca">
        <span className="texto-2">O que passou do prazo de guarda. Só sai o que você marcar e confirmar; provas, vereditos e o resumo de cada partida ficam.</span>
        <button className="botao" onClick={verPrevia} disabled={etapa === "lendo" || ocupado}><RefreshCw size={14} aria-hidden="true" />Ver prévia de novo</button>
      </div>
      {etapa === "lendo" && <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Montando a prévia...</p>}
      {msg && <p className={msg === "Apagado." ? "destaque destaque-acento" : "aviso-fonte"} role="status">{msg}</p>}
      {previa && etapa !== "lendo" && (
        <>
          <AvisoReplay estado={previa.replay_classico} />
          <section className="detalhe" aria-label="Prévia">
            {previa.demos.length + previa.partidas.length === 0 ? <p className="texto-3">Nada passou do prazo.</p> : (
              <table className="tabela">
                <thead><tr><th /><th>Item</th><th>Por quê</th><th className="num">Tamanho</th></tr></thead>
                <tbody>
                  {previa.demos.map((d) => (
                    <tr key={`d${d.id}`}><td><input type="checkbox" aria-label={`Demo ${d.nome || d.id}`} checked={marcados.has(`d:${d.id}`)}
                      disabled={etapa !== "escolha"} onChange={() => alternar(`d:${d.id}`)} /></td>
                      <td>Demo {d.nome || d.id}</td><td className="texto-2">{d.motivo}</td><td className="num">{mb(d.mb)}</td></tr>
                  ))}
                  {previa.partidas.map((x) => (
                    <tr key={`p${x.id}`}><td><input type="checkbox" aria-label={`Partida ${x.id}`} checked={marcados.has(`p:${x.id}`)}
                      disabled={etapa !== "escolha"} onChange={() => alternar(`p:${x.id}`)} /></td>
                      <td>Replay da partida {x.id}</td><td className="texto-2">{x.motivo}</td><td className="num">{mb(x.mb)}</td></tr>
                  ))}
                </tbody>
              </table>
            )}
            {previa.bloqueadas_sem_resumo.length > 0 && (
              <p className="ficha-falha">Ficam sem apagar (ainda sem resumo guardado): {previa.bloqueadas_sem_resumo.map((i) => `#${i}`).join(", ")}.</p>
            )}
          </section>
          {etapa === "escolha" && nEscolhido > 0 && (
            <div className="comparar-acoes">
              <button className="botao perigo" disabled={previa.replay_classico === "ilegivel"} onClick={() => setEtapa("confirmar")}>
                <Trash2 size={15} aria-hidden="true" />Apagar {nEscolhido} {nEscolhido === 1 ? "item" : "itens"} ({mb(mbEscolhido)})
              </button>
            </div>
          )}
          {etapa === "confirmar" && (
            <Confirmar ocupado={ocupado} aoVoltar={() => setEtapa("escolha")} aoConfirmar={apagar}
                       resumo={<>Apagar {nEscolhido} {nEscolhido === 1 ? "item" : "itens"} e liberar {mb(mbEscolhido)}?</>} />
          )}
        </>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ Demos da semana
export function TelaDemos() {
  const api = useApi();
  const [semana, setSemana] = useState("");
  const [semVeredito, setSemVeredito] = useState(false);
  const [soltas, setSoltas] = useState(false);
  const [previa, setPrevia] = useState<PreviaSemana | null>(null);
  const [etapa, setEtapa] = useState<"inicio" | "lendo" | "escolha" | "confirmar" | "fim">("inicio");
  const [msg, setMsg] = useState("");
  const [ocupado, setOcupado] = useState(false);

  const cliente = useCliente();
  const motor = useMemo(() => (cliente ? replay(cliente) : null), [cliente]);
  const mostrar = usePedido();

  const verPrevia = async (sv = semVeredito, so = soltas, nome = semana) => {
    if (!api || !nome.trim()) return;
    setEtapa("lendo"); setMsg("");
    try { setPrevia(await api.semanaPrevia(nome.trim(), sv, so)); setEtapa("escolha"); }
    catch (e) { setPrevia(null); setMsg(mensagemFerramenta(e)); setEtapa("fim"); }
  };
  // trocar uma opção muda o que sai: a prévia é refeita (o previa_id vale só para as opções com que foi feita)
  const opcao = (sv: boolean, so: boolean) => { setSemVeredito(sv); setSoltas(so); if (previa) verPrevia(sv, so); };

  const apagar = async () => {
    if (!api || !previa) return;
    setOcupado(true);
    try {
      await api.semanaLimpar(previa.semana, previa.com_sem_veredito, previa.com_soltas, previa.previa_id);
      setMsg("Apagado."); setEtapa("fim");
    } catch (e) { setMsg(mensagemFerramenta(e)); setEtapa("fim"); }
    finally { setOcupado(false); }
  };

  if (!api) return <p className="aviso-tela">Abra pelo app.</p>;
  const sai = previa?.partidas.filter((p) => p.apagara) ?? [];
  return (
    <div className="tela-hist">
      <p className="texto-2 pequeno">Escolha a semana para ver o que cada partida ocupa neste PC e o que pode sair. Limpar tira só a
        demo e o replay pesado: o resumo, as provas e os vereditos ficam.</p>
      {cliente && <SemanasDaPlanilha cliente={cliente} escolhida={semana}
                                     aoEscolher={(n) => { setSemana(n); verPrevia(semVeredito, soltas, n); }} />}
      <form className="barra-busca" onSubmit={(e) => { e.preventDefault(); verPrevia(); }}>
        <label>Semana<input className="campo" value={semana} onChange={(e) => setSemana(e.target.value)} placeholder="Semana 98" maxLength={20} /></label>
        <label className="marcar"><input type="checkbox" checked={semVeredito} onChange={(e) => opcao(e.target.checked, soltas)} />Incluir sem veredito</label>
        <label className="marcar"><input type="checkbox" checked={soltas} onChange={(e) => opcao(semVeredito, e.target.checked)} />Incluir demos soltas</label>
        <button className="botao primario" type="submit" disabled={!semana.trim() || etapa === "lendo"}><Search size={15} aria-hidden="true" />Ver prévia</button>
      </form>
      {etapa === "lendo" && <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Montando a prévia...</p>}
      {msg && <p className={msg === "Apagado." ? "destaque destaque-acento" : "aviso-fonte"} role="status">{msg}</p>}
      {previa && etapa !== "lendo" && (
        <>
          <AvisoReplay estado={previa.replay_classico} />
          <section className="detalhe" aria-label="Prévia da semana">
            <p className="texto-2">{sai.length} partidas saem ({mb(previa.mb_total)}). Decididas: {mb(previa.mb_decididas)} ·
              sem veredito: {previa.sem_veredito} ({mb(previa.mb_sem_veredito)}) · soltas: {previa.soltas} ({mb(previa.mb_soltas)}) · em uso: {previa.ocupadas}</p>
            <table className="tabela">
              <thead><tr><th>Partida</th><th>Situação</th><th className="num">Demo</th><th className="num">Replay</th><th>Sai?</th><th></th></tr></thead>
              <tbody>
                {previa.partidas.map((p) => (
                  <tr key={p.id} className={p.apagara ? "" : "texto-3"}>
                    <td className="mono">#{p.id}</td>
                    <td>{p.ocupada ? "Em uso no Replay" : p.decidida ? "Decidida" : "Sem veredito"}</td>
                    <td className="num">{mb(p.demo_mb)}</td><td className="num">{mb(p.replay_mb)}</td>
                    <td>{p.apagara ? "Sai" : "Fica"}</td>
                    <td>{p.demo_mb > 0 && motor && (
                      <button type="button" className="botao" disabled={mostrar.ocupado} aria-label={`Mostrar a demo da partida ${p.id}`}
                              onClick={() => mostrar.pedir(() => motor.mandar("mostrar_demo", { partida: p.id }))}>Mostrar a demo</button>
                    )}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <Aviso aviso={mostrar.aviso} />
            {motor && (
              <>
                <Preparar key={previa.semana} api={motor} semana={previa.semana} rotulo="Baixar as demos que faltam" depois={() => {}} />
                <p className="texto-3 pequeno">{ABRE_NAVEGADOR}</p>
              </>
            )}
            {previa.bloqueadas_sem_resumo.length > 0 && (
              <p className="ficha-falha">Ficam (ainda sem resumo guardado): {previa.bloqueadas_sem_resumo.map((i) => `#${i}`).join(", ")}.</p>
            )}
          </section>
          {etapa === "escolha" && previa.mb_total > 0 && (
            <div className="comparar-acoes">
              <button className="botao perigo" disabled={previa.replay_classico === "ilegivel"} onClick={() => setEtapa("confirmar")}>
                <Trash2 size={15} aria-hidden="true" />Limpar {previa.semana} ({mb(previa.mb_total)})
              </button>
            </div>
          )}
          {etapa === "confirmar" && (
            <Confirmar ocupado={ocupado} aoVoltar={() => setEtapa("escolha")} aoConfirmar={apagar}
                       resumo={<>Apagar as demos de {sai.length} partidas{previa.com_soltas ? ` e ${previa.soltas} soltas` : ""} da {previa.semana}?</>} />
          )}
        </>
      )}
    </div>
  );
}

/** As semanas da planilha, para não ter de digitar o nome. Se não der para ler, o campo continua valendo. */
function SemanasDaPlanilha({ cliente, escolhida, aoEscolher }: { cliente: ClienteApi; escolhida: string; aoEscolher: (n: string) => void }) {
  const api = useMemo(() => reportsSemana(cliente), [cliente]);
  const lido = useLeituraDaChave(() => api.semanas(), "semanas");
  if (lido.carregando) return <p className="texto-3 pequeno">Lendo as semanas...</p>;
  if (lido.erro || !lido.dados) return <p className="texto-3 pequeno">Não li as semanas da planilha: digite o nome abaixo.</p>;
  return (
    <div className="pilulas" role="listbox" aria-label="Semanas da planilha">
      {lido.dados.semanas.map((s) => (
        <button key={s.nome} type="button" role="option" aria-selected={s.nome === escolhida} className={s.nome === escolhida ? "pilula atual" : "pilula"}
                onClick={() => aoEscolher(s.nome)}>{s.nome} · {s.partidas}</button>
      ))}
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
  if (!api) return <p className="aviso-tela">Abra pelo app.</p>;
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
