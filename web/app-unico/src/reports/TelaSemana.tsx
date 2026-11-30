import { useMemo, useState, type ReactNode } from "react";
import { LoaderCircle, RefreshCw } from "lucide-react";
import { useCliente } from "../contexto";
import { ExtrairSemana, Preparar } from "../replay/AcoesSemana";
import Fila from "../replay/Fila";
import { Fechamento, FormVeredito } from "../replay/Julgar";
import { AbrirDrive, AbrirPerfil, AbrirPlanilha } from "../replay/Abrir";
import PunirDali from "../replay/PunirDali";
import Quadro from "../replay/Quadro";
import Previa, { LimparDemos } from "../replay/Previa";
import { replay, useFila, type ApiReplay } from "../replay/dados";
import {
  ENDERECO_CLASSICO, mapaTela, reportsSemana, roundTela, situacaoDemo, tempo, textoReport, tomDaDecisao, useLeituraDaChave,
  type Jogador, type Leitura, type Partida, type Resumo, type Semana, type Veredito, type Vereditos,
} from "./dados";

// Replay GC > Semana: extrair uma semana nova e baixar as demos (pelo Replay GC deste PC, com a fila dele) e, embaixo, a
// semana da planilha, com veredito (vai para o quadro do time) e fechamento (só neste PC). Gravar na planilha e limpar
// demos passam por prévia, Preparar e Confirmar. Nick e ID só no detalhe do jogador aberto. Tudo o que vem do report é texto: sem HTML e sem link.

type Api = ReturnType<typeof reportsSemana>;

export default function TelaSemana() {
  const cliente = useCliente();
  const api = useMemo(() => (cliente ? reportsSemana(cliente) : null), [cliente]);
  const motor = useMemo(() => (cliente ? replay(cliente) : null), [cliente]);
  const fila = useFila(motor);
  return (
    <div className="tela-hist tela-semana">
      <p className="texto-2 pequeno">Gravar na planilha e limpar demos pedem prévia, Preparar e Confirmar; extrair o resto continua no
        Replay clássico (<span className="mono">{ENDERECO_CLASSICO}</span>).</p>
      <Quadro />
      {motor && <ExtrairSemana api={motor} depois={fila.reler} />}
      {motor && <Fila api={motor} fila={fila} />}
      {api && motor ? <Semanas api={api} motor={motor} depois={fila.reler} />
        : <p className="aviso-fonte" role="status">Abra pelo app para ver a semana.</p>}
    </div>
  );
}

function Lendo() {
  return <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo...</p>;
}

function Erro({ texto }: { texto: string }) {
  return <p className="faixa-erro" role="alert">{texto}</p>;
}

