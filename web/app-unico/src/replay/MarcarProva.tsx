import { useState, type ReactNode } from "react";
import Previa from "./Previa";
import { usePedido } from "./dados";
import { Aviso } from "./Fila";
import type { ApiVozChat, Mensagem } from "./vozchat";

// Marcar a prova como dentro do replay (E6): as frases marcadas junto com as mensagens do jogador, e recortes de áudio por
// momento. Tudo fica neste PC; o envio ao Drive é só a prévia.

const chaveNome = (n: string) => n.normalize("NFD").toLowerCase().replace(/[^a-z0-9]/g, "");

/** "12:05" -> 725. Uma linha ruim recusa tudo. */
export function lerMomentos(texto: string): number[] | null {
  const linhas = texto.split("\n").map((l) => l.trim()).filter(Boolean);
  const achados = linhas.map((l) => /^(\d{1,3}):([0-5]\d)$/.exec(l));
  if (!linhas.length || linhas.length > 50 || achados.some((m) => !m)) return null;
  return achados.map((m) => Number(m![1]) * 60 + Number(m![2]));
}

type Prova = { titulo: string; texto: string; faltando: number; erro: string | null };

type Props = {
  api: ApiVozChat; partida: string; jogador: string; nome: string; frases: { i: number; ini: number }[];
  abrir: (titulo: string) => ReactNode;
};

export default function MarcarProva({ api, partida, jogador, nome, frases, abrir }: Props) {
  const [mensagens, setMensagens] = useState<Mensagem[] | null>(null);
  const [marcadas, setMarcadas] = useState<string[]>([]);
  const [prova, setProva] = useState<{ de: string; r: Prova } | null>(null);
  const [momentos, setMomentos] = useState("");
  const [semChat, setSemChat] = useState(false);
  const leitura = usePedido();
  const gerar = usePedido();
  const recortar = usePedido();
  const chave = (m: Mensagem) => `${m.i}|${m.hora}`;
  const escolhidas = (mensagens ?? []).filter((m) => marcadas.includes(chave(m)));
  const selecao = { frases: frases.map((f) => ({ i: f.i, ini: f.ini })), mensagens: escolhidas.map((m) => ({ i: m.i, hora: m.hora })) };
  const de = JSON.stringify(selecao);
  const tempos = lerMomentos(momentos);
  const verChat = () => leitura.pedir(async () => {
    setSemChat(false); setMensagens(null); setMarcadas([]);
    const c = await api.chat(partida);
    if (c.estado !== "lido") { setSemChat(true); return; }
    setMensagens(c.mensagens.filter((m) => chaveNome(m.nome) === chaveNome(nome)));
  });
  return (
    <details>
      <summary>Voz e chat na mesma prova, e momentos do áudio</summary>
      <div className="caso-decidir"><button type="button" className="botao" disabled={leitura.ocupado} onClick={verChat}>Ver as mensagens deste jogador</button></div>
      <Aviso aviso={leitura.aviso} />
      {semChat && <p className="texto-2">O chat desta partida ainda não foi lido. Leia na aba Chat.</p>}
      {mensagens && (mensagens.length === 0 ? <p className="texto-2">Nenhuma mensagem com o nick deste jogador.</p> : (
        <ul className="frases" aria-label="Mensagens do jogador">
          {mensagens.map((m) => (
            <li key={chave(m)}><label className="marcar">
              <input type="checkbox" checked={marcadas.includes(chave(m))}
                     onChange={() => setMarcadas((x) => (x.includes(chave(m)) ? x.filter((y) => y !== chave(m)) : [...x, chave(m)]))} />
              <span className="mono texto-3">{m.hora}</span> <span className="texto-cru">{m.texto}</span></label></li>
          ))}
        </ul>
      ))}
      <p className="semana-aviso">Com mensagens marcadas, o Replay GC abre o admin da GC com o seu login para o print. A prova fica só neste PC.</p>
      <div className="caso-decidir">
        <button type="button" className="botao primario" disabled={(!frases.length && !escolhidas.length) || gerar.ocupado}
                onClick={() => gerar.pedir(async () => { setProva(null); setProva({ de, r: await api.provaJunta({ partida, ref: jogador, ...selecao }) }); })}>
          Juntar voz e chat ({frases.length} de voz, {escolhidas.length} de chat)
        </button>
      </div>
      <Aviso aviso={gerar.aviso} />
      {prova && prova.de === de && (
        <div role="region" aria-label="Prova junta">
          {prova.r.erro ? <p className="faixa-erro" role="alert">{prova.r.erro}</p> : <p><b>{prova.r.titulo}</b></p>}
          {prova.r.faltando > 0 && <p className="semana-aviso">Mensagens não achadas no chat do admin: {prova.r.faltando}.</p>}
          <textarea className="campo prova-texto" readOnly rows={3} value={prova.r.texto} aria-label="Texto da prova junta" onFocus={(e) => e.target.select()} />
          {!prova.r.erro && prova.r.titulo && <>{abrir(prova.r.titulo)}<Previa pedido={{ acao: "drive_prova", partida, ref: jogador }} rotulo="Enviar ao Drive" /></>}
        </div>
      )}
      <label className="punir-campo"><span>Momentos (minuto:segundo, um por linha)</span>
        <textarea className="campo mono" rows={3} value={momentos} placeholder="12:05" onChange={(e) => setMomentos(e.target.value)} /></label>
      <div className="caso-decidir">
        <button type="button" className="botao" disabled={!tempos || recortar.ocupado}
                onClick={() => recortar.pedir(async () => { await api.momentos(partida, jogador, tempos!); setMomentos(""); },
                                              "Áudios salvos neste PC (15 s antes e 10 s depois de cada momento).")}>Salvar os áudios</button>
        {momentos.trim() && !tempos && <span className="ficha-falha">Use minuto:segundo, no máximo 50 linhas.</span>}
      </div>
      <Aviso aviso={recortar.aviso} />
    </details>
  );
}
