import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { ErroApi, type ClienteApi } from "../api";

// Versão nova: popup ao abrir (Atualizar / Fechar) e um botão no menu enquanto houver o que atualizar.
// Sem internet ou resposta estranha, não mostra nada.
type Achado = { versao: string; automatico: boolean };
type Andamento = { fase: "parado" | "baixando" | "instalando"; pct: number; erro: string };

const FRASES: Record<string, string> = {
  ja_rodando: "O robô está trabalhando. Espere terminar e atualize de novo.",
  arquivo_nao_confere: "O arquivo baixado veio diferente do publicado. Nada foi instalado.",
};
const frase = (c: string) => FRASES[c] ?? "Não consegui atualizar. Tente de novo.";

export async function verificarAtualizacao(c: ClienteApi): Promise<Achado | null> {
  const r = await c.ler<Record<string, unknown>>("/api/atualizacao/verificar", {});
  if (!r || typeof r !== "object" || r.nova !== true || typeof r.versao !== "string") return null;
  return { versao: r.versao, automatico: r.automatico === true };
}

export default function AvisoAtualizacao({ cliente }: { cliente: ClienteApi }) {
  const [achado, setAchado] = useState<Achado | null>(null);
  const [aberto, setAberto] = useState(true);
  const [and, setAnd] = useState<Andamento | null>(null);
  const [erro, setErro] = useState("");
  useEffect(() => {
    let vivo = true;
    verificarAtualizacao(cliente).then((a) => { if (vivo) setAchado(a); }, () => { /* sem aviso */ });
    return () => { vivo = false; };
  }, [cliente]);
  const ocupado = and?.fase === "baixando" || and?.fase === "instalando";
  useEffect(() => {
    if (!ocupado) return;
    const t = setTimeout(() => cliente.ler<Andamento>("/api/atualizacao/andamento", {}).then((a) => {
      setAnd(a);
      if (a.erro) setErro(frase(a.erro));
    }, () => { /* o app está fechando para instalar */ }), 1000);
    return () => clearTimeout(t);
  }, [cliente, and, ocupado]);
  if (!achado) return null;
  const atualizar = () => {
    setErro("");
    cliente.ler<{ automatico?: boolean }>("/api/atualizacao/atualizar", {}).then(
      (r) => (r.automatico ? setAnd({ fase: "baixando", pct: 0, erro: "" }) : setAberto(false)),
      (e) => setErro(frase(e instanceof ErroApi ? e.codigo : "")));
  };
  return (
    <>
      <button type="button" className="botao primario botao-atualizar" onClick={() => setAberto(true)}>
        <Download size={15} aria-hidden="true" /> <span>Atualizar</span>
      </button>
      {aberto && (
        <div className="veu-atualizar">
          <div className="bloco caixa-atualizar" role="dialog" aria-modal="true" aria-label="Atualização disponível">
            <h3>Precisa atualizar</h3>
            <p className="texto-2" role="status">
              {and?.fase === "baixando" ? `Baixando a versão ${achado.versao}: ${and.pct}%`
                : and?.fase === "instalando" ? "Instalando. O app vai fechar e abrir sozinho."
                : achado.automatico ? `Saiu a versão ${achado.versao} da Atena.`
                : `Saiu a versão ${achado.versao} da Atena. O download abre no navegador.`}
            </p>
            {erro && <p className="faixa-erro" role="alert">{erro}</p>}
            <div className="acoes-linha">
              <button type="button" className="botao primario" disabled={ocupado} onClick={atualizar}>Atualizar</button>
              <button type="button" className="botao" onClick={() => setAberto(false)}>Fechar</button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
