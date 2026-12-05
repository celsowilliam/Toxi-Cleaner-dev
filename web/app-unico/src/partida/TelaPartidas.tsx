import Preparando from "./Preparando";
import { useMemo, useState } from "react";
import { LoaderCircle, RefreshCw } from "lucide-react";
import { useCliente } from "../contexto";
import { contarDecisoes } from "../historico/Telas";
import { tomDaDecisao, useLeituraDaChave } from "../reports/dados";
import PartidaAvulsa from "../replay/PartidaAvulsa";
import {
  lerQuadro, mapaImportado, partidaDados, pulados, textoAviso, useImportacao,
  type Api, type Importacao, type PartidaLista, type Quadro, type Rascunho, type Veredito,
} from "./dados";
import {
  ABAS, mensagemPartida, partidaPaginas, type Aba, type ApiPaginas, type PartidaReplay, type Vereditos,
} from "./paginas";

// Partida. Em cima, baixar uma partida avulsa e a fila do Replay; embaixo, só leitura. A lista vem das pastas do Replay GC (`partida/lista`, passo 7) e não depende da importação; as
// páginas antigas (replay, voz, chat, log, alertas, provas) abrem num iframe de outra origem. Os dados importados
// (passo 5) são uma aba a mais, e as partidas que só existem neles vão no fim da lista.
// Nick e ID de jogador só no detalhe da partida aberta. Tudo o que vem do banco é texto: sem HTML e sem link.

export default function TelaPartidas() {
  const cliente = useCliente();
  const apis = useMemo(() => (cliente ? { imp: partidaDados(cliente), pag: partidaPaginas(cliente) } : null), [cliente]);
  return (
    <div className="tela-hist tela-semana tela-partida">
      {apis ? <><PartidaAvulsa cliente={cliente!} /><Partidas api={apis.imp} paginas={apis.pag} /></>
        : <p className="aviso-fonte" role="status">Sem conexão com o app.</p>}
    </div>
  );
}

function Lendo() {
  return <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo...</p>;
}

function Erro({ texto }: { texto: string }) {
  return <p className="faixa-erro" role="alert">{texto}</p>;
}

/** Como `useLeituraDaChave`, com as frases de erro das rotas de `partida`. */
function useDoReplay<T>(ler: () => Promise<T>, chave: string | null): { carregando: boolean; dados?: T; erro?: string } {
  const r = useLeituraDaChave(
    () => ler().then((dados) => ({ dados, erro: undefined }), (e) => ({ dados: undefined, erro: mensagemPartida(e) })), chave);
  return { carregando: r.carregando, dados: r.dados?.dados, erro: r.dados?.erro ?? r.erro };
}

function Partidas({ api, paginas }: { api: Api; paginas: ApiPaginas }) {
  const [vez, setVez] = useState(0);
  const [aberta, setAberta] = useState<string | null>(null);
  const doReplay = useDoReplay(() => paginas.lista(), String(vez));
  const importacao = useImportacao(api, vez);
  const estado = importacao?.dados;
  // a lista importada só é pedida depois de saber o estado, e de novo quando ele muda: o fim da importação não passa batido
  const chave = importacao ? `${vez}|${estado?.situacao}|${estado?.ultima_importacao}` : null;
  const importadas = useLeituraDaChave(() => api.lista(), chave);
  const partidas = doReplay.dados?.partidas ?? [];
  const soImportadas = (importadas.dados?.partidas ?? []).filter((i) => !partidas.some((p) => p.id === i.id));
  const partida = partidas.find((p) => p.id === aberta);
  const importada = importadas.dados?.partidas.find((p) => p.id === aberta);
  const item = (id: string) => ({
    role: "option", "aria-selected": id === aberta, className: id === aberta ? "item atual" : "item",
    onClick: () => setAberta(id),
  });

  return (
    <>
      <div className="barra-busca">
        {importacao ? estado && <EstadoImportacao d={estado} /> : <Lendo />}
        <button className="botao" onClick={() => setVez((v) => v + 1)}><RefreshCw size={14} aria-hidden="true" />Atualizar</button>
      </div>
      {importacao?.erro && <Erro texto={`Estado da importação: ${importacao.erro}`} />}
      {estado && <AvisosImportacao d={estado} />}
      {importadas.erro && <Erro texto={`Dados importados: ${importadas.erro}`} />}
      {doReplay.dados?.erro_vereditos && (
        <p className="semana-aviso" role="alert">Não deu para ler os vereditos do Replay ({doReplay.dados.erro_vereditos}).</p>
      )}
      {doReplay.carregando ? <Lendo /> : doReplay.erro ? <Erro texto={doReplay.erro} /> : (
        <div className="lista-detalhe largo">
          <div className="lista pares" role="listbox" aria-label="Partidas">
            {partidas.length + soImportadas.length === 0 && (
              <p className="lista-vazia texto-3">Nenhuma partida no Replay deste PC.</p>
            )}
            {partidas.map((p) => (
              <button key={p.id} {...item(p.id)}>
                <span className="item-titulo">Partida {p.id}<Etiquetas conferir={p.conferir} /></span>
                <span className="item-passo">{resumoDoReplay(p)}</span>
              </button>
            ))}
            {soImportadas.map((p) => (
              <button key={p.id} {...item(p.id)}>
                <span className="item-titulo">Partida {p.id}</span>
                <span className="item-passo">só nos dados importados · {resumoDaLinha(p)}</span>
              </button>
            ))}
          </div>
          {partida || importada ? (
            <DetalhePartida key={`${vez}|${aberta}`} api={api} paginas={paginas} id={aberta!} doReplay={partida}
                            importada={importada} temDados={!!estado?.tem_dados} chaveImportada={`${chave}|${aberta}`} />
          ) : <article className="detalhe" aria-label="Partida aberta"><p className="texto-3">Escolha uma partida.</p></article>}
        </div>
      )}
    </>
  );
}

