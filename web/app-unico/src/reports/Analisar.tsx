import { useEffect, useState } from "react";
import { LoaderCircle, X } from "lucide-react";
import type { ClienteApi } from "../api";
import Responder from "./Responder";
import { lerAoVivo, mensagemVivo, type Pagina, type Pendente } from "./reportVivo";

// "Analisar" UM report do dia (B4): a leitura ao vivo (só porque o staff clicou) e, com o report pendente, responder ali
// mesmo (Responder): punir ou marcar Inválido/Insuficiente, sempre em dois passos.
// Quem usa monta com key={caso}.

// uma leitura por vez: a rota abre o navegador, e fechar o painel não cancela o que já foi pedido (reabrir o mesmo
// report pega a mesma leitura; outro report espera)
const leituras = new WeakMap<ClienteApi, { caso: string; promessa: Promise<Pagina> }>();
const OUTRA = "Há outro report sendo lido no site. Espere terminar e analise de novo.";

function ler(cliente: ClienteApi, p: Pendente): Promise<Pagina> {
  const atual = leituras.get(cliente);
  if (atual) return atual.caso === p.caso ? atual.promessa : Promise.reject(OUTRA);
  const promessa = lerAoVivo(cliente, p).finally(() => leituras.delete(cliente));
  leituras.set(cliente, { caso: p.caso, promessa });
  return promessa;
}

export default function Analisar({ cliente, pendente, aoFechar }: { cliente: ClienteApi; pendente: Pendente; aoFechar: () => void }) {
  const [lido, setLido] = useState<{ pagina?: Pagina; erro?: string }>({});
  useEffect(() => {
    let vivo = true;
    ler(cliente, pendente).then((pagina) => { if (vivo) setLido({ pagina }); },
                                (e) => { if (vivo) setLido({ erro: e === OUTRA ? OUTRA : mensagemVivo(e) }); });
    return () => { vivo = false; };
  }, [cliente, pendente.caso]);   // eslint-disable-line react-hooks/exhaustive-deps
  const p = lido.pagina;
  return (
    <article className="detalhe resolver" aria-label="Análise do report">
      <div className="detalhe-topo">
        <h3>Report {pendente.numero}</h3>
        <button type="button" className="botao" onClick={aoFechar}><X size={14} aria-hidden="true" />Fechar</button>
      </div>
      {lido.erro ? <p className="faixa-erro" role="alert">{lido.erro}</p>
        : !p ? <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo o site...</p>
        : (
          <>
            <Leitura p={p} />
            {p.situacao === "resolvido" ? <p className="faixa-erro" role="alert">Já resolvido no site: nada a fazer.</p>
              : p.situacao === "duvida" ? <p className="faixa-erro" role="alert">Não deu para ter certeza de que segue pendente. Confira no site.</p>
              : <Responder cliente={cliente} pagina={p} />}
          </>
        )}
    </article>
  );
}

function Leitura({ p }: { p: Pagina }) {
  const partes = [p.tipo, p.modo_jogo, p.partida && `partida ${p.partida}`].filter(Boolean).join(" · ");
  return (
    <>
      <p className="texto-3 pequeno">Lido no site às {p.lido_em}{partes ? ` · ${partes}` : ""}</p>
      <p><span className="texto-3 pequeno">Reportante</span> <b>{p.reportante.nick || "nick não lido"}</b> <span className="mono">{p.reportante.id}</span></p>
      <table className="tabela" aria-label="Reportados">
        <thead><tr><th>Letra</th><th>Nick</th><th>ID GC</th></tr></thead>
        <tbody>
          {p.jogadores.map((j) => <tr key={j.letra}><td>{j.letra}</td><td>{j.nick || "Nick não lido"}</td><td className="mono">{j.id}</td></tr>)}
        </tbody>
      </table>
      {p.descricao && <p className="texto-cru">{p.descricao}</p>}
      {/* texto, nunca link: o endereço vem do report e ninguém o conferiu */}
      {p.links.length > 0 ? <ul className="semana-provas mono">{p.links.map((u, i) => <li key={`${i}-${u}`}>{u}</li>)}</ul>
        : <p className="texto-2 pequeno texto-cru">Provas: {p.provas || "nenhuma"}</p>}
    </>
  );
}