function Semanas({ api, motor, depois }: { api: Api; motor: ApiReplay; depois: () => void }) {
  const [vez, setVez] = useState(0);                       // "Atualizar" lê tudo de novo
  const [escolha, setEscolha] = useState("");
  const [aberto, setAberto] = useState<{ semana: string; id: string } | null>(null);
  const semanas = useLeituraDaChave(() => api.semanas(), `semanas|${vez}`);
  const todas = semanas.dados?.semanas ?? [];
  // como o clássico: lista na ordem da resposta e, sem escolha do staff, abre a última
  const semana: Semana | undefined = todas.find((s) => s.nome === escolha) ?? todas[todas.length - 1];
  const [gravou, setGravou] = useState(0);                 // salvou veredito ou fechamento: relê a semana
  const chave = semana ? `${semana.nome}|${vez}|${gravou}` : null;
  const linhas = useLeituraDaChave(() => api.linhas(semana!.nome), chave);
  const vereditos = useLeituraDaChave(() => api.vereditos(semana!.nome), chave);
  const jogadores = linhas.dados?.jogadores ?? [];
  const jogador = aberto && aberto.semana === semana?.nome ? jogadores.find((j) => j.id_gc === aberto.id) : undefined;
  const atualizar = <button className="botao" onClick={() => setVez((v) => v + 1)}><RefreshCw size={14} aria-hidden="true" />Atualizar</button>;

  if (semanas.carregando) return <Lendo />;
  if (semanas.erro) return <><Erro texto={semanas.erro} /><div>{atualizar}</div></>;
  if (!semana) return <><p className="aviso-fonte" role="status">A planilha não tem nenhuma semana.</p><div>{atualizar}</div></>;

  return (
    <>
      <div className="barra-busca">
        <label>Semana
          <select className="campo" value={semana.nome} onChange={(e) => { setEscolha(e.target.value); setAberto(null); }}>
            {todas.map((s) => <option key={s.nome} value={s.nome}>{s.nome}</option>)}
          </select>
        </label>
        {semana.situacao === "extraida" && <span className="selo">Falta gravar na planilha</span>}
        {semana.situacao === "gravada" && <span className="selo selo-ok">Gravada na planilha</span>}
        {semana.situacao === "ilegivel" && <span className="selo selo-perigo" role="alert">Erro: não li a situação da semana</span>}
        <span className="texto-2 pequeno">{semana.jogadores} {semana.jogadores === 1 ? "jogador" : "jogadores"} · {semana.partidas} {semana.partidas === 1 ? "partida" : "partidas"} · {semana.reports} {semana.reports === 1 ? "report" : "reports"}
          {" · "}<span title="Não conta as notas externas nem o quadro do time">{semana.sem_veredito} sem veredito</span>
          {semana.ignorados ? ` · ${semana.ignorados} de cheat e smurf fora` : ""}</span>
        {atualizar}
      </div>
      <div className="caso-decidir">
        <Preparar key={semana.nome} api={motor} semana={semana.nome} rotulo="Baixar as demos da semana" depois={depois} />
        <Previa key={`planilha|${chave}`} pedido={{ acao: "planilha", semana: semana.nome }} rotulo="Gravar na planilha" />
        <AbrirPlanilha />
      </div>
      <LimparDemos key={`limpar|${chave}`} semana={semana.nome} />
      {linhas.carregando ? <Lendo /> : linhas.erro ? <Erro texto={linhas.erro} /> : (
        <>
          {vereditos.erro && <Erro texto={vereditos.erro} />}
          <div className="lista-detalhe largo">
            <div className="lista pares" role="listbox" aria-label="Jogadores">
              {jogadores.length === 0 ? <p className="lista-vazia texto-3">Nenhum report de toxicidade ou antijogo nesta semana.</p>
                : jogadores.map((j) => (
                  // a lista não mostra nick nem ID: só o número da planilha, as contagens e o estado
                  <button key={j.id_gc} role="option" aria-selected={jogador?.id_gc === j.id_gc}
                          className={jogador?.id_gc === j.id_gc ? "item atual" : "item"} onClick={() => setAberto({ semana: semana.nome, id: j.id_gc })}>
                    <span className="item-titulo">Nº {j.num} · {estadoDoJogador(j)}</span>
                    <span className="item-passo">{j.total} {j.total === 1 ? "report" : "reports"} · {j.partidas.length} {j.partidas.length === 1 ? "partida" : "partidas"}</span>
                  </button>
                ))}
            </div>
            {jogador ? <Detalhe key={`${chave}|${jogador.id_gc}`} api={api} jogador={jogador} vereditos={vereditos}
                                motor={motor} semana={semana.nome} gravar={() => setGravou((g) => g + 1)}
                                preparar={<Preparar api={motor} semana={semana.nome} partidas={jogador.partidas.map((p) => p.id)}
                                                    rotulo="Baixar as demos deste jogador" depois={depois} />} />
              : <article className="detalhe" aria-label="Jogador aberto"><p className="texto-3">Escolha um jogador.</p></article>}
          </div>
        </>
      )}
    </>
  );
}

function estadoDoJogador(j: Jogador): string {
  if (j.banido) return "banido";
  if (j.finalizado) return "finalizado";
  if (j.sem_veredito) return `${j.sem_veredito} sem veredito`;
  return "decidido";
}

type Julgamento = { motor: ApiReplay; semana: string; gravar: () => void };

function Detalhe({ api, jogador: j, vereditos, preparar, motor, semana, gravar }: Julgamento & {
  api: Api; jogador: Jogador; vereditos: Leitura<Vereditos>; preparar: ReactNode;
}) {
  const final = vereditos.dados?.finais.find((f) => f.id_gc === j.id_gc);
  return (
    <article className="detalhe semana-detalhe" aria-label="Jogador aberto">
      {j.banido && <p className="faixa-erro">Jogador já banido na GC: não precisa analisar.</p>}
      <div>
        <div className="detalhe-topo"><h2>{j.nick}</h2><span className="selo selo-neutro">Nº {j.num}</span></div>
        <p className="texto-3 pequeno">ID GC <span className="mono">{j.id_gc}</span> · {j.total} {j.total === 1 ? "report" : "reports"} de {j.reporters} {j.reporters === 1 ? "pessoa" : "pessoas"}
          {" · "}{j.toxi} de toxicidade · {j.anti} de antijogo</p>
        <div className="caso-decidir"><AbrirPerfil jogador={j.id_gc} /></div>
        <LimparDemos semana={semana} jogador={j.id_gc} />
      </div>
      {j.partidas.length > 0 && preparar}
      {j.finalizado && (
        <div className="semana-final">
          <p><Decisao texto={j.decisao_final} /> Finalizado{final ? ` em ${final.quando} · partidas ${final.partidas.join(", ")}` : ""}</p>
          {final?.texto && <p className="texto-cru">{final.texto}</p>}
          {final?.obs && <p className="texto-cru texto-2">{final.obs}</p>}
        </div>
      )}
      {j.partidas.map((p) => <CartaoPartida key={p.id} api={api} jogador={j} partida={p} vereditos={vereditos}
                                            julgar={{ motor, semana, gravar }} />)}
      {/* sem os vereditos lidos não se fecha: o texto sairia sem o que já foi decidido */}
      {j.partidas.length > 0 && vereditos.dados && <Fechamento api={motor} semana={semana} depois={gravar} jogador={j} vereditos={vereditos.dados} />}
      {vereditos.dados && <PunirDali jogador={j} vereditos={vereditos.dados} />}
    </article>
  );
}

