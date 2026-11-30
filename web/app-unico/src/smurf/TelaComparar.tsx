import { useEffect, useMemo, useRef, useState } from "react";
import { GitCompareArrows, LoaderCircle, Plus, X } from "lucide-react";
import { ErroApi, SemSessao } from "../api";
import { useCliente } from "../contexto";
import VistaCaso from "./VistaCaso";
import { LETRAS, MAX_CONTAS, problemaEntradas, smurf, type FotoPar, type Voz } from "./dados";
import { carregarDepoisDaFicha, dormir, LIMITE_MS, type Faixas3 } from "./leitura";

// Smurf > Comparar contas: de 2 a 6 contas (Steam, link do perfil ou ID da GC, como no Painel). Só leitura.
// Ao abrir, mostra o último caso aberto no app (um par da lista ou a comparação anterior), sem abrir conta nova.
// O que foi digitado fica só nesta tela (nada no localStorage) e vai para o app, que resolve e confere cada conta.

export default function TelaComparar({ intervaloMs = 1000 }: { intervaloMs?: number }) {
  const cliente = useCliente();
  const api = useMemo(() => (cliente ? smurf(cliente) : null), [cliente]);
  const [entradas, setEntradas] = useState(["", ""]);
  const [foto, setFoto] = useState<FotoPar | null>(null);
  const [lendo, setLendo] = useState(false);
  const [faixas, setFaixas] = useState<Faixas3>({});
  const [voz, setVoz] = useState<Voz | null>(null);
  const [erro, setErro] = useState("");
  const vivo = useRef(true);
  const geracao = useRef(0);

  const [anterior, setAnterior] = useState(false);          // o que está na tela é o caso que já estava aberto no app

  useEffect(() => {
    vivo.current = true;
    return () => { vivo.current = false; };
  }, []);

  useEffect(() => {
    if (!api) return undefined;
    let montada = true;
    const minha = geracao.current;                         // o staff pediu outra comparação: esta leitura não vale mais
    const atual = () => montada && vivo.current && geracao.current === minha;
    (async () => {
      const inicio = Date.now();
      let f: FotoPar;
      for (;;) {
        f = await api.estadoPar();
        if (!atual()) return;
        if (f?.estado !== "buscando" || Date.now() - inicio > LIMITE_MS) break;
        await dormir(intervaloMs);
      }
      if (f?.estado !== "pronto" || (f.steams ?? []).filter(Boolean).length < 2) return;
      setFoto(f); setAnterior(true);
      carregarDepoisDaFicha(api, f, atual, intervaloMs, (n, x) => setFaixas((v) => ({ ...v, [n]: x })), setVoz);
    })().catch((e) => {
      if (!atual()) return;
      setErro(e instanceof SemSessao ? "A sessão terminou. Abra o app de novo pelo atalho." : "Não consegui ler o caso já aberto.");
    });
    return () => { montada = false; };
  }, [api, intervaloMs]);

  const problema = problemaEntradas(entradas);
  const comparar = async () => {
    if (!api || problema) return;
    const cheias = entradas.map((x) => x.trim()).filter(Boolean);
    const minha = ++geracao.current;
    const atual = () => vivo.current && geracao.current === minha;
    setErro(""); setFoto(null); setAnterior(false); setFaixas({}); setVoz(null); setLendo(true);
    try {
      await api.abrirComparar(cheias);
      const inicio = Date.now();
      let f: FotoPar;
      for (;;) {
        f = await api.estadoPar();
        if (!atual()) return;
        // é desta comparação: sem id de par e com uma conta por entrada (outra leitura que assumir não aparece aqui)
        const minhaFoto = (f.id === null || f.id === undefined) && (f.steams ?? []).length === cheias.length;
        if (minhaFoto && f.estado !== "buscando") break;
        if (Date.now() - inicio > LIMITE_MS) { setErro("A leitura das contas demorou demais."); setLendo(false); return; }
        await dormir(intervaloMs);
      }
      setFoto(f); setLendo(false);
      if (f.estado === "pronto") {
        carregarDepoisDaFicha(api, f, atual, intervaloMs, (n, x) => setFaixas((v) => ({ ...v, [n]: x })), setVoz);
      }
    } catch (e) {
      if (!atual()) return;
      setLendo(false);
      setErro(e instanceof SemSessao ? "A sessão terminou. Abra o app de novo pelo atalho."
        : e instanceof ErroApi && e.status === 409 ? "Espere a leitura em andamento terminar."
        : e instanceof ErroApi && e.status === 400 ? "Confira as contas: alguma não foi reconhecida."
        : "Não consegui falar com o app.");
    }
  };

  const mudar = (i: number, v: string) => setEntradas((x) => x.map((y, j) => (j === i ? v : y)));
  if (!cliente) return <p className="aviso-tela">Abra pelo app para comparar contas.</p>;

  return (
    <div className="tela-comparar">
      <form className="comparar-form" onSubmit={(e) => { e.preventDefault(); comparar(); }} aria-label="Contas para comparar">
        <div className="comparar-campos">
          {entradas.map((v, i) => (
            <label key={i} className="comparar-campo">
              <span className="letra">{LETRAS[i]}</span>
              <input value={v} onChange={(e) => mudar(i, e.target.value)} placeholder="Steam, link do perfil ou ID da GC"
                     aria-label={`Conta ${LETRAS[i]}`} autoComplete="off" spellCheck={false} maxLength={300} />
              {entradas.length > 2 && (
                <button type="button" className="botao-icone" aria-label={`Tirar conta ${LETRAS[i]}`}
                        onClick={() => setEntradas((x) => x.filter((_, j) => j !== i))}><X size={14} /></button>
              )}
            </label>
          ))}
        </div>
        <div className="comparar-acoes">
          <button type="button" className="botao" disabled={entradas.length >= MAX_CONTAS}
                  onClick={() => setEntradas((x) => [...x, ""])}><Plus size={14} aria-hidden="true" />Conta</button>
          <button type="submit" className="botao primario" disabled={Boolean(problema) || lendo}>
            {lendo ? <LoaderCircle size={15} className="girando" aria-hidden="true" /> : <GitCompareArrows size={15} aria-hidden="true" />}
            {lendo ? "Lendo..." : "Comparar"}
          </button>
          <span className="texto-3 pequeno">{problema}</span>
        </div>
      </form>
      {erro && <p className="faixa-erro" role="alert">{erro}</p>}
      {foto && anterior && <p className="texto-2 pequeno">Último caso aberto no app. Preencha as contas para comparar outras.</p>}
      {foto && foto.estado === "pronto" && <div className="detalhe caso-cheio"><VistaCaso foto={foto} faixas={faixas} voz={voz} /></div>}
      {foto && foto.estado === "erro" && <p className="faixa-erro">{foto.mensagem || "Não consegui ler as contas."}</p>}
    </div>
  );
}
