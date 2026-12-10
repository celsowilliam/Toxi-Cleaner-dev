import { useEffect, useState } from "react";
import { ArrowLeft, Check, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import type { ClienteApi } from "../api";
import Analisar from "./Analisar";
import { feito, resumoDe, useConclusoes } from "./feitos";
import { CartaoFinal, cartoes } from "./cartaoFinal";
import type { Pendente } from "./reportVivo";
import "./responder.css";

// O report em tela inteira, com a lista estreita dos outros: check verde no concluído, vai ao próximo pendente ao concluir,
// setas do teclado trocam. O rascunho de cada um fica guardado enquanto o app está aberto (Responder).

const FILTROS = ["Pendentes", "Todos", "Concluídos"] as const;
const DIGITANDO = "input, textarea, select, [role=combobox], [contenteditable=true], .motivo-menu";

export default function TelaCheia({ cliente, itens, atual, aoTrocar, aoVoltar }: {
  cliente: ClienteApi; itens: Pendente[]; atual: Pendente; aoTrocar: (p: Pendente) => void; aoVoltar: () => void;
}) {
  const [filtro, setFiltro] = useState<(typeof FILTROS)[number]>("Todos");
  const [recolhida, setRecolhida] = useState(false);
  const [vez, setVez] = useState(0);
  const conclusoes = useConclusoes(cliente, itens.map((p) => p.numero), vez);
  const pronto = (p: Pendente) => !!conclusoes[p.numero] || feito(cliente, p.caso);
  const mostrar = itens.filter((p) => filtro === "Todos" || pronto(p) === (filtro === "Concluídos"));
  const dado = conclusoes[atual.numero];
  const posicao = itens.findIndex((p) => p.caso === atual.caso);
  const concluidos = itens.filter(pronto).length;

  useEffect(() => {
    const tecla = (e: KeyboardEvent) => {
      const passo = e.key === "ArrowDown" || e.key === "ArrowRight" ? 1 : e.key === "ArrowUp" || e.key === "ArrowLeft" ? -1 : 0;
      if (!passo || e.ctrlKey || e.altKey || e.metaKey || (e.target as Element).closest?.(DIGITANDO) || document.querySelector("[role=dialog]")) return;
      const i = mostrar.findIndex((p) => p.caso === atual.caso);
      const outro = mostrar[i < 0 ? 0 : i + passo];
      if (outro) { e.preventDefault(); aoTrocar(outro); }
    };
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  });

  // concluir não arrasta mais para o próximo: o card final (o que foi feito) fica na tela até o staff pedir o próximo report
  const concluiu = (_caso: string) => { setVez((n) => n + 1); };
  const irParaProximo = () => {
    const proximo = [...itens.slice(posicao + 1), ...itens.slice(0, posicao)].find((p) => !pronto(p));
    if (proximo) aoTrocar(proximo);
  };

  return (
    <div className={recolhida ? "cheia recolhida" : "cheia"} role="region" aria-label="Report em tela inteira">
      <nav className="cheia-lista" aria-label="Outros reports">
        <div className="cheia-topo">
          <button type="button" className="botao" onClick={aoVoltar}><ArrowLeft size={14} aria-hidden="true" />Voltar</button>
          <button type="button" className="botao-icone" aria-label={recolhida ? "Mostrar a lista de reports" : "Recolher a lista de reports"}
                  aria-expanded={!recolhida} onClick={() => setRecolhida((x) => !x)}>
            {recolhida ? <PanelLeftOpen size={16} aria-hidden="true" /> : <PanelLeftClose size={16} aria-hidden="true" />}
          </button>
        </div>
        {!recolhida && <>
          <p className="texto-3 pequeno">{posicao + 1} de {itens.length} · {concluidos} {concluidos === 1 ? "concluído" : "concluídos"}</p>
          <div className="cheia-filtros" role="tablist" aria-label="Filtrar a lista">
            {FILTROS.map((f) => <button key={f} type="button" role="tab" aria-selected={f === filtro} onClick={() => setFiltro(f)}>{f}</button>)}
          </div>
          <ul>
            {mostrar.map((p) => (
              <li key={p.caso}>
                <button type="button" aria-current={p.caso === atual.caso || undefined} onClick={() => aoTrocar(p)}>
                  <span className="mono">#{p.numero}</span>
                  {pronto(p) && <Check size={14} className="cheia-ok" role="img" aria-label="Concluído" />}
                </button>
              </li>
            ))}
          </ul>
        </>}
      </nav>
      <div className="cheia-corpo">
        {/* já respondido: mostra o que foi dado, sem abrir o site */}
        {dado ? (
          <article className="detalhe resolver" aria-label="Report concluído">
            <h3>Report {atual.numero}</h3>
            <p><Check size={16} className="cheia-ok" aria-hidden="true" /> {resumoDe(dado)}</p>
            {cartoes.get(atual.caso) && <CartaoFinal c={cartoes.get(atual.caso)!} />}
            <button type="button" className="botao primario" onClick={irParaProximo}>Próximo report</button>
          </article>
        ) : <Analisar key={atual.caso} cliente={cliente} pendente={atual} aoFechar={aoVoltar} aoConcluir={() => concluiu(atual.caso)} aoProximo={irParaProximo} />}
      </div>
    </div>
  );
}