function resumoDoReplay(p: PartidaReplay): string {
  const v = p.veredito;
  return [mapaImportado(p.mapa), p.pronta ? "" : p.limpa ? "limpa: ficou só o resumo" : "sem replay",
    v === null ? "veredito: não deu para ler" : v.vereditos.map((x) => x.decisao).join(", "),
    v?.pendentes ? `${v.pendentes} sem veredito` : ""].filter(Boolean).join(" · ");
}

function resumoDaLinha(p: PartidaLista): string {
  return [p.data || "sem data", mapaImportado(p.mapa), `${p.vereditos} ${p.vereditos === 1 ? "veredito" : "vereditos"}`,
    p.tem_resumo ? "com resumo" : ""].filter(Boolean).join(" · ");
}

function Etiquetas({ conferir }: { conferir: boolean | null }) {
  if (conferir === false) return null;
  return <span className="etiqueta-aviso">{conferir ? "Conferir ID e demo" : "Não li o info: confira ID e demo"}</span>;
}

function EstadoImportacao({ d }: { d: Importacao }) {
  const quando = d.ultima_importacao ? `Última importação: ${d.ultima_importacao}` : "Nada importado ainda";
  return (
    <p className="texto-2 pequeno" role="status">
      {d.situacao === "importando" ? "Importando do Replay GC..."
        : d.situacao === "falhou" ? `A importação falhou. ${quando}`
        : d.situacao === "nunca" ? `Sem importação nesta abertura. ${quando}`
        : quando}
    </p>
  );
}

function AvisosImportacao({ d }: { d: Importacao }) {
  const fora = pulados(d.tipos);
  return (
    <>
      {d.situacao === "falhou" && <Erro texto={`A importação do Replay GC falhou (${d.erro ?? "sem código"}).`} />}
      {fora.length > 0 && (
        <p className="semana-aviso" role="alert">Importação incompleta, itens pulados: {fora.join(" · ")}.</p>
      )}
      {d.avisos.map((a) => <p key={a} className="texto-3 pequeno">{textoAviso(a)}</p>)}
    </>
  );
}

type PropsDetalhe = {
  api: Api; paginas: ApiPaginas; id: string; doReplay?: PartidaReplay; importada?: PartidaLista; temDados: boolean;
  chaveImportada: string;
};

