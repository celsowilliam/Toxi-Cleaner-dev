import { TextoLongo } from "../TextoLongo";
import type { ChangeEvent } from "react";
import { Ficha } from "../Ficha";
import { Motivos } from "../Motivos";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { ArrowDown, LoaderCircle, Plus, X } from "lucide-react";
import Tags from "./Tags";
import "./recibo.css";
import type { ClienteApi } from "../api";
import { useCliente } from "../contexto";
import { useNicks } from "./nicks";
import { useLeituraDaChave } from "../reports/dados";
import { mensagemPunir, punir, type Catalogo, type Modalidade } from "./dados";
import { DETALHE_BAN, SelecaoMotivoBan, motivoBan, type ModalidadeBan } from "./MotivoBan";
import { BotaoSimular, Simulacao, useAutomatico, useSimulacao } from "./Simulacao";
import Ultimos from "./Ultimos";
import { SEM_FANTASMA, useFantasma } from "../config/garga";

// Punir > Punição (D1, D2, F5): o formulário do Garga por modalidade, como no app antigo. Monta o pedido, mostra o que
// aconteceria e confirma em dois passos. O que foi digitado fica só nesta tela.

type PorAba = { aba?: string; aoAba?: (a: string) => void };

type Embutido = { inicial?: Record<string, string> };   // no report: só toxicidade, com denunciante, partida e prova

export default function TelaPunir({ aba, aoAba, inicial }: PorAba & Embutido) {
  const cliente = useCliente();
  const api = useMemo(() => (cliente ? punir(cliente) : null), [cliente]);
  if (!cliente || !api) return <p className="aviso-tela">Sem conexão com o app.</p>;
  const tela = <Carrega cliente={cliente} api={api} aba={aba} aoAba={aoAba} inicial={inicial} />;
  return inicial ? tela : <>{tela}<Ultimos cliente={cliente} /></>;
}

type Api = ReturnType<typeof punir>;

function Carrega({ cliente, api, aba, aoAba, inicial }: { cliente: ClienteApi; api: Api } & PorAba & Embutido) {
  const lido = useLeituraDaChave(() => api.catalogo(), "catalogo", mensagemPunir);
  if (lido.carregando) return <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo as opções...</p>;
  if (lido.erro || !lido.dados) return <p className="faixa-erro" role="alert">{lido.erro ?? "Não consegui ler as opções."}</p>;
  return <Punicao cliente={cliente} api={api} cat={lido.dados} aba={aba} aoAba={aoAba} inicial={inicial} />;
}

const GRUPOS: [string, string[]][] = [
  ["Smurf", ["smurf", "smurf_sem_punicao", "inversao"]], ["Compartilhamento", ["compartilhamento"]],
  ["Toxicidade", ["toxicidade"]], ["Alerta", ["alerta"]],
];

const TITULOS: Record<string, string> = { Smurf: "Punir smurf", Compartilhamento: "Punir compartilhamento", Toxicidade: "Punir toxicidade", Alerta: "Enviar alerta" };
const MODOS: Record<string, string> = { smurf: "Punir principal", smurf_sem_punicao: "Só observação", inversao: "Inverter" };