function Decisao({ texto }: { texto: string }) {
  return <span className={`decisao ${tomDaDecisao(texto)}`}>{texto || "Sem decisão"}</span>;
}

function Provas({ provas }: { provas: string[] }) {
  // texto selecionável, nunca link: o endereço vem do report e ninguém o conferiu
  if (!provas.length) return null;
  return <ul className="semana-provas mono">{provas.map((u, i) => <li key={`${i}-${u}`}>{u}</li>)}</ul>;
}

function CartaoPartida({ api, jogador, partida: p, vereditos, julgar }: {
  api: Api; jogador: Jogador; partida: Partida; vereditos: Leitura<Vereditos>; julgar: Julgamento;
}) {
  const [vendo, setVendo] = useState(false);
  const meu = vereditos.dados?.vereditos.find((v) => v.partida === p.id && v.id_gc === jogador.id_gc);
  // duas leituras: se uma diz que tem veredito e a outra não (ou outra decisão), o arquivo mudou no meio
  const mudou = Boolean(vereditos.dados) && (p.tem_veredito !== Boolean(meu) || (meu !== undefined && meu.decisao !== p.decisao));
  const rascunhos = (vereditos.dados?.rascunhos ?? []).filter((r) => r.partida === p.id);
  const proprio = rascunhos.find((r) => r.id_gc === jogador.id_gc);
  const outros = rascunhos.filter((r) => r.id_gc !== jogador.id_gc);
  return (
    <section className="partida" aria-label={`Partida ${p.id}`}>
      <div className="partida-topo">
        <div>
          <h3>Partida <span className="mono">{p.id}</span>{p.lobby ? <small className="texto-3"> · lobby {p.lobby}</small> : null}</h3>
          <p className="texto-3 pequeno">{mapaTela(p)} · reportado {p.reports.length} {p.reports.length === 1 ? "vez" : "vezes"} por
            {" "}{p.reporters} {p.reporters === 1 ? "pessoa" : "pessoas"} · {situacaoDemo(p)}</p>
        </div>
        {p.limpa && <button className="botao" aria-expanded={vendo} onClick={() => setVendo((v) => !v)}>{vendo ? "Fechar resumo" : "Ver resumo"}</button>}
      </div>
      {p.info_ilegivel && <p className="faixa-erro" role="alert">Erro: não li os avisos desta partida.</p>}
      {p.conferencia.length > 0 && <p className="semana-aviso"><b>Conferir ID e demo:</b> {p.conferencia.join(" ")}</p>}
      {p.sem_log && <p className="semana-aviso">Sem log do admin.</p>}
      <table className="tabela">
        <thead><tr><th>Quem reportou</th><th>ID GC</th><th>Motivo</th><th>Round</th><th>Horário</th></tr></thead>
        <tbody>
          {p.reports.map((r, i) => (
            <tr key={i}><td>{r.por}</td><td className="mono">{r.id_reporter}</td><td>{r.motivo}</td>
              <td title={`Na GC: ${r.round}`}>{roundTela(r.round)}</td><td className="texto-2">{r.hora}</td></tr>
          ))}
        </tbody>
      </table>
      <div className="semana-veredito">
        {vereditos.carregando ? <Lendo />
          : vereditos.erro ? <p className="texto-2">{p.tem_veredito ? <><Decisao texto={p.decisao} /> Detalhe não lido.</> : "Veredito: não consegui ler."}</p>
          : mudou ? <p className="faixa-erro" role="alert">O veredito mudou durante a leitura. Use Atualizar.</p>
          : meu ? <VereditoDado partida={p} veredito={meu} />
          : <p className="texto-3">Sem veredito</p>}
        {/* só com a leitura certa: sem ela (ou com as duas discordando) não se grava por cima */}
        {vereditos.dados && !mudou && (
          <FormVeredito api={julgar.motor} semana={julgar.semana} jogador={jogador.id_gc} depois={julgar.gravar} partida={p}
                        veredito={meu} rascunho={proprio} />
        )}
        <AbrirDrive semana={julgar.semana} jogador={jogador.id_gc} partida={p.id} provas={[...(meu?.provas ?? []), ...(proprio?.provas ?? [])]} />
        {!meu && proprio && <div><p className="texto-3 pequeno">Rascunho</p><p className="texto-cru">{proprio.texto}</p><Provas provas={proprio.provas} /></div>}
        {outros.length > 0 && (
          <div>
            <p className="texto-3 pequeno">Também nesta partida</p>
            {outros.map((o) => (
              <div key={o.id_gc}><p className="texto-cru"><b>{o.nome || o.id_gc}</b> {o.texto}</p><Provas provas={o.provas} /></div>
            ))}
          </div>
        )}
      </div>
      {p.limpa && vendo && <ResumoPartida api={api} partida={p.id} />}
    </section>
  );
}

