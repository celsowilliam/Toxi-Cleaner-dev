import { useEffect, useMemo, useRef, useState } from "react";
import { LoaderCircle } from "lucide-react";
import { ErroApi, type ClienteApi } from "../api";
import { useCliente } from "../contexto";
import { RespostaEstranha, mensagemErro } from "../reports/dados";

// Configurações > ToxiCleaner (F2): o limite de pontos por jogador do Devolver RP, o mesmo que o Clássico guarda neste
// PC. Só escrita local; nada vai à GC. Sem ler o valor atual, não há o que salvar (nunca o padrão no lugar do erro).

const MENSAGENS: Record<string, string> = {
  limite_invalido: "Use um número inteiro de 1 a 10000.",
  nao_consegui_ler: "Não consegui ler as preferências deste PC.",
  nao_consegui_gravar: "Não consegui gravar: o valor anterior continua valendo.",
};
const frase = (e: unknown) => (e instanceof ErroApi ? MENSAGENS[e.codigo] ?? "Não consegui falar com o app." : mensagemErro(e));

type Limite = { rp_limite: number; padrao: number; teto: number };
const inteiro = (v: unknown, teto: number): v is number => Number.isInteger(v) && (v as number) >= 1 && (v as number) <= teto;

function api(cliente: ClienteApi) {
  return {
    ler: async (): Promise<Limite> => {
      const r = await cliente.ler<Partial<Limite>>("/api/config_toxi/ler", {});
      if (!r || !inteiro(r.teto, 1_000_000) || !inteiro(r.padrao, r.teto) || !inteiro(r.rp_limite, r.teto)) throw new RespostaEstranha();
      return r as Limite;
    },
    salvar: async (rp_limite: number): Promise<void> => {
      const r = await cliente.ler<{ rp_limite?: unknown }>("/api/config_toxi/salvar", { rp_limite });
      if (!r || r.rp_limite !== rp_limite) throw new RespostaEstranha();
    },
  };
}

export default function TelaToxi() {
  const cliente = useCliente();
  if (!cliente) return <p className="aviso-tela">Abra pelo app para ver as configurações.</p>;
  return <Limite cliente={cliente} />;
}

function Limite({ cliente }: { cliente: ClienteApi }) {
  const rotas = useMemo(() => api(cliente), [cliente]);
  const [atual, setAtual] = useState<Limite | null>(null);
  const [texto, setTexto] = useState("");
  const [erro, setErro] = useState("");
  const [aviso, setAviso] = useState<{ texto: string; erro: boolean } | null>(null);
  const [gravando, setGravando] = useState(false);
  const [vez, setVez] = useState(0);
  const voando = useRef(false);

  useEffect(() => {
    let vivo = true;
    setAtual(null); setErro("");
    rotas.ler().then((l) => { if (vivo) { setAtual(l); setTexto(String(l.rp_limite)); } },
                     (e) => { if (vivo) setErro(frase(e)); });
    return () => { vivo = false; };
  }, [rotas, vez]);

  if (erro) {
    return (
      <div className="tela-hist">
        <p className="faixa-erro" role="alert">{erro}</p>
        <div><button type="button" className="botao" onClick={() => setVez((v) => v + 1)}>Tentar de novo</button></div>
      </div>
    );
  }
  if (!atual) return <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo...</p>;

  const valor = /^\d{1,6}$/.test(texto.trim()) ? Number(texto.trim()) : NaN;
  const valido = inteiro(valor, atual.teto);
  const salvar = () => {
    if (!valido || voando.current) return;
    voando.current = true; setGravando(true); setAviso(null);
    rotas.salvar(valor).then(
      () => { setAtual({ ...atual, rp_limite: valor }); setAviso({ texto: "Salvo neste PC.", erro: false }); },
      (e) => setAviso({ texto: frase(e), erro: true }))
      .finally(() => { voando.current = false; setGravando(false); });
  };

  return (
    <div className="tela-hist">
      <section className="detalhe fila-replay" aria-label="Limite de pontos">
        <h3 className="hist-titulo">Limite de pontos por jogador</h3>
        <p className="texto-2 pequeno">O máximo de RP que uma devolução dá a cada jogador. Vale neste PC. Padrão: {atual.padrao}; teto: {atual.teto}.</p>
        <form className="barra-busca" onSubmit={(e) => { e.preventDefault(); salvar(); }}>
          <label>Pontos
            <input className="campo mono" inputMode="numeric" value={texto} maxLength={6}
                   onChange={(e) => { setAviso(null); setTexto(e.target.value); }} />
          </label>
          <button type="submit" className="botao primario" disabled={!valido || valor === atual.rp_limite || gravando}>Salvar</button>
          <span className="barra-info texto-3">Valendo agora: {atual.rp_limite}</span>
        </form>
        {!valido && <p className="texto-3 pequeno">Use um número inteiro de 1 a {atual.teto}.</p>}
        {aviso && <p className={aviso.erro ? "faixa-erro" : "texto-2"} role={aviso.erro ? "alert" : "status"}>{aviso.texto}</p>}
      </section>
    </div>
  );
}