function Punicao({ cliente, api, cat, aba, aoAba, inicial }: { cliente: ClienteApi; api: Api; cat: Catalogo } & PorAba & Embutido) {
  const modalidades = GRUPOS.flatMap(([, ids]) => ids).map((i) => cat.modalidades.find((m) => m.id === i)).filter((m): m is Modalidade => !!m);
  const grupos = GRUPOS.filter(([, ids]) => ids.some((i) => modalidades.some((m) => m.id === i)));
  const daAba = (a?: string) => GRUPOS.find(([nome]) => nome.toLowerCase() === a)?.[1].find((i) => modalidades.some((m) => m.id === i));
  const [id, setId] = useState(daAba(aba) ?? modalidades[0]?.id ?? "");
  useEffect(() => { const novo = daAba(aba); if (novo) setId((atual) => (GRUPOS.find(([, ids]) => ids.includes(atual))?.[1].includes(novo) ? atual : novo)); }, [aba]);   // eslint-disable-line react-hooks/exhaustive-deps
  const [admin, setAdmin] = useState(cat.admin_id);
  const fantasma = useFantasma(cliente);
  const invisivel = fantasma.invisivel;
  const atual = modalidades.find((m) => m.id === id);
  const grupo = grupos.find(([, ids]) => ids.includes(id));

  if (!atual || !grupo) return <p className="faixa-erro" role="alert">O app não mandou nenhuma modalidade conhecida.</p>;
  return (
    <div className={inicial ? "tela-punir rec embutido" : "tela-punir rec"}>
      <div className="rec-topo">
        <h3>{TITULOS[grupo[0]]}</h3>
        {/* no report só Toxicidade e Alerta: o jogador extra pode receber só um alerta, sem cartão */}
        {(!inicial || grupos.some(([nome]) => nome === "Alerta")) && <div className="rec-abas" role="tablist" aria-label="Tipo de punição">
          {grupos.filter(([nome]) => !inicial || nome === "Toxicidade" || nome === "Alerta").map(([nome, ids]) => (
            <button key={nome} type="button" role="tab" aria-selected={nome === grupo[0]}
                    onClick={() => { setId(ids.find((i) => modalidades.some((m) => m.id === i))!); aoAba?.(nome.toLowerCase()); }}>{nome}</button>
          ))}
        </div>}
        {grupo[1].length > 1 && (
          <div className="rec-seg" role="radiogroup" aria-label="O que fazer">
            {modalidades.filter((m) => grupo[1].includes(m.id)).map((m) => (
              <label key={m.id} title={m.nome}><input type="radio" name="modalidade" aria-label={m.nome} checked={m.id === id} onChange={() => setId(m.id)} /><span aria-hidden="true">{MODOS[m.id] ?? m.nome}</span></label>
            ))}
          </div>
        )}
        <Ajuda key={grupo[0]}>
          {modalidades.filter((m) => grupo[1].includes(m.id)).map((m) => <p key={m.id}><b>{m.nome}:</b> {m.explicacao}</p>)}
          {grupo[0] !== "Compartilhamento" && grupo[0] !== "Alerta" && <p>{DETALHE_BAN}</p>}
          <p>As contas são conferidas no site antes de o botão ligar. Um clique no botão aplica.</p>
        </Ajuda>
      </div>
      <section aria-label={atual.nome}>
        {/* key: cada modalidade começa em branco, nada passa de uma para a outra; o alerta não leva denunciante, partida nem prova */}
        <Formulario key={id} api={api} cat={cat} modalidade={id} admin={admin} invisivel={invisivel} inicial={grupo[0] === "Alerta" ? undefined : inicial}>
          {(mudou) => (
            <div className="punir-linha">
              <Campo rotulo="Seu ID de admin"><input className="campo mono" inputMode="numeric" value={admin} maxLength={12}
                                                     onChange={(e) => { mudou(); setAdmin(e.target.value); }} /></Campo>
              <label className="marcar"><input type="checkbox" checked={invisivel} onChange={(e) => { mudou(); fantasma.mudar(e.target.checked); }} />Navegador escondido</label>
              {fantasma.erro && <span className="texto-3 pequeno">{SEM_FANTASMA}</span>}
            </div>
          )}
        </Formulario>
      </section>
    </div>
  );
}

function Ajuda({ children }: { children: ReactNode }) {
  return (
    <details className="ajuda">
      <summary aria-label="Explicação" title="Explicação">?</summary>
      <div className="texto-2 pequeno">{children}</div>
    </details>
  );
}

function Campo({ rotulo, children }: { rotulo: string; children: ReactNode }) {
  return <label className="punir-campo"><span>{rotulo}</span>{children}</label>;
}

// link de perfil vira o ID: o endereço inteiro quebrava o resumo
const curta = (quem: string) => /(?:player|view)\/(\d+)/.exec(quem)?.[1] ?? quem;
const curto = (valor: string, rotulo: string) => (/^[1-5]$/.test(valor) ? `C${valor}` : rotulo);
const duracao = (valor: string, rotulo: string) => (/^[1-5]$/.test(valor) ? /\((.*)\)/.exec(rotulo)?.[1] ?? "" : "permanente");

/** A punição em botões (C1..C5, Ban): um clique, sem abrir lista. O texto inteiro fica no title e no leitor de tela. */
function Botoes({ rotulo, nome, valor, opcoes, aoMudar }: {
  rotulo: string; nome: string; valor: string; opcoes: { valor: string; rotulo: string }[]; aoMudar: (v: string) => void;
}) {
  return (
    <div className="punir-botoes grandes" role="radiogroup" aria-label={rotulo}>
      {opcoes.map((o) => (
        <label key={o.valor} title={o.rotulo} className={/^[1-5]$/.test(o.valor) ? undefined : "ban"}>
          <input type="radio" name={nome} value={o.valor} aria-label={o.rotulo} checked={valor === o.valor} onChange={() => aoMudar(o.valor)} />
          <span aria-hidden="true">{curto(o.valor, o.rotulo)}<small>{duracao(o.valor, o.rotulo)}</small></span>
        </label>
      ))}
    </div>
  );
}

