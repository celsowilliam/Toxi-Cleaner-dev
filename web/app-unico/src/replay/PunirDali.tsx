import { Motivos } from "../Motivos";
import { useMemo, useRef, useState } from "react";
import { useCliente } from "../contexto";
import { mensagemPunir, punir, type Catalogo } from "../punir/dados";
import { SelecaoMotivoBan, motivoBan } from "../punir/MotivoBan";
import { BotaoSimular, Simulacao, useAutomatico, useSimulacao } from "../punir/Simulacao";
import { NickEsperado } from "../punir/ConfirmarPunir";
import { useLeituraDaChave, type Jogador, type Vereditos } from "../reports/dados";

// Punir a partir da semana (E1): o pedido de toxicidade já preenchido com o que o report e o veredito dizem. O motivo e a
// punição nunca vêm escolhidos. É o mesmo rascunho e a mesma confirmação em dois passos da tela Punir.

export default function PunirDali({ jogador, vereditos }: { jogador: Jogador; vereditos: Vereditos }) {
  const cliente = useCliente();
  const [aberto, setAberto] = useState(false);
  const api = useMemo(() => (cliente ? punir(cliente) : null), [cliente]);
  if (!api || jogador.banido || !jogador.partidas.length) return null;
  return (
    <div>
      <button type="button" className="botao" aria-expanded={aberto} onClick={() => setAberto((a) => !a)}>Punir este jogador</button>
      {aberto && <Carrega api={api} jogador={jogador} vereditos={vereditos} />}
    </div>
  );
}

type Api = ReturnType<typeof punir>;
// `inteiro` (botões no topo do jogador, na página do Replay): vale o jogador todo, não uma partida
type Props = { api: Api; jogador: Jogador; vereditos: Vereditos; inteiro?: boolean; banir?: boolean; decisao?: string };

/** A punição que você escolheu ao finalizar ("Cartão 2", "Ban"): só vira o nível se existir na lista; "Nada" e "Alerta" não preenchem. */
function nivelDaDecisao(cat: Catalogo, decisao: string | undefined, banir: boolean): string {
  if (banir) return cat.nivel_ban;
  const n = /cart[aã]o\s*(\d)/i.exec(decisao ?? "")?.[1];
  return n && cat.niveis.some((x) => x.valor === n) ? n : "";
}

/** O jogador inteiro: todos que reportaram (só IDs) e, para consulta, o que os vereditos e rascunhos salvos dizem. */
function doJogador(jogador: Jogador, vereditos: Vereditos) {
  const meus = [...vereditos.vereditos, ...vereditos.rascunhos].filter((x) => x.id_gc === jogador.id_gc);
  const partida = meus.find((x) => jogador.partidas.some((p) => p.id === x.partida))?.partida ?? jogador.partidas[0].id;
  const ids = [...new Set(jogador.partidas.flatMap((p) => p.reports.map((x) => x.id_reporter)))].filter((i) => /^\d{4,8}$/.test(i));
  const unicos = (l: string[]) => [...new Set(l.map((x) => x.trim()).filter(Boolean))];
  // partidas com veredito de punição dele; sem nenhuma, todas
  const punidas = vereditos.vereditos.filter((x) => x.id_gc === jogador.id_gc && /cart|ban/i.test(x.decisao)).map((x) => x.partida);
  const lista = `(${[...new Set(punidas.length ? punidas : jogador.partidas.map((p) => p.id))].join(", ")})`;
  // as falas separadas por partida; sem partida conhecida, diz isso em vez de adivinhar
  const conhecida = (id: string) => jogador.partidas.some((p) => p.id === id);
  const falas = [...jogador.partidas.map((p) => [p.id, meus.filter((x) => x.partida === p.id)] as const),
    ["sem partida", meus.filter((x) => !conhecida(x.partida))] as const]
    .map(([id, l]) => [id, unicos(l.map((x) => x.texto)).join("\n")] as const).filter(([, t]) => t).map(([id, t]) => `${id}: ${t}`);
  const consulta = [unicos(meus.flatMap((x) => x.provas)).join("\n"), ...falas, lista, ids.join(", ")].filter(Boolean).join("\n\n");
  const um = [...new Map(jogador.partidas.flatMap((p) => p.reports.map((x) => [x.id_reporter, x.por] as const)))].filter(([i]) => ids.includes(i));
  const links = meus.flatMap((x) => x.provas).filter((x) => /^https?:\/\/\S+$/.test(x));
  const provaBan = links.find((x) => x.includes("drive.google")) ?? links[0] ?? "";
  return { partida, reporters: um as [string, string][], reportante: ids.join(", "), prova: ".report", descricao: "", descricaoCartao: ` ${lista}`, consulta, provaBan };
}

