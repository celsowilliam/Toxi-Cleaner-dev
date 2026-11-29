import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { CornerDownLeft, Search } from "lucide-react";
import { SECOES, type Secao, type Subsecao } from "./secoes";

// Ctrl+K: SÓ abre telas (REGRAS A6 e E). Busca nos nomes das telas e nos nomes antigos; não chama a API, não grava
// histórico (nem localStorage, nem memória entre aberturas) e não mostra dado de jogador. Número de caso, Steam ou
// ID digitado não vira busca: a tela certa é que lê, com a conferência de alvo.

export type Aba = NonNullable<Subsecao["abas"]>[number];
export type Resultado = { secao: Secao; sub: Subsecao; aba?: Aba; destaque: string };

export function normalizar(t: string): string {
  return t.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();
}

export function pareceDadoDeJogador(texto: string): boolean {
  return /\d{5,}/.test(texto) || /@/.test(texto) || /steam_\d/i.test(texto);
}

export function buscarTelas(texto: string): Resultado[] {
  const q = normalizar(texto);
  if (pareceDadoDeJogador(texto)) return [];
  const todos: Resultado[] = [];
  for (const secao of SECOES) {
    for (const sub of secao.subs) {
      const nomes = [sub.titulo, `${secao.titulo} ${sub.titulo}`, secao.titulo, ...(sub.apelidos ?? [])];
      const achado = q === "" ? sub.titulo : nomes.find((n) => normalizar(n).includes(q));
      if (achado) todos.push({ secao, sub, destaque: achado === sub.titulo || achado.startsWith(secao.titulo) ? "" : achado });
      for (const aba of q === "" ? [] : sub.abas ?? []) {
        const dela = [aba.titulo, ...(aba.apelidos ?? [])].find((n) => normalizar(n).includes(q));
        if (dela) todos.push({ secao, sub, aba, destaque: dela === aba.titulo ? "" : dela });
      }
    }
  }
  // nome exato (título ou nome antigo) primeiro, depois título que começa com o texto; o Clássico vai por último
  const nota = (r: Resultado) => {
    const tela = r.aba ?? r.sub;
    const nomes = [tela.titulo, ...(tela.apelidos ?? [])].map(normalizar);
    const base = nomes.includes(q) ? 0 : normalizar(tela.titulo).startsWith(q) ? 1 : 2;
    return base + (r.secao.id === "classico" ? 3 : 0);
  };
  return todos.map((r, i) => ({ r, i, n: nota(r) })).sort((a, b) => a.n - b.n || a.i - b.i).map((x) => x.r);
}

type Props = { aberta: boolean; aoFechar: () => void; aoIr: (secao: string, sub: string, aba?: string) => void };

export default function Busca({ aberta, aoFechar, aoIr }: Props) {
  const [texto, setTexto] = useState("");
  const [ativo, setAtivo] = useState(0);
  const campo = useRef<HTMLInputElement>(null);
  const resultados = useMemo(() => buscarTelas(texto), [texto]);

  useEffect(() => {
    if (!aberta) return;
    setTexto(""); setAtivo(0);                    // sem histórico: toda abertura começa vazia
  }, [aberta]);

  useEffect(() => { setAtivo(0); }, [texto]);

  if (!aberta) return null;

  const ir = (r?: Resultado) => {
    if (!r) return;
    aoIr(r.secao.id, r.sub.id, r.aba?.id);
    aoFechar();
  };

  const tecla = (e: KeyboardEvent) => {
    if (e.key === "Escape") { e.preventDefault(); aoFechar(); }
    else if (e.key === "ArrowDown") { e.preventDefault(); setAtivo((a) => Math.min(a + 1, resultados.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setAtivo((a) => Math.max(a - 1, 0)); }
    else if (e.key === "Enter") { e.preventDefault(); ir(resultados[ativo]); }
  };

  const dado = pareceDadoDeJogador(texto);
  return (
    <div className="busca-fundo" onMouseDown={(e) => { if (e.target === e.currentTarget) aoFechar(); }}>
      <div className="busca" role="dialog" aria-modal="true" aria-label="Ir para uma tela" onKeyDown={tecla}>
        <div className="busca-campo">
          <Search size={18} aria-hidden="true" />
          <input ref={campo} autoFocus value={texto} onChange={(e) => setTexto(e.target.value)} placeholder="Ir para uma tela..."
                 aria-label="Ir para uma tela" aria-controls="busca-lista" autoComplete="off" spellCheck={false} />
          <kbd>Esc</kbd>
        </div>
        {dado ? (
          <p className="busca-aviso">A busca só abre telas. Para um jogador ou caso, abra a tela certa e use o campo dela.</p>
        ) : resultados.length === 0 ? (
          <p className="busca-aviso">Nenhuma tela com esse nome.</p>
        ) : (
          <ul id="busca-lista" role="listbox" aria-label="Telas">
            {resultados.map((r, i) => {
              const Icone = r.secao.icone;
              return (
                <li key={`${r.secao.id}/${r.sub.id}/${r.aba?.id ?? ""}`} role="option" aria-selected={i === ativo}
                    className={i === ativo ? "ativo" : ""} onMouseEnter={() => setAtivo(i)} onMouseDown={(e) => { e.preventDefault(); ir(r); }}>
                  <Icone size={16} aria-hidden="true" />
                  <span className="busca-titulo">{(r.aba ?? r.sub).titulo}</span>
                  <span className="busca-onde">{r.secao.titulo}{r.aba ? ` · ${r.sub.titulo}` : ""}{r.destaque ? ` · antes "${r.destaque}"` : ""}</span>
                  {i === ativo && <CornerDownLeft size={14} aria-hidden="true" className="busca-enter" />}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}
