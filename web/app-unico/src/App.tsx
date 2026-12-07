import { FalhaCentral } from "./FalhaCentral";
import { useCallback, useEffect, useState } from "react";
import Busca from "./Busca";
import Pagina from "./Pagina";
import { ChevronRight } from "lucide-react";
import { MENU, ROTAS_ANTIGAS, SECAO_INICIAL, SECOES, acharSecao, acharSub, itemAtual, type ItemMenu } from "./secoes";
import type { ClienteApi } from "./api";
import { ClienteContexto } from "./contexto";

// Casca do app único: menu fixo (abre na primeira seção), página de cada uma (lista + detalhe) e Ctrl+K.
// Navegação pelo fragmento "#/secao/sub" (F5 volta na mesma tela; nada de dado de jogador na URL).

export type Rota = { secao: string; sub?: string; aba?: string };

const FORMA = /^#\/([a-z]+)(?:\/([a-z]+))?(?:\/([a-z]+))?$/;

export function enderecoDe({ secao, sub, aba }: Rota): string {
  return "#/" + [secao, sub, sub ? aba : undefined].filter(Boolean).join("/");
}

/** Endereço de um menu anterior -> o de hoje; null se não é antigo (o "#k=" da abertura nunca é). */
export function redirecionar(hash: string): string | null {
  const m = FORMA.exec(hash || "");
  if (!m || m[3]) return null;
  const chave = m[2] ? `${m[1]}/${m[2]}` : m[1];
  return Object.prototype.hasOwnProperty.call(ROTAS_ANTIGAS, chave) ? `#/${ROTAS_ANTIGAS[chave]}` : null;
}

export function lerRota(hash: string): Rota {
  const m = FORMA.exec(redirecionar(hash) ?? (hash || ""));
  if (!m || !SECOES.some((s) => s.id === m[1])) return { secao: SECAO_INICIAL };
  return { secao: m[1], sub: m[2], ...(m[3] ? { aba: m[3] } : {}) };
}

// lê a rota atual e, se o endereço é antigo, troca pelo novo sem criar passo no "voltar"
function rotaAtual(): Rota {
  const novo = redirecionar(window.location.hash);
  if (novo) window.history.replaceState(null, "", novo);
  return lerRota(window.location.hash);
}

type Conexao = "conferindo" | "ok" | "sem_sessao";

export default function App({ cliente }: { cliente?: ClienteApi }) {
  const [rota, setRota] = useState(rotaAtual);
  const [buscando, setBuscando] = useState(false);
  const [conexao, setConexao] = useState<Conexao>(cliente ? "conferindo" : "sem_sessao");

  useEffect(() => {
    const mudou = () => setRota(rotaAtual());
    window.addEventListener("hashchange", mudou);
    return () => window.removeEventListener("hashchange", mudou);
  }, []);

  useEffect(() => {
    if (!cliente) return;
    let vivo = true;
    cliente.abrirSessao().then((ok) => vivo && setConexao(ok ? "ok" : "sem_sessao"))
      .catch(() => vivo && setConexao("sem_sessao"));
    return () => { vivo = false; };
  }, [cliente]);

  // Ctrl+K (ou Cmd+K) abre a busca de telas; nenhum atalho dispara ação
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setBuscando((b) => !b); }
    };
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, []);

  const ir = useCallback((secao: string, sub?: string, aba?: string) => {
    const destino = enderecoDe({ secao, sub, aba });
    if (window.location.hash !== destino) window.location.hash = destino;
    setRota({ secao, sub, aba });
  }, []);

  const secao = acharSecao(rota.secao);
  const sub = acharSub(secao, rota.sub);
  const atualDoMenu = itemAtual(secao.id, sub.id, rota.aba);
  const noGrupo = atualDoMenu?.tipo === "item" ? `${atualDoMenu.secao}/${atualDoMenu.sub}` : "";
  // o que o usuário abriu ou fechou; ao entrar numa tela de dentro, o grupo volta a abrir sozinho
  const [mexidos, setMexidos] = useState<Record<string, boolean>>({});
  useEffect(() => { setMexidos((m) => { const { [noGrupo]: _, ...resto } = m; return resto; }); }, [noGrupo, rota.aba]);

  const linkDe = (m: Extract<ItemMenu, { tipo: "item" }>) => {
    const Icone = m.icone;
    const atual = atualDoMenu === m;
    return (
      <a href={enderecoDe({ secao: m.secao, sub: m.sub, aba: m.aba })} aria-current={atual ? "page" : undefined} className={atual ? "atual" : ""}
         onClick={(e) => { e.preventDefault(); ir(m.secao, m.sub, m.aba); }}>
        <Icone size={17} aria-hidden="true" /><span>{m.titulo}</span>
      </a>
    );
  };

  return (
    <ClienteContexto.Provider value={cliente ?? null}>
    <div className="app">
      <aside className="menu" aria-label="Menu">
        <div className="marca"><span className="marca-ponto" aria-hidden="true" />ToxiCleaner</div>
        <nav>
          <ul>
            {MENU.map((m, i) => {
              if (m.tipo === "grupo") return <li key={i} className="menu-grupo" role="presentation">{m.titulo}</li>;
              if (m.tipo === "espaco") return <li key={i} className="menu-espaco" role="presentation" />;
              const chave = `${m.secao}/${m.sub}`;
              const dos = (x: ItemMenu) => x.tipo === "item" && !!x.aba && x.secao === m.secao && x.sub === m.sub;
              if (m.aba && MENU.some((x) => x.tipo === "item" && x.abre && x.secao === m.secao && x.sub === m.sub)) return null;
              if (!m.abre) return <li key={`${m.titulo}|${m.aba ?? ""}`}>{linkDe(m)}</li>;
              const aberto = mexidos[chave] ?? noGrupo === chave;
              const Icone = m.icone;
              return (
                <li key={m.titulo}>
                  <button type="button" className="menu-abre" aria-expanded={aberto} aria-controls={`menu-${m.sub}`}
                          onClick={() => setMexidos((x) => ({ ...x, [chave]: !aberto }))}>
                    <Icone size={17} aria-hidden="true" /><span>{m.titulo}</span>
                    <ChevronRight size={15} className="menu-seta" aria-hidden="true" />
                  </button>
                  <div id={`menu-${m.sub}`} className={aberto ? "menu-gaveta aberta" : "menu-gaveta"}>
                    <ul>
                      {MENU.filter(dos).map((f) => f.tipo === "item" && <li key={f.aba} className="menu-filho">{linkDe(f)}</li>)}
                    </ul>
                  </div>
                </li>
              );
            })}
          </ul>
        </nav>
        <div className={`conexao ${conexao}`} role="status">
          <span className="conexao-ponto" aria-hidden="true" />
          {conexao === "ok" ? "Conectado ao app" : conexao === "conferindo" ? "Conectando..." : "Sem conexão com o app"}
        </div>
      </aside>
      <main className="principal">
        <FalhaCentral />
        <Pagina secao={secao} sub={sub} aba={rota.aba} aoEscolher={(id) => ir(secao.id, id)} aoAba={(a) => ir(secao.id, sub.id, a)} />
      </main>
      <Busca aberta={buscando} aoFechar={() => setBuscando(false)} aoIr={ir} />
    </div>
    </ClienteContexto.Provider>
  );
}
