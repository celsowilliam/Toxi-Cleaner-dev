import { useMemo, useState } from "react";
import { LoaderCircle, RefreshCw } from "lucide-react";
import { useCliente } from "../contexto";
import { contarDecisoes } from "../historico/Telas";
import { tomDaDecisao, useLeituraDaChave } from "../reports/dados";
import {
  lerQuadro, mapaImportado, partidaDados, pulados, textoAviso, useImportacao,
  type Api, type Importacao, type PartidaLista, type Quadro, type Rascunho, type Veredito,
} from "./dados";

// Partida (passo 5): partidas importadas do Replay GC, SÓ LEITURA. Nick e ID de jogador só no detalhe da partida
// aberta. Tudo o que vem do banco é texto: sem HTML e sem link. No passo 7 o replay e as abas entram no detalhe.

export default function TelaPartidas() {
  const cliente = useCliente();
  const api = useMemo(() => (cliente ? partidaDados(cliente) : null), [cliente]);
  return (
    <div className="tela-hist tela-semana">
      {api ? <Partidas api={api} /> : <p className="aviso-fonte" role="status">Abra pelo app para ver as partidas.</p>}
    </div>
  );
}

function Lendo() {
  return <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo...</p>;
}

function Erro({ texto }: { texto: string }) {
  return <p className="faixa-erro" role="alert">{texto}</p>;
}

function Partidas({ api }: { api: Api }) {
  const [vez, setVez] = useState(0);
  const [aberta, setAberta] = useState<string | null>(null);
  const importacao = useImportacao(api, vez);
  const estado = importacao?.dados;
  // a lista só é pedida depois de saber o estado, e de novo quando ele muda: assim o fim da importação não passa batido
  const chave = importacao ? `${vez}|${estado?.situacao}|${estado?.ultima_importacao}` : null;
  const leitura = useLeituraDaChave(() => api.lista(), chave);
  const partidas = leitura.dados?.partidas ?? [];
  const partida = partidas.find((p) => p.id === aberta);

  return (
    <>
      <div className="barra-busca">
        {importacao ? estado && <EstadoImportacao d={estado} /> : <Lendo />}
        <button className="botao" onClick={() => setVez((v) => v + 1)}><RefreshCw size={14} aria-hidden="true" />Atualizar</button>
      </div>
      {importacao?.erro && <Erro texto={`Estado da importação: ${importacao.erro}`} />}
      {estado && <AvisosImportacao d={estado} />}
      {!importacao ? null : leitura.carregando ? <Lendo /> : leitura.erro ? <Erro texto={leitura.erro} /> : (
        <div className="lista-detalhe largo">
          <div className="lista pares" role="listbox" aria-label="Partidas">
            {partidas.length === 0 ? (
              <p className="lista-vazia texto-3">
                {estado?.situacao === "importando" ? "Ainda sem partidas: a importação está em andamento." : "Nenhuma partida importada."}
              </p>
            ) : partidas.map((p) => (
              <button key={p.id} role="option" aria-selected={p.id === aberta} className={p.id === aberta ? "item atual" : "item"}
                      onClick={() => setAberta(p.id)}>
                <span className="item-titulo">Partida {p.id}</span>
                <span className="item-passo">{resumoDaLinha(p)}</span>
              </button>
            ))}
          </div>
          {partida ? <DetalhePartida key={`${chave}|${partida.id}`} api={api} partida={partida} />
            : <article className="detalhe" aria-label="Partida aberta"><p className="texto-3">Escolha uma partida.</p></article>}
        </div>
      )}
    </>
  );
}

function resumoDaLinha(p: PartidaLista): string {
  return [p.data || "sem data", mapaImportado(p.mapa), `${p.vereditos} ${p.vereditos === 1 ? "veredito" : "vereditos"}`,
    p.tem_resumo ? "com resumo" : ""].filter(Boolean).join(" · ");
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

function DetalhePartida({ api, partida: p }: { api: Api; partida: PartidaLista }) {
  const r = useLeituraDaChave(() => api.partida(p.id), p.id);
  return (
    <article className="detalhe semana-detalhe" aria-label="Partida aberta">
      <div>
        <div className="detalhe-topo"><h2>Partida <span className="mono">{p.id}</span></h2></div>
        <p className="texto-3 pequeno">{p.data || "sem data"} · {mapaImportado(p.mapa)}</p>
      </div>
      {r.carregando ? <Lendo /> : r.erro || !r.dados ? <Erro texto={r.erro ?? "Erro de leitura."} /> : (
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
      )}
    </article>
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
