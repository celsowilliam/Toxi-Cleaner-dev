import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Gavel, LoaderCircle, Mail, Plus, TriangleAlert, Users, UserX, X, type LucideIcon } from "lucide-react";
import { Bloco, Cabecalho, Itens } from "../formulario";
import type { ClienteApi } from "../api";
import { useCliente } from "../contexto";
import { useLeituraDaChave } from "../reports/dados";
import { mensagemPunir, punir, type Catalogo, type Modalidade } from "./dados";
import { DETALHE_BAN, SelecaoMotivoBan, motivoBan, type ModalidadeBan } from "./MotivoBan";
import { BotaoSimular, Simulacao, useSimulacao } from "./Simulacao";
import { SEM_FANTASMA, useFantasma } from "../config/garga";

// Punir > Punição (D1, D2, F5): o formulário do Garga por modalidade, como no app antigo. Monta o pedido, mostra o que
// aconteceria e confirma em dois passos. O que foi digitado fica só nesta tela.

type PorAba = { aba?: string; aoAba?: (a: string) => void };

type Embutido = { inicial?: Record<string, string> };   // no report: só toxicidade, com denunciante, partida e prova

export default function TelaPunir({ aba, aoAba, inicial }: PorAba & Embutido) {
  const cliente = useCliente();
  const api = useMemo(() => (cliente ? punir(cliente) : null), [cliente]);
  if (!cliente || !api) return <p className="aviso-tela">Sem conexão com o app.</p>;
  return <Carrega cliente={cliente} api={api} aba={aba} aoAba={aoAba} inicial={inicial} />;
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

const CABECALHO: Record<string, [LucideIcon, string, string]> = {
  Smurf: [UserX, "Punir smurf", "Escolha as contas, o motivo do banimento e a observação."],
  Compartilhamento: [Users, "Punir compartilhamento", "Escolha as contas, o nível e a observação."],
  Toxicidade: [TriangleAlert, "Punir toxicidade", "Escolha quem, o motivo e anexe a prova."],
  Alerta: [Mail, "Enviar alerta", "Escolha quem recebe e a mensagem. Não é punição."],
};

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
    <div className="tela-hist tela-punir">
      {!inicial && <div className="abas filtros" role="tablist" aria-label="Tipo de punição">
        {grupos.map(([nome, ids]) => (
          <button key={nome} type="button" role="tab" aria-selected={nome === grupo[0]} className={nome === grupo[0] ? "aba atual" : "aba"}
                  onClick={() => { setId(ids.find((i) => modalidades.some((m) => m.id === i))!); aoAba?.(nome.toLowerCase()); }}>{nome}</button>
        ))}
      </div>}
      <section className="punir-form form-novo" aria-label={atual.nome}>
        <Cabecalho icone={CABECALHO[grupo[0]]?.[0] ?? Gavel} titulo={CABECALHO[grupo[0]]?.[1] ?? atual.nome} sub={CABECALHO[grupo[0]]?.[2] ?? ""}>
          <Ajuda key={grupo[0]}>
            {modalidades.filter((m) => grupo[1].includes(m.id)).map((m) => <p key={m.id}><b>{m.nome}:</b> {m.explicacao}</p>)}
            {grupo[0] !== "Compartilhamento" && grupo[0] !== "Alerta" && <p>{DETALHE_BAN}</p>}
            <p>O botão só mostra o resumo, com as contas conferidas no site. Nada é feito sem a confirmação.</p>
          </Ajuda>
        </Cabecalho>
        {grupo[1].length > 1 && (
          <div className="punir-modalidades emlinha" role="radiogroup" aria-label="O que fazer">
            {modalidades.filter((m) => grupo[1].includes(m.id)).map((m) => (
              <label key={m.id} className="marcar"><input type="radio" name="modalidade" checked={m.id === id} onChange={() => setId(m.id)} /><b>{m.nome}</b></label>
            ))}
          </div>
        )}
        {/* key: cada modalidade começa em branco, nada passa de uma para a outra */}
        <Formulario key={id} api={api} cat={cat} modalidade={id} admin={admin} invisivel={invisivel} inicial={inicial}>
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
  const [jogadores, setJogadores] = useState<Jogador[]>([{ conta: "", nivel: "" }]);    // a punição nunca vem escolhida
  const { estado, descartar, simular } = useSimulacao(api);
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
  const area = (rotulo: string, c: string, dica: string, max: number) => (
    <Campo rotulo={rotulo}><textarea className="campo" rows={2} value={val(c)} placeholder={dica} maxLength={max} onChange={(e) => mudar(c, e.target.value)} /></Campo>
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
  const corpo = (): Record<string, unknown> => {
    const base = { modalidade: m, admin_id: admin.trim(), ...(invisivel ? { invisivel: true } : {}) };
    switch (m) {
      case "smurf": return { ...base, principal: t("principal"), smurfs: t("smurfs"), obs_principal: t("obs_principal"),
        obs_smurfs: t("obs_smurfs"), nivel: cat.nivel_padrao, principal_inativa: inativa, ...doBan };
      case "smurf_sem_punicao": return { ...base, principal: t("principal"), smurfs: t("smurfs"), obs_principal: t("obs_principal"),
        obs_smurfs: t("obs_smurfs"), ...doBan };
      case "inversao": return { ...base, conta_atual: t("conta_atual"), contas_novas: t("contas_novas"), observacao: t("observacao"),
        nivel: cat.nivel_padrao, principal_inativa: inativa, ...doBan };
      case "compartilhamento": return { ...base, contas: t("contas"), observacao: t("observacao"), nivel: val("nivel") };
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
  // o resumo fixo: o nível em destaque e o que já foi preenchido
  const escolhidos = m === "toxicidade" ? [...new Set(jogadores.map((j) => j.nivel).filter(Boolean))]
    : m === "compartilhamento" ? [val("nivel")] : doSmurf ? [cat.nivel_ban] : [];
  const rotuloDe = (n: string) => (n === cat.nivel_ban ? "Ban" : cat.niveis.find((x) => x.valor === n)?.rotulo ?? n);
  const [grande, detalhe] = m === "alerta" ? ["Alerta", padrao?.nome ?? "Nenhum tipo escolhido"]
    : escolhidos.length === 1 ? [curto(escolhidos[0], rotuloDe(escolhidos[0])), duracao(escolhidos[0], rotuloDe(escolhidos[0]))]
    : escolhidos.length ? ["Várias", "um nível por jogador"] : ["—", "Nenhum nível marcado"];
  const admin_ok: [string, boolean] = ["Seu ID de admin", /^\d{1,12}$/.test(admin.trim())];
  const doMotivoBan: [string, boolean][] = bane ? [["Motivo do banimento", !!ban]] : [];
  const itens: [string, boolean][] = m === "toxicidade" ? [
    ["Jogador", jogadores.every((j) => !!j.conta.trim())], ["Punição", jogadores.every((j) => !!j.nivel)],
    ...(soBan ? [] : [["Motivo", !!val("motivo_id")] as [string, boolean]]), ...doMotivoBan,
    ["Quem denunciou", !!t("reportante")], ["Prova", !!t("prova")], ["O que aconteceu", !!t("descricao")],
  ] : m === "compartilhamento" ? [["Contas", !!t("contas")]]
    : m === "alerta" ? [["Contas", !!t("contas")], ["Tipo de alerta", !!val("alerta")], ["Mensagem", !!(assunto.trim() && mensagem.trim())]]
    : m === "inversao" ? [["Conta punida hoje", !!t("conta_atual")], ["Contas a banir", !!t("contas_novas")], ...doMotivoBan]
    : [["Conta principal", !!t("principal")], ["Smurfs", !!t("smurfs")], ...doMotivoBan];
  const opcional = (extra?: ReactNode) => (
    <details className="punir-opcional" open={semAdmin}>
      <summary>Opcional</summary>
      <div className="punir-campos">{extra}{children(descartar)}</div>
    </details>
  );
  const conta = "ID, Steam64 ou link do perfil";
  const varias = "Um ID ou link por linha";

  return (
    <form className="punir-colunas" aria-label="Pedido de punição" onSubmit={(e) => { e.preventDefault(); if (!falta) simular(corpo()); }}>
      <div className="punir-campos passos">
      {(m === "smurf" || m === "smurf_sem_punicao") && <Bloco titulo="Quem">
        {texto(m === "smurf" ? "Conta principal (recebe o cartão)" : "Conta principal (só observação)", "principal", conta)}
        {area("Smurfs (serão banidas)", "smurfs", varias, 600)}
      </Bloco>}
      {m === "inversao" && <Bloco titulo="Quem">
        {texto("Conta punida hoje (será desbanida e recebe o cartão)", "conta_atual", conta)}
        {area("Contas que serão banidas como smurf", "contas_novas", varias, 600)}
      </Bloco>}
      {doSmurf && <>
        <Bloco titulo="O quê"><div className="punir-linha">{selecaoBan}</div></Bloco>
        <Bloco titulo="Prova">
          {m === "inversao" ? area("Observação", "observacao", "Link da prova ou o que você viu", 1000)
            : area("Observação das smurfs", "obs_smurfs", "Link da prova ou o que você viu", 1000)}
        </Bloco>
        {opcional(<>
          {m !== "inversao" && area("Observação da principal", "obs_principal", "Opcional", 1000)}
          {m !== "smurf_sem_punicao" && principalInativa}
        </>)}
      </>}
      {m === "compartilhamento" && <>
        <Bloco titulo="Quem">{area("Contas que compartilharam", "contas", varias, 600)}</Bloco>
        <Bloco titulo="O quê">{nivel}</Bloco>
        <Bloco titulo="Prova">{area("Observação", "observacao", "Link da prova ou o que você viu", 1000)}</Bloco>
        {opcional()}
      </>}
      {m === "toxicidade" && <>
        <Bloco titulo="Jogador">
          <fieldset className="punir-jogadores">
            <legend className="so-leitor">Jogadores e punição</legend>
            {jogadores.map((j, i) => (
              <div key={i} className="punir-jogador">
                <div className="punir-linha">
                  <input className="campo" value={j.conta} placeholder="ID ou link do jogador" aria-label={`Jogador ${i + 1}`} maxLength={600}
                         onChange={(e) => jogador(i, "conta", e.target.value)} />
                  {jogadores.length > 1 && <button type="button" className="botao-icone" aria-label={`Tirar jogador ${i + 1}`}
                      onClick={() => { descartar(); setJogadores((x) => x.filter((_, k) => k !== i)); }}><X size={14} /></button>}
                </div>
                <Botoes rotulo={`Punição do jogador ${i + 1}`} nome={`punicao-${i}`} valor={j.nivel} aoMudar={(x) => jogador(i, "nivel", x)}
                        opcoes={[...cat.niveis, { valor: cat.nivel_ban, rotulo: "Ban" }]} />
              </div>
            ))}
            <div><button type="button" className="botao-link" disabled={jogadores.length >= cat.max_contas}
                         onClick={() => { descartar(); setJogadores((x) => [...x, { conta: "", nivel: "" }]); }}><Plus size={14} aria-hidden="true" />Adicionar jogador</button></div>
          </fieldset>
        </Bloco>
        <Bloco titulo="Motivo">
          <div className="punir-linha">
            {!soBan && <Campo rotulo="Motivo da punição">
              <select className="campo" value={val("motivo_id")} onChange={(e) => mudar("motivo_id", e.target.value)}>
                <option value="">Selecione o motivo</option>
                {cat.motivos.map((x) => <option key={x.valor} value={x.valor}>{x.rotulo}</option>)}
              </select>
            </Campo>}
            {selecaoBan}
          </div>
          <div className="punir-linha">{texto("Quem denunciou", "reportante", conta)}{texto("Partida (opcional)", "partida", "ID ou link da partida")}</div>
        </Bloco>
        <Bloco titulo="Prova">
          {texto("Link da prova", "prova", "Cole o link da prova", 500)}
          {area("O que o jogador disse ou fez", "descricao", "Escreva o que aconteceu na partida", 1000)}
        </Bloco>
        {opcional()}
      </>}
      {m === "alerta" && <>
        <Bloco titulo="Quem">{area("Jogadores que recebem", "contas", varias, 600)}</Bloco>
        <Bloco titulo="O quê">
          <Campo rotulo="Tipo de alerta">
            <select className="campo" value={val("alerta")} onChange={(e) => { descartar(); setV((x) => ({ contas: x.contas, alerta: e.target.value })); }}>
              <option value="">Selecione o alerta</option>
              {cat.alertas.map((a) => <option key={a.chave} value={a.chave}>{a.nome}</option>)}
            </select>
          </Campo>
          {padrao && <>
            <Campo rotulo="Assunto"><input className="campo" value={assunto} maxLength={200} onChange={(e) => mudar("assunto", e.target.value)} /></Campo>
            <Campo rotulo="Texto da mensagem"><textarea className="campo" rows={5} value={mensagem} maxLength={4000} onChange={(e) => mudar("texto", e.target.value)} /></Campo>
          </>}
        </Bloco>
        {opcional()}
      </>}
      </div>
      <aside className="punir-resumo" aria-label="Resumo">
        <div><span className="texto-2 pequeno">{m === "alerta" ? "Vai enviar" : "Punição escolhida"}</span>
          <p className="form-grande">{grande}</p><span className="texto-2">{detalhe}</span></div>
        <Itens itens={[...itens, admin_ok]} />
        <p className="semana-aviso">{risco}</p>
        {!falta && !estado.r && <p className="texto-2 pequeno">Pronto para aplicar.</p>}
        {falta && <p className="texto-2 pequeno">{falta}</p>}
        <BotaoSimular desligado={Boolean(falta) || !!estado.lendo} />
        <Simulacao fechar={descartar} estado={estado} />
      </aside>
    </form>
  );
}