function VereditoDado({ partida, veredito }: { partida: Partida; veredito: Veredito }) {
  const [copia, setCopia] = useState<"" | "ok" | "falhou">("");
  const texto = textoReport(partida, veredito);
  const copiar = async () => {
    try { await navigator.clipboard.writeText(texto); setCopia("ok"); } catch { setCopia("falhou"); }
  };
  return (
    <>
      <div className="partida-topo">
        <p><Decisao texto={veredito.decisao} /> <span className="texto-3 pequeno">{veredito.quando}</span></p>
        <button className="botao" onClick={copiar}>{copia === "ok" ? "Copiado" : "Copiar report"}</button>
      </div>
      {veredito.texto && <p className="texto-cru">{veredito.texto}</p>}
      <Provas provas={veredito.provas} />
      {copia === "falhou" && (
        <label className="semana-copia">Não consegui copiar. Selecione e copie daqui:
          <textarea readOnly rows={3} value={texto} onFocus={(e) => e.target.select()} />
        </label>
      )}
    </>
  );
}

// ------------------------------------------------------------------ resumo de uma partida limpa
function ResumoPartida({ api, partida }: { api: Api; partida: string }) {
  const [vez, setVez] = useState(0);
  const r = useLeituraDaChave(() => api.resumo(partida), `${partida}|${vez}`);
  if (r.carregando) return <Lendo />;
  if (r.erro || !r.dados) {
    return <><Erro texto={r.erro ?? "Erro de leitura."} /><div><button className="botao" onClick={() => setVez((v) => v + 1)}>Tentar de novo</button></div></>;
  }
  return <CorpoResumo d={r.dados} />;
}

function CorpoResumo({ d }: { d: Resumo }) {
  const nomes = new Map(d.jogadores.map((x) => [x.j, x.nome]));
  const quem = (j: string, nome?: string) => nomes.get(j) || nome || "?";
  return (
    <div className="resumo" role="region" aria-label={`Resumo da partida ${d.partida}`}>
      <p className="texto-3 pequeno">Limpa em {d.limpo_em || "?"}. Só ficaram os textos; os tempos são do relógio da demo.</p>
      <Bloco titulo="Reports" linhas={d.reports.map((x) => `${x.por} reportou ${x.reportado} · ${x.motivo} · round ${roundTela(x.round)} · ${x.data}`)} />
      {d.falas.map((f) => <Bloco key={f.j} titulo={`Falou: ${quem(f.j)}`} linhas={f.linhas.map((l) => `${tempo(l.ini)}  ${l.texto}`)} />)}
      <Bloco titulo="Chat" linhas={d.chat.map((c) => `${tempo(c.tick / 64)}  ${quem(c.j, c.nome)}${c.time ? " (time)" : ""}: ${c.texto}`)} />
      <Bloco titulo="TK" linhas={d.tks.map((m) => `${tempo(m.tick / 64)}  ${quem(m.autor)} matou ${quem(m.vitima)} (${m.arma})`)} />
      <Bloco titulo="Saídas" linhas={d.saidas.map((s) => `${tempo(s.tick / 64)}  ${quem(s.j)} ${s.motivo}`)} />
    </div>
  );
}

function Bloco({ titulo, linhas }: { titulo: string; linhas: string[] }) {
  if (!linhas.length) return null;
  return (
    <div>
      <h4>{titulo} ({linhas.length})</h4>
      <ul>{linhas.map((t, i) => <li key={i} className="texto-cru">{t}</li>)}</ul>
    </div>
  );
}
