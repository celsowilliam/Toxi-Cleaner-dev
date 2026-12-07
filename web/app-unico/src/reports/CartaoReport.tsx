import { useState, type ReactNode } from "react";
import { ExternalLink } from "lucide-react";
import type { ClienteApi } from "../api";
import { abrirReport } from "../toxi/limpeza";

// O card de um report (Limpar, Analisar e Histórico): a frase de por que foi negado, o card inteiro abre os detalhes e o
// ícone abre o report no site, no navegador deste PC. As frases seguem as regras do robô (evidence, duplicados, scraper).

export function porQue(categoria: string, motivo: string): string {
  const primeiro = motivo.split(" · ")[0].trim();
  const duplicado = /^Duplicado(?: do #(\d+))?/.exec(primeiro);
  if (duplicado) return `Duplicado ${duplicado[1] ? `do report #${duplicado[1]}` : "de outro report"}: mesmo reportado, partida e prova.`;
  if (primeiro === "Sem provas") return "Nenhum link foi enviado no campo Provas.";
  if (primeiro === "Link sem acesso") return "O link do Drive está sem permissão de acesso.";
  if (primeiro === "Link inválido") return "A prova não vale: não é um link aceito (partida, perfil ou busca não contam) ou o Drive só tem a demo.";
  if (["hack", "smurf", "hacksmurf"].includes(categoria) || /^(Hack|Smurf|Hack\/Smurf)$/.test(primeiro))
    return "Fala só de hack ou smurf, sem toxicidade: não é caso deste canal, tem canal próprio.";
  return "";
}

type Detalhe = { provas: string; porque: string } | "erro" | null;

export default function CartaoReport({ cliente, numero, categoria, situacao, motivo, hora, aviso, acoes, responder, aoClicar, feito }: {
  cliente: ClienteApi; numero: string; categoria: string; situacao: string; motivo: string; hora?: string;
  aviso?: ReactNode; acoes?: ReactNode; responder?: ReactNode; aoClicar?: () => void; feito?: boolean | string;
}) {
  const [aberto, setAberto] = useState(false);
  const [detalhe, setDetalhe] = useState<Detalhe>(null);
  const [erro, setErro] = useState("");
  const frase = porQue(categoria, motivo);
  const abrir = () => {
    setAberto((a) => !a);
    if (aberto || (detalhe && detalhe !== "erro")) return;
    cliente.ler<unknown>("/api/toxicidade_dia/detalhe", { numero }).then((r) => {
      const d = r as { numero?: unknown; provas?: unknown; porque?: unknown };
      setDetalhe(d?.numero === numero && typeof d.provas === "string" && typeof d.porque === "string" ? { provas: d.provas, porque: d.porque } : "erro");
    }, () => setDetalhe("erro"));
  };
  return (
    <li className={`card-report cat-${categoria}${aberto ? " aberto" : ""}`}>
      <div className="card-linha">
        <span className="ponto" aria-hidden="true" />
        <button type="button" className="card-corpo card-abre" aria-expanded={aoClicar ? undefined : aberto}
                aria-label={aoClicar ? `Abrir o report ${numero} no app` : `Detalhes do report ${numero}`} onClick={aoClicar ?? abrir}>
          <span><b>#{numero}</b> <span className="card-situacao">{situacao}</span>{feito && <span className="card-feito"> ✓ {typeof feito === "string" ? feito : "Concluído"}</span>}</span>
          {motivo && <span className="texto-2 pequeno texto-cru">{motivo}</span>}
          {frase && <span className="pequeno">{frase}</span>}
          {aviso}
        </button>
        {hora && <span className="texto-3 pequeno mono">{hora}</span>}
        <button type="button" className="botao-icone" aria-label={`Abrir o report ${numero} no site`} title="Abrir no navegador"
                onClick={() => { setErro(""); abrirReport(cliente, numero).catch(() => setErro("Não consegui abrir o report.")); }}>
          <ExternalLink size={15} aria-hidden="true" />
        </button>
        {acoes}
      </div>
      {erro && <p className="faixa-erro" role="alert">{erro}</p>}
      {aberto && (
        <div className="card-detalhe" role="region" aria-label={`Detalhe do report ${numero}`}>
          <dl className="punir-textos">
            <div><dt className="texto-3 pequeno">Resultado</dt><dd>{situacao}</dd></div>
            {motivo && <div><dt className="texto-3 pequeno">Motivo e categoria</dt><dd className="texto-cru">{motivo}</dd></div>}
            {detalhe && detalhe !== "erro" && detalhe.porque && <div><dt className="texto-3 pequeno">Por que o robô não decidiu</dt><dd className="texto-cru">{detalhe.porque}</dd></div>}
            {detalhe && detalhe !== "erro" && detalhe.provas && <div><dt className="texto-3 pequeno">Enviado como prova</dt><dd className="texto-cru mono">{detalhe.provas}</dd></div>}
          </dl>
          {detalhe === "erro" && <p className="texto-3 pequeno">Sem mais detalhes salvos deste report.</p>}
          {responder}
        </div>
      )}
    </li>
  );
}
