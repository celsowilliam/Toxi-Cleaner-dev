import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { GitCompareArrows, LoaderCircle } from "lucide-react";
import { Bloco, Cabecalho, Itens } from "../formulario";
import { ErroApi, SemSessao } from "../api";
import { useCliente } from "../contexto";
import { Andamento, Resultados, type Extra } from "../ferramentas/TelaScanner";
import Caca from "./Caca";
import { MAX_LIMITE, emAndamento, mensagemScanner, scanner, useEstado, validar } from "../ferramentas/scanner";
import VistaCaso from "./VistaCaso";
import { MAX_CONTAS, smurf, type Conta, type FotoPar, type Voz } from "./dados";
import { carregarDepoisDaFicha, dormir, LIMITE_MS, type Faixas3 } from "./leitura";

// Comparar contas (junta o antigo Scanner): 1 a 6 contas, um campo e um botão. Primeiro a varredura (resumo, fichas e o
// que bate) e, com 2 ou mais, a leitura do par (par a par e punição). As duas usam o mesmo navegador: uma depois da outra.
// Ao abrir, mostra o último caso aberto no app. O que foi digitado fica só nesta tela (nada no localStorage).

const linhas = (texto: string) => texto.split("\n").map((l) => l.trim()).filter(Boolean);

/** O que está errado nas contas digitadas, ou "". */
export function problemaContas(texto: string): string {
  const cheias = linhas(texto);
  if (!cheias.length) return "Informe de 1 a 6 contas, uma por linha.";
  if (cheias.length > MAX_CONTAS) return "No máximo 6 contas.";
  if (new Set(cheias.map((x) => x.toLowerCase())).size !== cheias.length) return "Há conta repetida.";
  return "";
}

/** Da leitura do par, o que a ficha da varredura não tem. */
function extrasDa(foto: FotoPar | null): Extra[] {
  if (foto?.estado !== "pronto") return [];
  const todas = Object.values(foto.contas ?? {});
  const de = (campo: (c: Conta) => unknown) => (steam: string) => {
    const c = todas.find((x) => x.steam === steam);
    const v = c && campo(c);
    return v === undefined || v === null || v === "" ? "—" : String(v);
  };
  return [
    ["Level", de((c) => c.emac?.level)], ["Tipo", de((c) => c.emac?.tipo_conta)], ["Nome Steam", de((c) => c.emac?.nome_steam)],
    ["Último login", de((c) => c.emac?.ultimo_login)], ["Motivo do ban", de((c) => c.admin?.motivo_ban)],
    ["Não consegui ler", de((c) => (c.falhas ?? []).join(", "))], ["Lido às", de((c) => c.lido_em)],
  ];
}

