import { useMemo, useState } from "react";
import type { ClienteApi } from "../api";
import { useCliente } from "../contexto";
import { useLeituraDaChave } from "../reports/dados";
import { diasPedidos } from "../reports/pedidos";
import { Atualizar, BotoesLimpeza, Dias, Erro, Lendo } from "./comum";
import { CATEGORIAS, mensagemToxi, toxicidade } from "./dados";

// ToxiCleaner > Limpeza, SÓ LEITURA: as ações desligadas e as limpezas salvas por dia (contagens). A lista de reports
// de um dia fica no Limpar Toxi.

type Api = ReturnType<typeof toxicidade>;

export default function TelaLimpeza() {
  const cliente = useCliente();
  const api = useMemo(() => (cliente ? toxicidade(cliente) : null), [cliente]);
  return (
    <div className="tela-hist">
      <BotoesLimpeza />
      <h3 className="hist-titulo">Limpezas por dia</h3>
      {api && cliente ? <Salvas api={api} cliente={cliente} />
        : <p className="aviso-fonte" role="status">Abra pelo app para ver as limpezas.</p>}
    </div>
  );
}

function Salvas({ api, cliente }: { api: Api; cliente: ClienteApi }) {
  const [vez, setVez] = useState(0);
  const [data, setData] = useState("");
  const lidos = useLeituraDaChave(() => api.dias(), `dias|${vez}`, mensagemToxi);
  const atualizar = <Atualizar aoClicar={() => { setData(""); setVez((v) => v + 1); }} />;

  if (lidos.carregando) return <Lendo />;
  if (lidos.erro || !lidos.dados) return <><Erro texto={lidos.erro ?? "Não consegui ler."} /><div>{atualizar}</div></>;
  if (!lidos.dados.length) return <><p className="aviso-fonte" role="status">Nenhuma limpeza salva ainda.</p><div>{atualizar}</div></>;
  return (
    <>
      <div className="linha-dias"><Dias dias={lidos.dados} escolhido={data} aoEscolher={setData} />{atualizar}</div>
      {data ? <Resumo key={data} api={api} cliente={cliente} data={data} />
        : <p className="texto-3">Escolha um dia para ver as contagens.</p>}
    </>
  );
}

function Resumo({ api, cliente, data }: { api: Api; cliente: ClienteApi; data: string }) {
  const lido = useLeituraDaChave(() => api.dia(data), data, mensagemToxi);
  if (lido.carregando) return <Lendo />;
  if (lido.erro || !lido.dados) return <Erro texto={lido.erro ?? "Não consegui ler."} />;
  const d = lido.dados;
  const ver = () => { diasPedidos.set(cliente, data); window.location.hash = "#/toxi/toxicidade"; };
  return (
    <article className="detalhe" aria-label={`Limpeza de ${data}`}>
      <table className="tabela">
        <thead><tr><th>Categoria</th><th>Reports</th></tr></thead>
        <tbody>
          {CATEGORIAS.filter(([c]) => d.porCategoria[c]).map(([c, t]) => <tr key={c}><td>{t}</td><td>{d.porCategoria[c]}</td></tr>)}
          <tr><td><b>Total</b></td><td><b>{d.total}</b></td></tr>
        </tbody>
      </table>
      <div><button type="button" className="botao" onClick={ver}>Ver os reports deste dia</button></div>
    </article>
  );
}
