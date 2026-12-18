import { usePedidoVeredito } from "./replay/pedidoVeredito";
import { FalhaCentral } from "./FalhaCentral";
import { useCallback, useEffect, useState } from "react";
import Busca from "./Busca";
import Pagina from "./Pagina";
import MenuLateral from "./MenuLateral";
import { ROTAS_ANTIGAS, SECAO_INICIAL, SECOES, acharSecao, acharSub } from "./secoes";
import type { ClienteApi } from "./api";
import { ClienteContexto } from "./contexto";
import AvisoAtualizacao from "./inicio/AvisoAtualizacao";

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

  const aviso = usePedidoVeredito(cliente ?? null, rota.secao === "replay" && acharSub(acharSecao("replay"), rota.sub).id === "semana",
    useCallback(() => ir("replay", "semana"), [ir]));

  const secao = acharSecao(rota.secao);
  const sub = acharSub(secao, rota.sub);

  return (
    <ClienteContexto.Provider value={cliente ?? null}>
    <div className="app">
      <aside className="menu" aria-label="Menu">
        <div className="marca"><span className="marca-ponto" aria-hidden="true" />Atena</div>
        <MenuLateral secao={secao.id} sub={sub.id} aba={rota.aba} aoIr={ir} />
        {cliente && conexao === "ok" && <AvisoAtualizacao cliente={cliente} />}
        <div className={`conexao ${conexao}`} role="status">
          <span className="conexao-ponto" aria-hidden="true" />
          {conexao === "ok" ? "Conectado ao app" : conexao === "conferindo" ? "Conectando..." : "Sem conexão com o app"}
        </div>
      </aside>
      <main className="principal">
        <FalhaCentral />
        {aviso && (
          <div className="replay-barra" role="status">
            <span className="texto-2">A prova do replay está pronta. Abrir o veredito sai desta tela e apaga o que não foi salvo.</span>
            <button type="button" className="botao" onClick={aviso}>Abrir veredito</button>
          </div>
        )}
        <Pagina secao={secao} sub={sub} aba={rota.aba} aoEscolher={(id) => ir(secao.id, id)} aoAba={(a) => ir(secao.id, sub.id, a)} />
      </main>
      <Busca aberta={buscando} aoFechar={() => setBuscando(false)} aoIr={ir} />
    </div>
    </ClienteContexto.Provider>
  );
}