export function PunirOJogador(p: Omit<Props, "inteiro">) {
  return <Carrega {...p} inteiro />;
}

function Carrega(p: Props) {
  const lido = useLeituraDaChave(() => p.api.catalogo(), "catalogo", mensagemPunir);
  if (lido.carregando) return <p className="texto-3">Lendo as opções...</p>;
  if (lido.erro || !lido.dados) return <p className="faixa-erro" role="alert">{lido.erro ?? "Não consegui ler as opções."}</p>;
  return <Formulario {...p} cat={lido.dados} />;
}

/** O que já se sabe de uma partida: quem reportou, o link da prova e o texto (veredito antes do rascunho). */
function doReport(jogador: Jogador, vereditos: Vereditos, id: string) {
  const partida = jogador.partidas.find((x) => x.id === id);
  const meu = (x: { partida: string; id_gc: string }) => x.partida === id && x.id_gc === jogador.id_gc;
  const v = vereditos.vereditos.find(meu);
  const r = vereditos.rascunhos.find(meu);
  const reporters = [...new Map((partida?.reports ?? []).map((x) => [x.id_reporter, x.por])).entries()].filter(([i]) => /^\d+$/.test(i));
  return { reporters, reportante: reporters[0]?.[0] ?? "", prova: v?.provas[0] ?? r?.provas[0] ?? "", descricao: v?.texto || r?.texto || "" };
}

