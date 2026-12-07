import { ChevronRight, Star } from "lucide-react";
import { useEffect, useRef, useState, type DragEvent, type KeyboardEvent } from "react";
import { MUDOU, PADRAO, favoritosDe, gravar, gruposNaOrdem, ler, mover, type Preferencias } from "./menuPreferencias";
import { MENU, itemAtual, type ItemMenu } from "./secoes";

type Props = { secao: string; sub: string; aba?: string; aoIr: (secao: string, sub?: string, aba?: string) => void };
// o que se arrasta: um grupo (onde = "") ou um item dentro do grupo `onde`
type Peca = { onde: string; id: string };

export default function MenuLateral({ secao, sub, aba, aoIr }: Props) {
  const [prefs, setPrefs] = useState<Preferencias>(ler);
  const salvar = (p: Preferencias) => { setPrefs(p); gravar(p); };
  useEffect(() => {                                       // restaurado em Configurações
    const reler = () => setPrefs((atual) => { const novo = ler(); return JSON.stringify(novo) === JSON.stringify(atual) ? atual : novo; });
    window.addEventListener(MUDOU, reler);
    return () => window.removeEventListener(MUDOU, reler);
  }, []);
  const grupos = gruposNaOrdem(prefs);
  const favoritos = favoritosDe(prefs);
  const atual = itemAtual(secao, sub, aba);

  // o grupo que abre sozinho: o do item atual ou, sem item marcado, o da tela atual
  const dono = grupos.flatMap((g) => g.itens).find((m) => m.filhos
    && (atual ? m.filhos.includes(atual) : m.secao === secao && m.sub === sub))?.id ?? "";
  const [mexidos, setMexidos] = useState<Record<string, boolean>>({});
  useEffect(() => { setMexidos((m) => { const { [dono]: _, ...resto } = m; return resto; }); }, [dono, aba]);

  const trocar = (de: Peca, alvo: string) => {
    if (de.onde === "") return salvar({ ...prefs, grupos: mover(grupos.map((g) => g.id), de.id, alvo) });
    const ids = grupos.find((g) => g.id === de.onde)!.itens.map((m) => m.id);
    salvar({ ...prefs, itens: { ...prefs.itens, [de.onde]: mover(ids, de.id, alvo) } });
  };

  const arrastando = useRef<Peca | null>(null);
  const [origem, setOrigem] = useState("");                // "onde/id" do que está sendo arrastado
  const [queda, setQueda] = useState<{ chave: string; lado: "antes" | "depois" } | null>(null);
  const soltar = () => { arrastando.current = null; setOrigem(""); setQueda(null); };
  const idsDe = (onde: string) => (onde === "" ? grupos.map((g) => g.id) : grupos.find((g) => g.id === onde)!.itens.map((m) => m.id));
  const arraste = (onde: string, id: string, base = "") => ({
    draggable: true,
    className: [base, origem === `${onde}/${id}` ? "origem" : "", queda?.chave === `${onde}/${id}` ? `cai-${queda.lado}` : ""].join(" ").trim() || undefined,
    onDragStart: (e: DragEvent) => {
      e.stopPropagation(); arrastando.current = { onde, id }; e.dataTransfer?.setData("text/plain", id);
      const el = e.currentTarget as HTMLElement;
      el.classList.add("arrastado");                       // o navegador fotografa o item já com fundo e contorno
      setTimeout(() => { el.classList.remove("arrastado"); if (arrastando.current) setOrigem(`${onde}/${id}`); }, 0);
    },
    onDragOver: (e: DragEvent) => {
      const de = arrastando.current;
      if (de?.onde !== onde) return;
      e.preventDefault(); e.stopPropagation();
      const ids = idsDe(onde);                             // descendo, cai depois do alvo; subindo, antes
      const chave = `${onde}/${id}`, lado = ids.indexOf(de.id) < ids.indexOf(id) ? "depois" : "antes";
      if (de.id === id) setQueda(null); else if (queda?.chave !== chave) setQueda({ chave, lado });
    },
    onDrop: (e: DragEvent) => {
      const de = arrastando.current;
      if (!de || de.onde !== onde) return;
      e.preventDefault(); e.stopPropagation(); soltar();
      trocar(de, id);
    },
    onDragEnd: soltar,
    onKeyDown: (e: KeyboardEvent) => {                     // o mesmo pelo teclado: Alt + seta
      if (!e.altKey || (e.key !== "ArrowUp" && e.key !== "ArrowDown")) return;
      e.preventDefault(); e.stopPropagation();
      const ids = idsDe(onde);
      const alvo = ids[ids.indexOf(id) + (e.key === "ArrowUp" ? -1 : 1)];
      if (alvo) trocar({ onde, id }, alvo);
    },
  });

  const linkDe = (m: ItemMenu, marcar = true) => {
    const Icone = m.icone;
    const aqui = atual === m;
    return (
      <a href={`#/${[m.secao, m.sub, m.sub ? m.aba : undefined].filter(Boolean).join("/")}`} draggable={false}
         aria-current={aqui && marcar ? "page" : undefined} className={aqui ? "atual" : ""} title={m.titulo}
         onClick={(e) => { e.preventDefault(); aoIr(m.secao, m.sub, m.aba); }}>
        <Icone size={17} aria-hidden="true" /><span>{m.titulo}</span>
      </a>
    );
  };

  const comEstrela = (m: ItemMenu, marcar = true) => {
    const favorito = prefs.favoritos.includes(m.id);
    return (
      <div className="menu-linha">
        {linkDe(m, marcar)}
        <button type="button" className="menu-estrela" aria-pressed={favorito}
                aria-label={`${favorito ? "Tirar dos favoritos" : "Favoritar"}: ${m.titulo}`}
                onClick={() => salvar({ ...prefs, favoritos: favorito ? prefs.favoritos.filter((x) => x !== m.id) : [...prefs.favoritos, m.id] })}>
          <Star size={13} aria-hidden="true" />
        </button>
      </div>
    );
  };

  const entrada = (grupo: string, m: ItemMenu) => {
    if (!m.filhos) return <li key={m.id} {...arraste(grupo, m.id)}>{comEstrela(m)}</li>;
    const aberto = mexidos[m.id] ?? dono === m.id;
    const Icone = m.icone;
    return (
      <li key={m.id} {...arraste(grupo, m.id)}>
        <button type="button" className="menu-abre" aria-expanded={aberto} aria-controls={`menu-${m.id}`}
                onClick={() => setMexidos((x) => ({ ...x, [m.id]: !aberto }))}>
          <Icone size={17} aria-hidden="true" /><span>{m.titulo}</span>
          <ChevronRight size={15} className="menu-seta" aria-hidden="true" />
        </button>
        <div id={`menu-${m.id}`} className={aberto ? "menu-gaveta aberta" : "menu-gaveta"}>
          <ul>{m.filhos.map((f) => <li key={f.id} className="menu-filho">{comEstrela(f)}</li>)}</ul>
        </div>
      </li>
    );
  };

  return (
    <nav>
      <ul>
        <li>{linkDe(MENU.inicio)}</li>
        {favoritos.length > 0 && <li className="menu-grupo" role="presentation">Favoritos</li>}
        {favoritos.map((m) => <li key={`fav-${m.id}`}>{comEstrela(m, false)}</li>)}
        {grupos.map((g) => [
          <li key={g.id} tabIndex={0} title="Arraste (ou Alt + setas) para mudar de lugar" {...arraste("", g.id, "menu-grupo")}>{g.titulo}</li>,
          ...g.itens.map((m) => entrada(g.id, m)),
        ])}
        <li className="menu-espaco" role="presentation" />
        {prefs !== PADRAO && (
          <li><button type="button" className="menu-restaurar" onClick={() => salvar(PADRAO)}>Restaurar padrão</button></li>
        )}
        {MENU.rodape.map((m) => <li key={m.id}>{linkDe(m)}</li>)}
      </ul>
    </nav>
  );
}