function DetalhePartida({ api, paginas, id, doReplay, importada, temDados, chaveImportada }: PropsDetalhe) {
  // cada clique numa aba é um `abrir` novo (o endereço vence): `vez` faz a chave nunca se repetir
  const [escolha, setEscolha] = useState<{ aba: Aba | "dados"; vez: number }>(() => ({
    aba: !doReplay ? "dados" : !doReplay.tem.replay && doReplay.tem.chat ? "chat" : "replay", vez: 0,
  }));
  const [revelada, setRevelada] = useState(false);
  const aba = doReplay ? escolha.aba : "dados";
  const abrir = (nova: Aba | "dados") => setEscolha((e) => ({ aba: nova, vez: e.vez + 1 }));
  const r = useDoReplay(() => paginas.abrir(id, aba as Aba), aba === "dados" ? null : `${id}|${aba}|${escolha.vez}`);
  const aberta = r.dados;                                          // na aba "dados" a chave é null: não há o que mostrar
  const info = aberta?.partida ?? doReplay;
  // com importação feita a aba existe mesmo fora da lista importada: é nela que se lê que a partida saiu (apagada/vencida)
  const comDados = !!importada || temDados;
  const cliente = useCliente();

  return (
    <article className="detalhe semana-detalhe" aria-label="Partida aberta">
      <div>
        <div className="detalhe-topo">
          <h2>Partida <span className="mono">{id}</span>{info && <Etiquetas conferir={info.conferir} />}</h2>
          {aberta && (
            <button className="botao" onClick={() => abrir(aba)}><RefreshCw size={14} aria-hidden="true" />Abrir de novo</button>
          )}
        </div>
        <p className="texto-3 pequeno">
          {info ? `${info.demo.data ? `Demo de ${info.demo.data} · ` : ""}${mapaImportado(info.mapa)}`
            : `${importada?.data || "sem data"} · ${mapaImportado(importada?.mapa ?? null)}`}
        </p>
      </div>
      {info?.demo.vencida && <p className="semana-aviso">Passou dos 7 dias: a GC pode já ter apagado a demo.</p>}
      {/* abrir a partida do Replay já lê o chat e gera o que faltar; pronto, a aba é lida de novo */}
      {cliente && doReplay && <Preparando cliente={cliente} partida={id} aoPronto={() => abrir(aba)} />}
      {doReplay && (
        <nav className="abas" aria-label="Abas da partida">
          {[...ABAS, ...(comDados ? [{ id: "dados", titulo: "Dados importados" } as const] : [])].map((a) => (
            <button key={a.id} className={a.id === aba ? "aba atual" : "aba"} aria-current={a.id === aba ? "true" : undefined}
                    onClick={() => { if (a.id !== aba) abrir(a.id); }}>{a.titulo}</button>
          ))}
        </nav>
      )}
      {aba === "dados" ? (comDados ? <DadosImportados key={chaveImportada} api={api} id={id} /> : <Lendo />)
        : r.carregando ? <Lendo />
        : !aberta ? (
          <>
            <Erro texto={r.erro ?? "Erro de leitura."} />
            <button className="botao" onClick={() => abrir(aba)}>Tentar de novo</button>
          </>
        ) : (
          <>
            {aberta.partida.veredito === null && (
              <p className="semana-aviso" role="alert">
                Não deu para ler o veredito{aberta.erro_vereditos ? ` (${aberta.erro_vereditos})` : ""}: não sei se esta partida já foi julgada.
              </p>
            )}
            <PaginaAntiga key={aberta.url} url={aberta.url} aba={aba} veredito={aberta.partida.veredito}
                          revelada={revelada} aoRevelar={() => setRevelada(true)} />
          </>
        )}
    </article>
  );
}

const TONS: Record<string, string> = { nada: "nada", cartao: "cartao", alerta: "alerta", forte: "forte", grave: "ban" };

type PropsPagina = { url: string; aba: string; veredito: Vereditos | null; revelada: boolean; aoRevelar: () => void };

/** A página antiga no iframe. Julgada (`desfocar`): desfocada e inerte como no Clássico, com o veredito por cima. */
function PaginaAntiga({ url, aba, veredito, revelada, aoRevelar }: PropsPagina) {
  const coberta = !!veredito?.desfocar && !revelada;
  return (
    <>
      {veredito && !coberta && veredito.vereditos.length > 0 && <Decisoes v={veredito} />}
      <div className="palco">
        <div className={coberta ? "palco-pagina julgada" : "palco-pagina"} {...(coberta ? { inert: "" } : {})}>
          <iframe src={url} title={`${ABAS.find((a) => a.id === aba)?.titulo} da partida`}
                  sandbox="allow-scripts allow-same-origin" allow="autoplay; clipboard-write" referrerPolicy="no-referrer" />
        </div>
        {coberta && veredito && (
          <div className="caixa-veredito" role="group" aria-label="Veredito salvo">
            <p><b>Partida já julgada</b></p>
            <Decisoes v={veredito} />
            <button className="botao primario" onClick={aoRevelar}>Assistir</button>
          </div>
        )}
      </div>
    </>
  );
}