export default function TelaComparar({ intervaloMs = 1000 }: { intervaloMs?: number }) {
  const cliente = useCliente();
  const api = useMemo(() => (cliente ? smurf(cliente) : null), [cliente]);
  const apiScan = useMemo(() => (cliente ? scanner(cliente) : null), [cliente]);
  const [texto, setTexto] = useState("");
  const [ligadas, setLigadas] = useState(false);
  const [limite, setLimite] = useState("10");
  const [invisivel, setInvisivel] = useState(true);
  const [vez, setVez] = useState(0);
  const [pedindo, setPedindo] = useState(false);
  const [aviso, setAviso] = useState("");
  const [varridas, setVarridas] = useState<string[]>([]);
  const aComparar = useRef<{ contas: string[]; geracao: number } | null>(null);
  const lido = useEstado(apiScan, vez);
  const varredura = lido?.dados;
  // sem saber o estado, nada de Comparar nem Limpar
  const livre = !!varredura && !emAndamento(varredura) && !pedindo;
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
      setErro(e instanceof SemSessao ? "A sessão terminou. Feche e abra o app de novo." : "Não consegui ler o caso já aberto.");
    });
    return () => { montada = false; };
  }, [api, intervaloMs]);

  const lerPar = async (cheias: string[], minha: number) => {
    if (!api) return;
    const atual = () => vivo.current && geracao.current === minha;
    setLendo(true);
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
      setErro(e instanceof SemSessao ? "A sessão terminou. Feche e abra o app de novo."
        : e instanceof ErroApi && e.status === 409 ? "Espere a leitura em andamento terminar."
        : e instanceof ErroApi && e.status === 400 ? "Confira as contas: alguma não foi reconhecida."
        : "Não consegui falar com o app.");
    }
  };

  // a varredura terminou: agora o navegador está livre para a leitura do par
  useEffect(() => {
    const p = aComparar.current;
    if (!p || !varredura || emAndamento(varredura) || varredura.estado === "parado") return;
    aComparar.current = null;
    if (varredura.estado === "pronto" && p.geracao === geracao.current) lerPar(p.contas, p.geracao);
  });

  const sozinha = linhas(texto).length === 1;
  const problema = problemaContas(texto);
  /** Um pedido, uma vez: nenhuma recusa é repetida. No 409 de varredura só o estado é lido de novo. */
  const pedir = async (acao: () => Promise<unknown>) => {
    setPedindo(true); setAviso("");
    try { await acao(); setVez((v) => v + 1); }
    catch (e) {
      aComparar.current = null;
      setAviso(mensagemScanner(e));
      if (e instanceof ErroApi && e.codigo === "varredura_em_andamento") setVez((v) => v + 1);
    } finally { setPedindo(false); }
  };
  const comparar = () => {
    if (!apiScan || !livre || lendo) return;
    if (problema) { setAviso(problema); return; }
    const n = sozinha && ligadas ? Number(limite.trim() || NaN) : sozinha ? 1 : 0;
    if (sozinha && ligadas && !(Number.isInteger(n) && n >= 1 && n <= MAX_LIMITE)) { setAviso(`O limite é um número de 1 a ${MAX_LIMITE}.`); return; }
    const p = validar(texto, String(n), invisivel);
    if (typeof p === "string") { setAviso(p); return; }
    const minha = ++geracao.current;
    setErro(""); setFoto(null); setAnterior(false); setFaixas({}); setVoz(null); setVarridas([]);
    pedir(async () => {
      await apiScan.iniciar(p);
      aComparar.current = p.entradas.length > 1 ? { contas: p.entradas, geracao: minha } : null;
    });
  };
  const limpar = () => {
    if (!apiScan || !livre) return;
    geracao.current++; aComparar.current = null;
    setErro(""); setFoto(null); setAnterior(false); setFaixas({}); setVoz(null); setVarridas([]); setLendo(false);
    pedir(() => apiScan.limpar());
  };
  const aoLer = useCallback((steams: string[]) => setVarridas(steams), []);
  const doCaso = (foto?.steams ?? []).filter(Boolean);
  // a letra só vale para as duas leituras com a mesma quantidade e a mesma Steam em cada posição: Punir vai por letra
  const mesmasContas = doCaso.length > 0 && doCaso.length === varridas.length && doCaso.every((x, i) => varridas[i] === x);
  if (!cliente) return <p className="aviso-tela">Sem conexão com o app.</p>;

  return (
    <div className="tela-hist tela-scanner tela-comparar">
      <form className="form-novo scanner-form" aria-label="Contas para comparar" onSubmit={(e) => { e.preventDefault(); comparar(); }}>
        <Cabecalho icone={GitCompareArrows} titulo="Comparar contas" sub="Cole as contas e veja o que elas têm em comum. Só leitura." />
        <div className="punir-colunas">
        <div className="passos">
        <Bloco titulo="Contas">
        <label className="scanner-entradas">Contas (uma por linha, de 1 a 6): Steam64, link do perfil da Steam (/profiles/…), ID da GC ou link da GC
          <textarea className="campo mono" rows={4} value={texto} onChange={(e) => setTexto(e.target.value)} spellCheck={false} autoComplete="off" />
        </label>
        </Bloco>
        <Bloco titulo="Opções">
        <div className="scanner-opcoes">
          <label className="marcar" title="Vale quando há uma conta só">
            <input type="checkbox" checked={sozinha && ligadas} disabled={!sozinha} onChange={(e) => setLigadas(e.target.checked)} />
            Buscar também contas ligadas no EMAC
          </label>
          {sozinha && ligadas && (
            <label>Limite (até {MAX_LIMITE})
              <input className="campo scanner-limite" inputMode="numeric" value={limite} onChange={(e) => setLimite(e.target.value)} />
            </label>
          )}
          <label className="marcar"><input type="checkbox" checked={invisivel} onChange={(e) => setInvisivel(e.target.checked)} />Navegador invisível</label>
        </div>
        </Bloco>
        </div>
        <aside className="punir-resumo" aria-label="Resumo">
          <Itens itens={[["Contas", !!texto.trim()]]} />
          <button type="submit" className="botao primario" disabled={!livre || lendo}>
            {lendo ? <LoaderCircle size={15} className="girando" aria-hidden="true" /> : <GitCompareArrows size={15} aria-hidden="true" />}
            {lendo ? "Lendo..." : "Comparar"}
          </button>
          <button type="button" className="botao" disabled={!livre} onClick={limpar}>Limpar</button>
        </aside>
        </div>
      </form>
      {aviso && <p className="aviso-fonte" role="status" aria-label="Aviso">{aviso}</p>}
      {lido?.erro && (
        <p className="faixa-erro" role="alert">Estado da varredura: {lido.erro}{" "}
          <button className="botao" onClick={() => setVez((v) => v + 1)}>Atualizar estado</button></p>
      )}
      {varredura && <Andamento e={varredura} />}
      {apiScan && varredura?.estado === "pronto" && <Caca key={vez} api={apiScan} aoLer={aoLer} />}
      {apiScan && varredura?.estado === "pronto" && (
        <details className="caca-completa"><summary>Comparação completa (voz, resumo, filtros e todas as fichas)</summary>
          <Resultados key={vez} api={apiScan} extras={extrasDa(foto)} aoLer={aoLer} />
        </details>
      )}
      {erro && <p className="faixa-erro" role="alert">{erro}</p>}
      {foto && anterior && <p className="texto-2 pequeno">Último caso aberto no app. Preencha as contas para comparar outras.</p>}
      {foto?.estado === "pronto" && varridas.length > 0 && !mesmasContas && (
        <p className="faixa-erro" role="alert">As letras da varredura acima não são as do caso abaixo. Para punir, confira as contas pelo caso.</p>
      )}
      {foto && foto.estado === "pronto" && <div className="detalhe caso-cheio"><VistaCaso foto={foto} faixas={faixas} voz={voz} semFicha={mesmasContas} /></div>}
      {foto && foto.estado === "erro" && <p className="faixa-erro">{foto.mensagem || "Não consegui ler as contas."}</p>}
    </div>
  );
}
