import { useMemo, useState } from "react";
import { FileUp } from "lucide-react";
import type { ClienteApi } from "../api";
import { mensagemReplay, usePedido } from "./dados";
import { Aviso } from "./Fila";
import { vozChat, type Arquivo } from "./vozchat";

// "Pela demo" (E2): usar uma demo ou um áudio que já está no PC. A tela não escolhe caminho: só os arquivos que o Replay
// lista (Downloads e Demos_GC). A lista só é lida quando o staff pede.

export default function ArquivosPc({ cliente, aoEnviar }: { cliente: ClienteApi; aoEnviar?: (item: string) => void }) {
  const api = useMemo(() => vozChat(cliente), [cliente]);
  const [lista, setLista] = useState<Arquivo[] | null>(null);
  const [erro, setErro] = useState("");
  const [lendo, setLendo] = useState(false);
  const [ref, setRef] = useState("");
  const [nome, setNome] = useState("");
  const [partida, setPartida] = useState("");
  const { ocupado, aviso, pedir } = usePedido();
  const ver = () => {
    setLendo(true); setErro(""); setRef("");
    api.arquivos().then(setLista, (e) => { setLista(null); setErro(mensagemReplay(e)); }).finally(() => setLendo(false));
  };
  const partidaOk = partida.trim() === "" || /^\d{5,12}$/.test(partida.trim());
  const escolhido = lista?.find((a) => a.ref === ref);
  const enviar = () => {
    if (!escolhido || !partidaOk) return;
    pedir(async () => {
      const item = await api.enviarArquivo({ ref, ...(nome.trim() ? { nome: nome.trim() } : {}), ...(partida.trim() ? { partida: partida.trim() } : {}) });
      aoEnviar?.(item);
    }, "Arquivo enviado ao Replay GC. Acompanhe na fila; o resultado aparece na aba Voz.");
  };
  return (
    <section className="detalhe fila-replay" aria-label="Demo ou áudio do PC">
      <div className="detalhe-topo">
        <h3 className="hist-titulo">Pela demo ou por um áudio do PC</h3>
        <button type="button" className="botao" disabled={lendo} onClick={ver}><FileUp size={14} aria-hidden="true" />{lista ? "Ler de novo" : "Ver arquivos do PC"}</button>
      </div>
      <p className="texto-3 pequeno">Aparecem os arquivos de Downloads e Demos_GC. Se o seu não estiver aqui, ponha em Downloads.</p>
      {erro && <p className="faixa-erro" role="alert">{erro}</p>}
      {lista && (lista.length === 0 ? <p className="texto-2">Nenhuma demo ou áudio nessas pastas.</p> : (
        <form className="barra-busca" onSubmit={(e) => { e.preventDefault(); enviar(); }}>
          <label>Arquivo
            <select className="campo" value={ref} onChange={(e) => setRef(e.target.value)}>
              <option value="">Escolha</option>
              {lista.map((a) => <option key={a.ref} value={a.ref}>{a.demo ? "Demo" : "Áudio"} · {a.nome} · {a.pasta} · {a.quando}</option>)}
            </select>
          </label>
          <label>Nick (opcional)<input className="campo" value={nome} maxLength={32} onChange={(e) => setNome(e.target.value)} /></label>
          <label>ID da partida (opcional)<input className="campo mono" inputMode="numeric" value={partida} maxLength={12} onChange={(e) => setPartida(e.target.value)} /></label>
          <button type="submit" className="botao primario" disabled={!escolhido || !partidaOk || ocupado}>
            {escolhido && !escolhido.demo ? "Transcrever o áudio" : "Separar as vozes"}
          </button>
        </form>
      ))}
      <Aviso aviso={aviso} />
    </section>
  );
}
