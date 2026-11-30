import { Fragment, useMemo, useState } from "react";
import type { ClienteApi } from "../api";
import { useCliente } from "../contexto";
import { useLeituraDaChave } from "../reports/dados";
import Resolver from "../reports/Resolver";
import { Atualizar, BotoesLimpeza, Dias, Erro, Lendo } from "./comum";
import { CATEGORIAS, mensagemToxi, toxicidade, type Categoria, type DoDia, type Report } from "./dados";

// ToxiCleaner > Limpar Toxi, SÓ LEITURA: o que o robô já salvou, dia a dia, como a lista "Reports da sessão" antiga.
// Nada aqui limpa, analisa ou abre navegador. O report em revisão se resolve aqui mesmo, um de cada vez (Resolver).

type Api = ReturnType<typeof toxicidade>;

export default function TelaLimparToxi() {
  const cliente = useCliente();
  const api = useMemo(() => (cliente ? toxicidade(cliente) : null), [cliente]);
  return (
    <div className="tela-hist">
      <BotoesLimpeza />
      {api && cliente ? <Conteudo api={api} cliente={cliente} />
        : <p className="aviso-fonte" role="status">Abra pelo app para ver os reports.</p>}
    </div>
  );
}

function Conteudo({ api, cliente }: { api: Api; cliente: ClienteApi }) {
  const [vez, setVez] = useState(0);
  const [escolhido, setEscolhido] = useState("");
  const lidos = useLeituraDaChave(() => api.dias(), `dias|${vez}`, mensagemToxi);
  const atualizar = <Atualizar aoClicar={() => setVez((v) => v + 1)} />;

  if (lidos.carregando) return <Lendo />;
  if (lidos.erro || !lidos.dados) return <><Erro texto={lidos.erro ?? "Não consegui ler."} /><div>{atualizar}</div></>;
  if (!lidos.dados.length) return <><p className="aviso-fonte" role="status">Nenhuma limpeza salva ainda.</p><div>{atualizar}</div></>;
  // sem escolha (ou o dia escolhido saiu da lista): o mais recente
  const dia = lidos.dados.some((d) => d.data === escolhido) ? escolhido : lidos.dados[0].data;
  return (
    <>
      <div className="linha-dias"><Dias dias={lidos.dados} escolhido={dia} aoEscolher={setEscolhido} />{atualizar}</div>
      <DoDiaEscolhido key={`${dia}|${vez}`} api={api} cliente={cliente} data={dia} />
    </>
  );
}

function DoDiaEscolhido({ api, cliente, data }: { api: Api; cliente: ClienteApi; data: string }) {
  const lido = useLeituraDaChave(() => api.dia(data), data, mensagemToxi);
  if (lido.carregando) return <Lendo />;
  if (lido.erro || !lido.dados) return <Erro texto={lido.erro ?? "Não consegui ler."} />;
  return <Reports d={lido.dados} cliente={cliente} />;
}

function Reports({ d, cliente }: { d: DoDia; cliente: ClienteApi }) {
  const [filtro, setFiltro] = useState<Categoria | "todos">("todos");
  const [aberto, setAberto] = useState("");                // id do caso que está sendo resolvido
  const n = (c: Categoria) => d.porCategoria[c] ?? 0;
  // placar do antigo: "passou" = válidos + revisão manual (o robô não invalidou)
  const passou = n("valido") + n("revisao");
  const invalidos = n("hack") + n("smurf") + n("hacksmurf") + n("invalido");
  const filtros: [Categoria | "todos", string, number][] = [["todos", "Todos", d.total],
    ...CATEGORIAS.filter(([c]) => c !== "erro" || n(c)).map(([c, t]): [Categoria, string, number] => [c, t, n(c)])];
  const mostrar = filtro === "todos" ? d.reports : d.reports.filter((r) => r.categoria === filtro);
  return (
    <section className="toxi-dia" aria-label={`Reports de ${d.data}`}>
      <div className="placar">
        <div title="Reports que passaram: válidos e revisão manual"><span className="texto-2">Válidos</span><b className="cat-valido">{passou}</b></div>
        <div title="Todos os reports invalidados pelo robô"><span className="texto-2">Inválidos</span><b className="cat-hack">{invalidos}</b></div>
      </div>
      <div className="abas filtros" role="tablist" aria-label="Categoria">
        {filtros.map(([c, t, q]) => (
          <button key={c} type="button" role="tab" aria-selected={c === filtro} className={c === filtro ? "aba atual" : "aba"}
                  onClick={() => { setAberto(""); setFiltro(c); }}>{t} {q}</button>
        ))}
      </div>
      {d.semNumero > 0 && <Erro texto={`${d.semNumero === 1 ? "1 report ficou" : `${d.semNumero} reports ficaram`} fora da lista (as contagens incluem): não li o número. Confira no Clássico.`} />}
      {mostrar.length === 0 ? (filtro === "todos" ? d.total : n(filtro)) === 0 && <p className="texto-3">Nenhum report nesta categoria.</p> : (
        <ul className="cards-report">
          {mostrar.map((r) => (
            <Fragment key={r.numero}>
              <Cartao r={r} aberto={!!r.caso && r.caso === aberto} aoResolver={() => setAberto((a) => (a === r.caso ? "" : r.caso!))} />
              {r.caso && r.caso === aberto && (
                <li className="card-resolver">
                  <Resolver key={r.caso} cliente={cliente} pedido={{ caso: r.caso, numero: r.numero }} aoFechar={() => setAberto("")} />
                </li>
              )}
            </Fragment>
          ))}
        </ul>
      )}
    </section>
  );
}

function Cartao({ r, aberto, aoResolver }: { r: Report; aberto: boolean; aoResolver: () => void }) {
  return (
    <li className={`card-report cat-${r.categoria}`}>
      <span className="ponto" aria-hidden="true" />
      <div className="card-corpo">
        <div><b>#{r.numero}</b> <span className="card-situacao">{r.situacao}</span></div>
        {r.motivo && <p className="texto-2 pequeno texto-cru">{r.motivo}</p>}
      </div>
      {r.hora && <span className="texto-3 pequeno mono">{r.hora}</span>}
      {r.em_revisao && (
        <button type="button" className="botao" aria-label={`Resolver o report ${r.numero}`} aria-expanded={aberto} onClick={aoResolver}>
          Resolver
        </button>
      )}
    </li>
  );
}