function Formulario({ api, jogador, vereditos, cat, inteiro, banir, decisao }: Props & { cat: Catalogo }) {
  const todo = inteiro ? doJogador(jogador, vereditos) : null;
  const inicio = todo?.partida ?? jogador.partidas[0].id;
  const [partida, setPartida] = useState(inicio);
  const [v, setV] = useState(() => ({ ...(todo ?? doReport(jogador, vereditos, inicio)), motivo: "",
    nivel: nivelDaDecisao(cat, decisao, !!banir), motivoBan: "", admin: cat.admin_id, umReportante: "", provaBan: todo?.provaBan ?? "", descricaoCartao: todo?.descricaoCartao ?? "" }));
  const sim = useSimulacao(api);
  const [consulta, setConsulta] = useState(todo?.consulta ?? "");
  const { estado, descartar } = sim;
  const mudar = (campo: "reportante" | "prova" | "descricao" | "motivo" | "nivel" | "motivoBan" | "admin" | "umReportante" | "provaBan" | "descricaoCartao", valor: string) => {
    descartar(); setV((x) => ({ ...x, [campo]: valor }));
  };
  const trocar = (id: string) => {            // outra partida: nada da anterior fica, nem o motivo nem a punição
    descartar(); setPartida(id);
    if (inteiro) return;                       // o pedido é do jogador inteiro: o que foi preenchido fica
    setV((x) => ({ ...x, ...doReport(jogador, vereditos, id), motivo: "", nivel: "", motivoBan: "" }));
  };
  const dados = todo ?? doReport(jogador, vereditos, partida);
  // só o ban leva motivo; sem escolha vale o padrão da toxicidade, e sem lista do app não se pede ban
  const bane = v.nivel === cat.nivel_ban;
  const ban = bane ? motivoBan(cat, "toxicidade", v.motivoBan) : "";
  // no report o ban leva UM denunciante, escolhido, e o link real da prova (não ".report")
  const umSo = !!inteiro && bane;
  const quem = umSo ? v.umReportante : v.reportante, prova = umSo ? v.provaBan : v.prova;
  // cartão pelo report: sem partida no site; os números das partidas vão no fim do texto
  const semPartida = !!inteiro && !bane;
  const escrito = semPartida ? v.descricaoCartao : v.descricao;
  const descricao = escrito.trim().replace(/\s*(\([\d, ]*\))$/, " $1").trim();
  const vazio = !descricao.replace(/\([\d, ]*\)$/, "").trim();
  const cursorNoComeco = useRef(false);
  const falta = !/^\d{1,12}$/.test(v.admin.trim()) ? "Falta o seu ID de admin."
    : !v.nivel || (!bane && !v.motivo) || !prova.trim() || !quem || vazio
      ? "Falta: a punição, o motivo, a prova, quem denunciou e o que aconteceu."
    : bane && !ban ? "Falta o motivo do banimento."
    : bane && !/^https?:\/\/\S+$/.test(prova.trim()) ? "No ban a prova é o link (https://) do que o jogador falou."
    : descricao.length > 1000 ? "O texto passa de 1000 caracteres: encurte."
    : "";
  useAutomatico(sim, falta ? null : { modalidade: "toxicidade", admin_id: v.admin.trim(), reportante: quem, partida: semPartida ? "" : partida, ...(semPartida ? { nota_limpa: true } : {}),
    motivo_id: bane ? "" : v.motivo, descricao, prova: prova.trim(), jogadores: [{ conta: jogador.id_gc, nivel: v.nivel }],
    ...(bane ? { motivo_ban: ban } : {}) });
  const form = (
    <form className="punir-campos detalhe" aria-label="Punir a partir da semana" onSubmit={(e) => e.preventDefault()}>
      <div className="punir-linha">
        {!semPartida && <label className="punir-campo"><span>Partida</span>
          <select className="campo mono" value={partida} onChange={(e) => trocar(e.target.value)}>
            {jogador.partidas.map((x) => <option key={x.id} value={x.id}>{x.id}</option>)}
          </select></label>}
        {!inteiro && <label className="punir-campo"><span>Quem denunciou</span>
          <select className="campo" value={v.reportante} onChange={(e) => mudar("reportante", e.target.value)}>
            {dados.reporters.map(([id, nome]) => <option key={id} value={id}>{nome} ({id})</option>)}
          </select></label>}
        <label className="punir-campo"><span>Punição</span>
          <select className="campo" value={v.nivel} onChange={(e) => mudar("nivel", e.target.value)}>
            <option value="">Escolha</option>
            {cat.niveis.map((n) => <option key={n.valor} value={n.valor}>{n.rotulo}</option>)}
            <option value={cat.nivel_ban}>Ban</option>
          </select></label>
        {!bane && <Motivos rotulo="Motivo" valor={v.motivo} opcoes={cat.motivos.map((x) => [x.valor, x.rotulo] as const)} aoMudar={(x) => mudar("motivo", x)} />}
      </div>
      {umSo && <label className="punir-campo"><span>Quem denunciou (um só)</span>
        <select className="campo" value={v.umReportante} onChange={(e) => mudar("umReportante", e.target.value)}>
          <option value="">Escolha</option>
          {dados.reporters.map(([id, nome]) => <option key={id} value={id}>{nome} ({id})</option>)}
        </select></label>}
      {inteiro && !bane && <label className="punir-campo"><span>Quem denunciou (IDs separados por vírgula)</span>
        <input className="campo mono" value={v.reportante} maxLength={600} autoComplete="off" onChange={(e) => mudar("reportante", e.target.value)} /></label>}
      {bane && <SelecaoMotivoBan cat={cat} valor={ban} aoMudar={(x) => mudar("motivoBan", x)} />}
      <label className="punir-campo"><span>Link da prova</span>
        <input className="campo" value={prova} maxLength={500} autoComplete="off" onChange={(e) => mudar(umSo ? "provaBan" : "prova", e.target.value)} /></label>
      <label className="punir-campo"><span>{inteiro ? "O que o jogador fez" : "O que o jogador disse ou fez"}</span>
        <textarea className="campo" rows={3} value={escrito} onChange={(e) => mudar(semPartida ? "descricaoCartao" : "descricao", e.target.value)}
          ref={(el) => { if (el && semPartida && !cursorNoComeco.current) { cursorNoComeco.current = true; el.focus(); el.setSelectionRange(0, 0); } }} /></label>
      <label className="punir-campo"><span>Seu ID de admin</span>
        <input className="campo mono" inputMode="numeric" value={v.admin} maxLength={12} onChange={(e) => mudar("admin", e.target.value)} /></label>
      <div className="caso-decidir"><BotaoSimular estado={estado} /></div>
      <Simulacao prender={sim.prender} estado={estado} falta={falta} />
    </form>
  );
  if (!inteiro) return form;
  return (
    <NickEsperado.Provider value={{ [jogador.id_gc]: jogador.nick }}>
      <div className="punir-report">
        {form}
        <textarea className="campo" aria-label="Rascunho de consulta (não é enviado)" title="Só para consulta: não é enviado"
                  value={consulta} onChange={(e) => setConsulta(e.target.value)} />
      </div>
    </NickEsperado.Provider>
  );
}