function Decisoes({ v }: { v: Vereditos }) {
  return (
    <p>
      {v.vereditos.map((x, i) => <span key={i} className={`decisao ${TONS[x.tom] ?? ""}`}>{x.decisao}</span>)}
      {v.pendentes > 0 && <span className="texto-3 pequeno"> {v.pendentes} sem veredito</span>}
    </p>
  );
}

function DadosImportados({ api, id }: { api: Api; id: string }) {
  const r = useLeituraDaChave(() => api.partida(id), id);
  if (r.carregando) return <Lendo />;
  if (r.erro || !r.dados) return <Erro texto={r.erro ?? "Erro de leitura."} />;
  if (r.dados.fora) {
    return (
      <p className="aviso-fonte">
        Fora dos dados importados ({r.dados.fora === "apagada" ? "apagada no Replay" : "mais de 40 dias"}); veja o Histórico.
      </p>
    );
  }
  return (
    <>
      <Bloco titulo="Vereditos" total={r.dados.vereditos.length} vazio="Sem veredito.">
        {r.dados.vereditos.map((v) => <CartaoVeredito key={`${v.semana}|${v.jogador}`} v={v} />)}
      </Bloco>
      <Bloco titulo="Rascunhos" total={r.dados.rascunhos.length} vazio="Sem rascunho.">
        {r.dados.rascunhos.map((x) => <CartaoRascunho key={x.jogador} x={x} />)}
      </Bloco>
      <Bloco titulo="Quadro do time" total={r.dados.quadro.length} vazio="Ninguém no quadro.">
        <TabelaQuadro linhas={r.dados.quadro} />
      </Bloco>
    </>
  );
}

function Bloco({ titulo, total, vazio, children }: { titulo: string; total: number; vazio: string; children: React.ReactNode }) {
  return (
    <section className="semana-veredito" aria-label={titulo}>
      <h3 className="hist-titulo">{titulo}</h3>
      {total ? children : <p className="texto-3">{vazio}</p>}
    </section>
  );
}

function Prova({ texto }: { texto: string }) {
  // texto selecionável, nunca link: o endereço foi digitado e ninguém o conferiu
  return texto ? <p className="texto-cru semana-provas mono">{texto}</p> : null;
}

function CartaoVeredito({ v }: { v: Veredito }) {
  return (
    <div className="partida">
      <p><span className={`decisao ${tomDaDecisao(v.decisao)}`}>{v.decisao || "Sem decisão"}</span>
        {" "}ID GC <span className="mono">{v.jogador}</span>
        <span className="texto-3 pequeno"> · semana {v.semana}{v.quando ? ` · ${v.quando}` : ""}</span></p>
      {v.texto && <p className="texto-cru">{v.texto}</p>}
      <Prova texto={v.prova} />
    </div>
  );
}

function CartaoRascunho({ x }: { x: Rascunho }) {
  return (
    <div className="partida">
      <p>{x.nome && <><b>{x.nome}</b>{" "}</>}ID GC <span className="mono">{x.jogador}</span></p>
      {x.texto && <p className="texto-cru">{x.texto}</p>}
      <Prova texto={x.prova} />
    </div>
  );
}

function TabelaQuadro({ linhas }: { linhas: Quadro[] }) {
  return (
    <table className="tabela">
      <thead><tr><th>Quem</th><th>Fez</th><th>Semana</th><th>Quando</th><th className="num">Analisados</th><th>Decisões</th></tr></thead>
      <tbody>
        {linhas.map((q) => {
          const { analisados, decisoes } = lerQuadro(q);
          return (
            <tr key={`${q.pessoa}|${q.fonte}`}>
              <td>{q.pessoa}</td><td className="texto-2">{q.fonte}{q.estado ? ` · ${q.estado}` : ""}</td>
              <td>{q.semana}</td><td className="texto-2">{q.quando}</td>
              <td className="num">{analisados ?? "não li"}</td>
              <td className="texto-2">{decisoes ? contarDecisoes(decisoes) : "não li"}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
