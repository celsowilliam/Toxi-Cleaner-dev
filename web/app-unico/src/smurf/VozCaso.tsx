import { useState } from "react";
import { Play } from "lucide-react";
import { useCliente } from "../contexto";
import { smurf, type ComparacaoVoz, type PerfilVoz, type Voz } from "./dados";

// Vozes das contas lado a lado (Replay, smurf_voz). Só mostra comparações que já existem; criar e baixar demo é na tela
// Vozes do Smurf. O áudio é pedido na hora do clique e toca pela URL do servidor (/arquivo/<id>?t=<token arquivo>, 10 min).
// Regras do Replay mantidas: apaga sozinha em 2 h sem uso; demo com mais de 7 dias "Passou dos 7 dias".

export default function VozCaso({ voz }: { voz?: Voz | null }) {
  if (!voz) return <p className="lendo pequeno">Procurando vozes...</p>;
  if ("erro" in voz) {
    const motivo = voz.erro === "replay_ausente" ? "o Replay não está neste PC" : "a leitura falhou";
    return <p className="voz-vazia">Não consegui ler as vozes: {motivo}.</p>;
  }
  if (!voz.comparacoes.length) {
    return <p className="voz-vazia">Nenhuma comparação de voz destas contas aqui. Para comparar, abra <a href="#/smurf/vozes">Vozes do Smurf</a>.</p>;
  }
  const cmp = [...voz.comparacoes].sort((x, y) => (y.criada ?? 0) - (x.criada ?? 0))[0];
  return <Comparacao cmp={cmp} />;
}

function Comparacao({ cmp }: { cmp: ComparacaoVoz }) {
  const minutos = Math.max(0, Math.round((cmp.expira_em_s ?? 0) / 60));
  return (
    <div className="voz">
      <p className="texto-3 pequeno">
        {cmp.rodando ? "Baixando e tirando a voz..." : cmp.expirada ? "Esta comparação passou de 2 h sem uso e será apagada." : `Apaga sozinha em ${minutos} min sem uso.`}
      </p>
      <div className="voz-perfis">
        {cmp.perfis.map((p) => <PerfilVozCartao key={p.letra} cmp={cmp.id} perfil={p} />)}
      </div>
    </div>
  );
}

function PerfilVozCartao({ cmp, perfil }: { cmp: string; perfil: PerfilVoz }) {
  const cliente = useCliente();
  const [url, setUrl] = useState("");
  const [erro, setErro] = useState("");
  const ouvir = async () => {
    if (!cliente) return;
    setErro("");
    try { setUrl(await smurf(cliente).vozAudio(cmp, perfil.letra)); }
    catch { setErro("Não consegui abrir o áudio."); }
  };
  return (
    <div className="voz-perfil" aria-label={`Voz ${perfil.letra}`}>
      <div className="voz-topo">
        <span className="letra">{perfil.letra}</span>
        <span className="texto-2 pequeno">{perfil.msg || rotuloEstado(perfil.estado)}</span>
      </div>
      {perfil.tem_audio ? (
        url ? <audio controls src={url} preload="none" /> : (
          <button className="botao" onClick={ouvir}><Play size={14} aria-hidden="true" />Ouvir</button>
        )
      ) : <p className="texto-3 pequeno">Sem áudio pronto.</p>}
      {erro && <p className="ficha-falha">{erro}</p>}
      {perfil.partidas?.length ? (
        <ul className="voz-partidas">
          {perfil.partidas.map((x, i) => (
            <li key={`${x.lobby}-${i}`}>
              <span>{x.mapa || "Partida"} · {x.data || "sem data"}</span>
              <span className={x.estado === "vencida" ? "aviso" : "texto-3"}>{x.msg || rotuloEstado(x.estado)}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

function rotuloEstado(e?: string): string {
  return ({ pronta: "Pronta", sem_voz: "Sem voz", vencida: "Passou dos 7 dias", erro: "Falhou", baixando: "Baixando...",
            fila: "Na fila" } as Record<string, string>)[e ?? ""] ?? (e || "Não consegui ler");
}
