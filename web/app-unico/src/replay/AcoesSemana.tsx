import { useState } from "react";
import { DownloadCloud } from "lucide-react";
import type { ApiReplay } from "./dados";
import { Aviso } from "./Fila";
import { usePedido } from "./dados";

// Semana (E1): buscar uma semana nova no admin e baixar as demos dela, pelo Replay GC deste PC. Gravar na planilha é
// ação real e segue desligado.

export const ABRE_NAVEGADOR = "Extrair e baixar demos fazem o Replay GC abrir o navegador dele e ler a GC ou o report com o seu login.";
export const NOME_SEMANA = /^Semana [0-9]{1,3}(?:_[0-9]{1,2})?$/;
const entre = (t: string, max: number) => t === "" || (/^\d{1,2}$/.test(t) && Number(t) >= 1 && Number(t) <= max);

export function ExtrairSemana({ api, depois }: { api: ApiReplay; depois: () => void }) {
  const { ocupado, aviso, pedir } = usePedido(depois);
  const [semana, setSemana] = useState("");
  const [dias, setDias] = useState("");
  const [limite, setLimite] = useState("");
  const nome = semana.trim();
  const ok = NOME_SEMANA.test(nome) && entre(dias, 60) && entre(limite, 50);
  const extrair = () => {
    if (!ok) return;
    pedir(() => api.mandar("extrair", { semana: nome, ...(dias ? { dias: Number(dias) } : {}), ...(limite ? { limite: Number(limite) } : {}) }),
          `Extração da ${nome} enviada ao Replay GC. Acompanhe na fila.`);
  };
  return (
    <section className="detalhe fila-replay" aria-label="Extrair semana">
      <h3 className="hist-titulo">Extrair uma semana nova</h3>
      <form className="barra-busca" onSubmit={(e) => { e.preventDefault(); extrair(); }}>
        <label>Nome da semana<input className="campo" value={semana} onChange={(e) => setSemana(e.target.value)} placeholder="Semana 20" maxLength={20} /></label>
        <label>Quantos dias<input className="campo mono" inputMode="numeric" value={dias} onChange={(e) => setDias(e.target.value)} placeholder="1 a 60" maxLength={2} /></label>
        <label>Limite de jogadores<input className="campo mono" inputMode="numeric" value={limite} onChange={(e) => setLimite(e.target.value)} placeholder="1 a 50" maxLength={2} /></label>
        <button type="submit" className="botao primario" disabled={!ok || ocupado}>Extrair</button>
      </form>
      <p className="texto-2 pequeno">{ABRE_NAVEGADOR}</p>
      {(semana || dias || limite) && !ok && <p className="texto-3 pequeno">Nome como "Semana 20", dias de 1 a 60 e limite de 1 a 50 (os dois últimos podem ficar em branco).</p>}
      <Aviso aviso={aviso} />
    </section>
  );
}

/** Baixa as demos e gera os replays: da semana toda ou só das partidas pedidas. */
export function Preparar({ api, semana, partidas, rotulo, depois }: {
  api: ApiReplay; semana: string; partidas?: string[]; rotulo: string; depois: () => void;
}) {
  const [resultado, setResultado] = useState("");
  const { ocupado, aviso, pedir } = usePedido(depois);
  const preparar = () => {
    setResultado("");
    pedir(async () => {
      const r = await api.mandar("preparar", { semana, ...(partidas ? { partidas } : {}) });
      const novas = Number(r.novas) || 0, links = Number(r.buscar_links) || 0;
      setResultado(`${novas} ${novas === 1 ? "partida entrou" : "partidas entraram"} na fila${links ? `; buscando o link de ${links}` : ""}.`);
    });
  };
  return (
    <div className="caso-decidir">
      <button type="button" className="botao" disabled={ocupado} onClick={preparar}><DownloadCloud size={14} aria-hidden="true" />{rotulo}</button>
      {resultado && <span className="texto-2" role="status">{resultado}</span>}
      <Aviso aviso={aviso} />
    </div>
  );
}
