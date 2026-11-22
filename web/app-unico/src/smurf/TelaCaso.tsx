import { useEffect, useMemo, useRef, useState } from "react";
import { LoaderCircle } from "lucide-react";
import { SemSessao } from "../api";
import { useCliente } from "../contexto";
import VistaCaso from "./VistaCaso";
import { smurf, type FotoPar, type Voz } from "./dados";
import { carregarDepoisDaFicha, dormir, LIMITE_MS, type Faixas3 } from "./leitura";

// Smurf > Caso de smurf (passo 2): o caso aberto por último (um par da lista ou o Comparar contas), em tela cheia.
// Só lê o que o app já leu; não abre conta nova sozinho. Sem caso: diz de onde abrir.

export default function TelaCaso({ intervaloMs = 1000 }: { intervaloMs?: number }) {
  const cliente = useCliente();
  const api = useMemo(() => (cliente ? smurf(cliente) : null), [cliente]);
  const [foto, setFoto] = useState<FotoPar | null>(null);
  const [faixas, setFaixas] = useState<Faixas3>({});
  const [voz, setVoz] = useState<Voz | null>(null);
  const [erro, setErro] = useState("");
  const vivo = useRef(true);

  useEffect(() => {
    vivo.current = true;
    if (!api) return undefined;
    const atual = () => vivo.current;
    (async () => {
      const inicio = Date.now();
      let f: FotoPar;
      for (;;) {
        f = await api.estadoPar();
        if (!atual()) return;
        setFoto(f);
        if (f.estado !== "buscando" || Date.now() - inicio > LIMITE_MS) break;
        await dormir(intervaloMs);
      }
      if (f.estado === "pronto" && (f.steams ?? []).filter(Boolean).length >= 2) {
        carregarDepoisDaFicha(api, f, atual, intervaloMs, (n, x) => setFaixas((v) => ({ ...v, [n]: x })), setVoz);
      }
    })().catch((e) => {
      if (atual()) setErro(e instanceof SemSessao ? "A sessão terminou. Abra o app de novo pelo atalho." : "Não consegui falar com o app.");
    });
    return () => { vivo.current = false; };
  }, [api, intervaloMs]);

  if (!cliente) return <p className="aviso-tela">Abra pelo app para ver o caso.</p>;
  if (erro) return <p className="faixa-erro" role="alert">{erro}</p>;
  if (!foto) return <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Procurando o caso aberto...</p>;
  if (foto.estado === "buscando") {
    return <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />{foto.mensagem || "Lendo as contas..."}</p>;
  }
  if (foto.estado !== "pronto" || (foto.steams ?? []).filter(Boolean).length < 2) {
    return (
      <div className="caso-vazio detalhe">
        <h3>Nenhum caso aberto</h3>
        <p className="texto-2">Abra um par em <a href="#/smurf/pares">Pares do EMAC</a> ou compare de 2 a 6 contas em
          <a href="#/smurf/comparar"> Comparar contas</a>. O caso aparece aqui, com as faixas Conta, Jogo e Voz.</p>
      </div>
    );
  }
  return <div className="detalhe caso-cheio"><VistaCaso foto={foto} faixas={faixas} voz={voz} /></div>;
}
