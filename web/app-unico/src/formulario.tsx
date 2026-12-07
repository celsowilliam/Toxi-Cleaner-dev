import type { ReactNode } from "react";
import type { LucideIcon } from "lucide-react";

// As peças do desenho de formulário aprovado (07/12): cabeçalho com ícone, blocos numerados (o número é do CSS) e a
// lista do que já foi preenchido no resumo. Só visual: a lógica fica em cada tela.

export function Cabecalho({ icone: Icone, titulo, sub, children }: { icone: LucideIcon; titulo: string; sub: string; children?: ReactNode }) {
  return (
    <div className="form-cabecalho">
      <span className="form-icone"><Icone size={20} aria-hidden="true" /></span>
      <div><h3>{titulo}</h3><p>{sub}</p></div>
      {children}
    </div>
  );
}

export function Bloco({ titulo, children }: { titulo: string; children: ReactNode }) {
  return <section className="bloco"><h4 className="punir-passo">{titulo}</h4>{children}</section>;
}

export function Itens({ itens }: { itens: [string, boolean][] }) {
  return (
    <ul className="form-itens" aria-label="O que já foi preenchido">
      {itens.map(([nome, ok]) => (
        <li key={nome} className={ok ? "ok" : ""}><i aria-hidden="true">{ok ? "✓" : "○"}</i>{nome}<span className="so-leitor">{ok ? ": preenchido" : ": falta"}</span></li>
      ))}
    </ul>
  );
}
