import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import type { ClienteApi } from "../api";

// Aviso de versão nova (só avisa: o botão abre o link do release no navegador; nada é baixado nem instalado aqui).
// Sem internet ou resposta estranha, não mostra nada.
type Achado = { versao: string; novidades: string[] };

export async function verificarAtualizacao(c: ClienteApi): Promise<Achado | null> {
  const r = await c.ler<Record<string, unknown>>("/api/atualizacao/verificar", {});
  if (!r || typeof r !== "object" || r.nova !== true || typeof r.versao !== "string") return null;
  const nov = Array.isArray(r.novidades) ? r.novidades.filter((x): x is string => typeof x === "string") : [];
  return { versao: r.versao, novidades: nov };
}

export default function AvisoAtualizacao({ cliente }: { cliente: ClienteApi }) {
  const [achado, setAchado] = useState<Achado | null>(null);
  const [dispensado, setDispensado] = useState(false);
  const [erro, setErro] = useState("");
  useEffect(() => {
    let vivo = true;
    verificarAtualizacao(cliente).then((a) => { if (vivo) setAchado(a); }, () => { /* sem aviso */ });
    return () => { vivo = false; };
  }, [cliente]);
  if (!achado || dispensado) return null;
  const baixar = () => {
    setErro("");
    cliente.ler("/api/atualizacao/abrir_download", {}).catch(() => setErro("Não consegui abrir o link. Tente de novo."));
  };
  return (
    <div className="bloco aviso-atualizacao" role="region" aria-label="Versão nova disponível">
      <p><b>Versão {achado.versao} disponível.</b> Baixe o zip, extraia a pasta inteira e abra o ToxiUnico.exe de novo.</p>
      {achado.novidades.length > 0 && <ul className="texto-2">{achado.novidades.map((n) => <li key={n}>{n}</li>)}</ul>}
      <div className="acoes-linha">
        <button className="botao primario" onClick={baixar}><Download size={15} aria-hidden="true" /> Baixar</button>
        <button className="botao" onClick={() => setDispensado(true)}>Agora não</button>
      </div>
      {erro && <p className="faixa-erro" role="alert">{erro}</p>}
    </div>
  );
}
