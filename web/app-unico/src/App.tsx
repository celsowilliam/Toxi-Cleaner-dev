import { useCallback, useEffect, useState } from "react";
import { Search } from "lucide-react";
import Busca from "./Busca";
import Pagina from "./Pagina";
import { SECOES, acharSecao, acharSub } from "./secoes";
import type { ClienteApi } from "./api";
import { ClienteContexto } from "./contexto";

// Casca do app único (passo 0): menu fixo das 9 seções, página de cada uma (lista + detalhe) e Ctrl+K.
// Navegação pelo fragmento "#/secao/sub" (F5 volta na mesma tela; nada de dado de jogador na URL).

export function lerRota(hash: string): { secao: string; sub?: string } {
  const m = /^#\/([a-z]+)(?:\/([a-z]+))?$/.exec(hash || "");
  if (!m || !SECOES.some((s) => s.id === m[1])) return { secao: "inicio" };
  return { secao: m[1], sub: m[2] };
}

type Conexao = "conferindo" | "ok" | "sem_sessao";

export default function App({ cliente }: { cliente?: ClienteApi }) {
  const [rota, setRota] = useState(() => lerRota(window.location.hash));
  const [buscando, setBuscando] = useState(false);
  const [conexao, setConexao] = useState<Conexao>(cliente ? "conferindo" : "sem_sessao");

  useEffect(() => {
    const mudou = () => setRota(lerRota(window.location.hash));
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

  const ir = useCallback((secao: string, sub?: string) => {
    const destino = sub ? `#/${secao}/${sub}` : `#/${secao}`;
    if (window.location.hash !== destino) window.location.hash = destino;
    setRota({ secao, sub });
  }, []);

  const secao = acharSecao(rota.secao);
  const sub = acharSub(secao, rota.sub);

  return (
    <ClienteContexto.Provider value={cliente ?? null}>
    <div className="app">
      <aside className="menu" aria-label="Menu">
        <div className="marca"><span className="marca-ponto" aria-hidden="true" />ToxiBot</div>
        <button className="menu-busca" onClick={() => setBuscando(true)}>
          <Search size={15} aria-hidden="true" /><span>Ir para...</span><kbd>Ctrl K</kbd>
        </button>
        <nav>
          <ul>
            {SECOES.map((s) => {
              const Icone = s.icone;
              const atual = s.id === secao.id;
              return (
                <li key={s.id} className={s.id === "classico" ? "separado" : ""}>
                  <a href={`#/${s.id}`} aria-current={atual ? "page" : undefined} className={atual ? "atual" : ""}
                     onClick={(e) => { e.preventDefault(); ir(s.id); }}>
                    <Icone size={17} aria-hidden="true" /><span>{s.titulo}</span>
                  </a>
                </li>
              );
            })}
          </ul>
        </nav>
        <div className={`conexao ${conexao}`} role="status">
          <span className="conexao-ponto" aria-hidden="true" />
          {conexao === "ok" ? "Conectado ao app" : conexao === "conferindo" ? "Conectando..." : "Abra pelo app"}
        </div>
      </aside>
      <main className="principal">
        <Pagina secao={secao} sub={sub} aoEscolher={(id) => ir(secao.id, id)} />
      </main>
      <Busca aberta={buscando} aoFechar={() => setBuscando(false)} aoIr={ir} />
    </div>
    </ClienteContexto.Provider>
  );
}