type Jogador = { conta: string; nivel: string };
type Valores = Record<string, string>;

function Formulario({ api, cat, modalidade: m, admin, invisivel, inicial, children }: {
  api: Api; cat: Catalogo; modalidade: string; admin: string; invisivel: boolean; inicial?: Valores; children: (mudou: () => void) => ReactNode;
}) {
  const [v, setV] = useState<Valores>({ ...inicial, nivel: cat.nivel_padrao });
  const [inativa, setInativa] = useState(false);
  const [aberto, setAberto] = useState(0);     // com 2+ jogadores, a ficha à vista
  const [jogadores, setJogadores] = useState<Jogador[]>([{ conta: "", nivel: "" }]);    // a punição nunca vem escolhida
  const sim = useSimulacao(api);
  const { estado, descartar } = sim;
  const cliente = useCliente();
  const nicks = useNicks(m === "toxicidade" ? cliente : null, jogadores.map((j) => j.conta));
  useEffect(() => { descartar(); }, [invisivel]);   // eslint-disable-line react-hooks/exhaustive-deps
  const mudar = (campo: string, valor: string) => { descartar(); setV((x) => ({ ...x, [campo]: valor })); };
  const jogador = (i: number, campo: keyof Jogador, valor: string) => {
    descartar(); setJogadores((x) => x.map((j, k) => (k === i ? { ...j, [campo]: valor } : j)));
  };
  const val = (c: string) => v[c] ?? "";
  const t = (c: string) => val(c).trim();
  const texto = (rotulo: string, c: string, dica: string, max = 600) => (
    <Campo rotulo={rotulo}><input className="campo" value={val(c)} placeholder={dica} maxLength={max} autoComplete="off" onChange={(e) => mudar(c, e.target.value)} /></Campo>
  );
  const area = (rotulo: string, c: string, dica: string, max: number, Caixa: "textarea" | typeof TextoLongo = TextoLongo) => (
    <Campo rotulo={rotulo}><Caixa className="campo" rows={2} value={val(c)} placeholder={dica} maxLength={max} onChange={(e: ChangeEvent<HTMLTextAreaElement>) => mudar(c, e.target.value)} /></Campo>
  );
  const nivel = (
    <div className="punir-campo curto"><span>Nível da punição</span>
      <Botoes rotulo="Nível da punição" nome="nivel" valor={val("nivel")} opcoes={cat.niveis} aoMudar={(x) => mudar("nivel", x)} />
    </div>
  );
  // modalidades que banem; na toxicidade, só com algum jogador em Ban
  const bane = m === "smurf" || m === "smurf_sem_punicao" || m === "inversao"
    || (m === "toxicidade" && jogadores.some((j) => j.nivel === cat.nivel_ban));
  const ban = bane ? motivoBan(cat, m as ModalidadeBan, val("motivo_ban")) : "";
  const doBan = bane ? { motivo_ban: ban } : {};
  const soBan = m === "toxicidade" && jogadores.every((j) => j.nivel === cat.nivel_ban);
  const doSmurf = m === "smurf" || m === "smurf_sem_punicao" || m === "inversao";
  const selecaoBan = bane && <SelecaoMotivoBan cat={cat} valor={ban} aoMudar={(v) => mudar("motivo_ban", v)} semDetalhe />;
  const [semAdmin] = useState(() => !/^\d{1,12}$/.test(admin.trim()));     // sem o ID, o recolhido já vem aberto
  const cartao = cat.niveis.find((n) => n.valor === (m === "compartilhamento" ? val("nivel") : cat.nivel_padrao))?.rotulo ?? "";
  // o risco fica à vista, sem abrir nada
  const quantos = (n: number) => `${n} ${n === 1 ? "jogador" : "jogadores"}`;
  const banidos = jogadores.filter((j) => j.nivel === cat.nivel_ban).length;
  const cartoes = jogadores.filter((j) => j.nivel && j.nivel !== cat.nivel_ban).length;
  const risco = doSmurf ? [
    m === "inversao" ? "A conta punida hoje será DESBANIDA e as outras levam ban permanente." : "As smurfs levam ban permanente.",
    m === "smurf_sem_punicao" ? "A principal só recebe observação."
      : inativa ? "Principal marcada como inativa: vira alerta (cartão 1 sem tirar reputação)."
      : `A ${m === "inversao" ? "desbanida" : "principal"} recebe cartão: ${cartao}.`,
  ].join(" ")
    : m === "compartilhamento" ? `Cada conta recebe cartão: ${cartao}.`
    : m === "toxicidade" ? [banidos ? `${quantos(banidos)} com ban permanente.` : "", cartoes ? `${quantos(cartoes)} com cartão.` : ""].filter(Boolean).join(" ")
      || "Escolha a punição de cada jogador."
    : "A mensagem é enviada a cada conta e não dá para desfazer. Sem punição.";
  const principalInativa = (
    <label className="marcar"><input type="checkbox" checked={inativa} onChange={(e) => { descartar(); setInativa(e.target.checked); }} />Principal inativa há mais de 1 mês (vira alerta: cartão 1 sem tirar reputação)</label>
  );
  const padrao = cat.alertas.find((a) => a.chave === val("alerta"));
  const assunto = v.assunto ?? padrao?.assunto ?? "";
  const mensagem = v.texto ?? padrao?.texto ?? "";

  // o corpo leva só os campos da modalidade; quem valida é o app
  const comLink = (c: string) => [t("link"), t(c)].filter(Boolean).join("\n");
  const corpo = (): Record<string, unknown> => {
    const base = { modalidade: m, admin_id: admin.trim(), ...(invisivel ? { invisivel: true } : {}) };
    switch (m) {
      case "smurf": return { ...base, principal: t("principal"), smurfs: t("smurfs"), obs_principal: t("obs_principal"),
        obs_smurfs: "", nivel: cat.nivel_padrao, principal_inativa: inativa, ...doBan };
      case "smurf_sem_punicao": return { ...base, principal: t("principal"), smurfs: t("smurfs"), obs_principal: t("obs_principal"),
        obs_smurfs: "", ...doBan };
      case "inversao": return { ...base, conta_atual: t("conta_atual"), contas_novas: t("contas_novas"), observacao: comLink("observacao"),
        nivel: cat.nivel_padrao, principal_inativa: inativa, ...doBan };
      case "compartilhamento": return { ...base, contas: t("contas"), observacao: comLink("observacao"), nivel: val("nivel") };
      case "toxicidade": return { ...base, reportante: t("reportante"), partida: t("partida"), motivo_id: soBan ? "" : val("motivo_id"),
        descricao: t("descricao"), prova: t("prova"), jogadores: jogadores.map((j) => ({ conta: j.conta.trim(), nivel: j.nivel })), ...doBan };
      default: {
        // mensagem igual à padrão vai vazia (o app usa a dele); editada vai com os dois campos
        const igual = !!padrao && assunto === padrao.assunto && mensagem === padrao.texto;
        return { ...base, alerta: val("alerta"), assunto: igual ? "" : assunto.trim(), texto: igual ? "" : mensagem.trim(), contas: t("contas") };
      }
    }
  };

  const falta = !/^\d{1,12}$/.test(admin.trim()) ? "Falta o seu ID de admin."
    : (m === "smurf" || m === "smurf_sem_punicao") && (!t("principal") || !t("smurfs")) ? "Falta a conta principal e pelo menos uma smurf."
    : m === "inversao" && (!t("conta_atual") || !t("contas_novas")) ? "Falta a conta punida hoje e a outra conta."
    : m === "compartilhamento" && !t("contas") ? "Falta pelo menos uma conta."
    : m === "toxicidade" && (jogadores.some((j) => !j.conta.trim() || !j.nivel) || (!soBan && !val("motivo_id")) || !t("prova") || !t("reportante") || !t("descricao"))
      ? "Falta: cada jogador com a punição, o motivo, a prova, quem denunciou e o que aconteceu."
    : m === "alerta" && (!val("alerta") || !t("contas") || !assunto.trim() || !mensagem.trim()) ? "Falta o tipo de alerta, a mensagem e pelo menos uma conta."
    : bane && !ban ? "Falta o motivo do banimento."
    : "";
  useAutomatico(sim, falta ? null : corpo());
  // o recibo: o destino de cada conta digitada (a conferência com o site vem na confirmação)
  const lista = (c: string) => val(c).split(/[\s,;]+/).filter(Boolean);
  const doCartao = `Cartão ${cartao}`;
  const destino = m === "smurf_sem_punicao" ? "Só observação"
    : m === "inversao" ? `Desbanida + ${inativa ? "alerta" : "cartão"}` : inativa ? "Alerta" : doCartao;
  const nivelDe = (n: string) => (n === cat.nivel_ban ? "Ban permanente" : n ? `Cartão ${cat.niveis.find((x) => x.valor === n)?.rotulo ?? n}` : "Sem punição escolhida");
  type Linha = [string, string, boolean];
  const banir = (c: string): Linha[] => lista(c).map((x) => [x, "Ban permanente", true]);
  const linhas: Linha[] = m === "inversao" ? [...lista("conta_atual").map((x): Linha => [x, destino, false]), ...banir("contas_novas")]
    : doSmurf ? [...lista("principal").map((x): Linha => [x, destino, false]), ...banir("smurfs")]
    : m === "compartilhamento" ? lista("contas").map((x) => [x, nivelDe(val("nivel")), false])
    : m === "alerta" ? lista("contas").map((x) => [x, "Alerta", false])
    : jogadores.filter((j) => j.conta.trim()).map((j) => [j.conta.trim(), nivelDe(j.nivel), j.nivel === cat.nivel_ban]);
  const conta = "ID, Steam64 ou link do perfil";
  const varias = "Cole os IDs ou links";
  const papel = (titulo: string, selo?: string) => <h4 className="rec-papel"><i aria-hidden="true" /><span>{titulo}</span>{selo && <em>{selo}</em>}</h4>;
  const tags = (rotulo: string, c: string) => <Tags rotulo={rotulo} dica={varias} inicial={inicial?.[c]} aoMudar={(x) => mudar(c, x)} />;
  const liga = <div className="rec-liga" aria-hidden="true"><ArrowDown size={20} /></div>;
  const quantas = (c: string) => (lista(c).length ? ` (${lista(c).length})` : "");
  const linkDaProva = texto("Link da prova", "link", "Cole o link", 500);

  return (
    <form className="rec-form" aria-label="Pedido de punição" onSubmit={(e) => e.preventDefault()}>
      <div className="rec-esq">
        {(m === "smurf" || m === "smurf_sem_punicao") && <>
          <section className="rec-conta">{papel("Conta principal", destino)}
            <input className="campo" aria-label={m === "smurf" ? "Conta principal (recebe o cartão)" : "Conta principal (só observação)"} value={val("principal")} placeholder={conta} maxLength={600} autoComplete="off" onChange={(e) => mudar("principal", e.target.value)} />
          </section>
          {liga}
          <section className="rec-conta verm">{papel(`Smurfs${quantas("smurfs")}`, "Ban permanente")}{tags("Smurfs (serão banidas)", "smurfs")}</section>
        </>}
        {m === "inversao" && <>
          <section className="rec-conta">{papel("Conta punida hoje", destino)}
            <input className="campo" aria-label="Conta punida hoje (será desbanida e recebe o cartão)" value={val("conta_atual")} placeholder={conta} maxLength={600} autoComplete="off" onChange={(e) => mudar("conta_atual", e.target.value)} />
          </section>
          {liga}
          <section className="rec-conta verm">{papel(`Contas a banir${quantas("contas_novas")}`, "Ban permanente")}{tags("Contas que serão banidas como smurf", "contas_novas")}</section>
        </>}
        {m === "compartilhamento" && <section className="rec-conta">{papel(`Contas que compartilharam${quantas("contas")}`, doCartao)}
          {tags("Contas que compartilharam", "contas")}{nivel}
        </section>}
        {m === "alerta" && <section className="rec-conta">{papel(`Jogadores que recebem${quantas("contas")}`, padrao?.nome)}{tags("Jogadores que recebem", "contas")}</section>}
        {m === "toxicidade" && <section className="rec-conta verm">{papel("Jogadores e punição")}
          <fieldset className="punir-jogadores">
            <legend className="so-leitor">Jogadores e punição</legend>
            {jogadores.map((j, i) => (
              <div key={i} className="punir-jogador">
                <Ficha so={jogadores.length === 1} aberta={aberto === i} nome={`Jogador ${i + 1}`} id={j.conta.trim()}
                       completa={!!j.conta.trim() && !!j.nivel} aoAbrir={() => setAberto(i)}
                       acao={<button type="button" className="botao-icone" aria-label={`Tirar jogador ${i + 1}`}
                           onClick={() => { descartar(); setJogadores((x) => x.filter((_, k) => k !== i)); setAberto((a) => Math.max(0, a > i || a === jogadores.length - 1 ? a - 1 : a)); }}><X size={14} /></button>}>
                <div className="punir-linha">
                  <input className="campo" value={j.conta} placeholder="ID ou link do jogador" aria-label={`Jogador ${i + 1}`} maxLength={600}
                         onChange={(e) => jogador(i, "conta", e.target.value)} />
                  {nicks.de(j.conta).id && <b>{nicks.de(j.conta).nick || "sem nick"}</b>}
                </div>
                <Botoes rotulo={`Punição do jogador ${i + 1}`} nome={`punicao-${i}`} valor={j.nivel} aoMudar={(x) => jogador(i, "nivel", x)}
                        opcoes={[...cat.niveis, { valor: cat.nivel_ban, rotulo: "Ban" }]} />
                </Ficha>
              </div>
            ))}
            <div><button type="button" className="botao-link" disabled={jogadores.length >= cat.max_contas}
                         onClick={() => { descartar(); setAberto(jogadores.length); setJogadores((x) => [...x, { conta: "", nivel: "" }]); }}><Plus size={14} aria-hidden="true" />Adicionar jogador</button></div>
          </fieldset>
        </section>}

        <div className="rec-dados">
          {doSmurf && <>
            <div>{selecaoBan}</div>
            {/* ban de smurf grava só "Conta principal: <URL>": sem prova nem observação */}
            {m === "inversao" && <>{linkDaProva}<div className="toda">{area("Observação", "observacao", "O que você viu", 900)}</div></>}
          </>}
          {m === "compartilhamento" && <>
            <div className="toda">{linkDaProva}</div>
            <div className="toda">{area("Observação", "observacao", "O que você viu", 900)}</div>
          </>}
          {m === "toxicidade" && <>
            {!soBan && <Motivos rotulo="Motivo da punição" valor={val("motivo_id")} opcoes={cat.motivos.map((x) => [x.valor, x.rotulo] as const)} aoMudar={(v) => mudar("motivo_id", v)} />}
            {selecaoBan}
            {texto("Quem denunciou", "reportante", conta)}
            {texto(jogadores.some((j) => j.nivel === cat.nivel_ban) ? "Partida" : "Partida (opcional)", "partida", "ID ou link da partida")}
            <div className="toda">{texto("Link da prova", "prova", "Cole o link da prova", 500)}</div>
            <div className="toda">{area("O que o jogador disse ou fez", "descricao", "O que aconteceu na partida", 1000)}</div>
          </>}
          {m === "alerta" && <div className="toda">
            <Motivos rotulo="Tipo de alerta" vazio="Selecione o alerta" valor={val("alerta")} opcoes={cat.alertas.map((a) => [a.chave, a.nome] as const)}
                     aoMudar={(x) => { descartar(); setV((o) => ({ contas: o.contas, alerta: x })); }} />
          </div>}
          {m === "alerta" && padrao && <>
            <div className="toda"><Campo rotulo="Assunto"><input className="campo" value={assunto} maxLength={200} onChange={(e) => mudar("assunto", e.target.value)} /></Campo></div>
            <div className="toda"><Campo rotulo="Texto da mensagem"><TextoLongo className="campo" rows={5} value={mensagem} maxLength={4000} onChange={(e) => mudar("texto", e.target.value)} /></Campo></div>
          </>}
        </div>
      </div>
      <aside className="rec-recibo" aria-label="Resumo">
        <h4>O que vai acontecer</h4>
        <ul className="rec-linhas">
          {linhas.map(([quem, o, ban], i) => <li key={`${i}-${quem}`} className={ban ? "ban" : undefined} title={quem}>{curta(quem)}<span>{o}</span></li>)}
          {!linhas.length && <li className="vazio">Preencha as contas.</li>}
        </ul>
        <p className="semana-aviso">{risco}</p>
        <p className="texto-2 pequeno">{falta || (!estado.r ? "Aguarde a conferência das contas." : "")}</p>
        <BotaoSimular alerta={m === "alerta"} estado={estado} />
        <Simulacao prender={sim.prender} estado={estado} />
        <details className="punir-opcional" open={semAdmin}>
          <summary>Opcional</summary>
          <div className="punir-campos">
            {(m === "smurf" || m === "smurf_sem_punicao") && area("Observação da principal", "obs_principal", "Opcional", 1000, "textarea")}
            {(m === "smurf" || m === "inversao") && principalInativa}
            {children(descartar)}
          </div>
        </details>
      </aside>
    </form>
  );
}
