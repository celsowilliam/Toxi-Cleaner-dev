import { useMemo, useState } from "react";
import { useCliente } from "../contexto";
import { mensagemPunir, punir, type Catalogo } from "../punir/dados";
import { SelecaoMotivoBan, motivoBan } from "../punir/MotivoBan";
import { BotaoSimular, PUNIR_DESLIGADO, Simulacao, useSimulacao } from "../punir/Simulacao";
import { useLeituraDaChave, type Jogador, type Vereditos } from "../reports/dados";

// Punir a partir da semana (E1): o pedido de toxicidade já preenchido com o que o report e o veredito dizem. O motivo e a
// punição nunca vêm escolhidos. É o mesmo rascunho da tela Punir: mostra o que aconteceria, nada é punido.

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
type Props = { api: Api; jogador: Jogador; vereditos: Vereditos };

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

function Formulario({ api, jogador, vereditos, cat }: Props & { cat: Catalogo }) {
  const inicio = jogador.partidas[0].id;
  const [partida, setPartida] = useState(inicio);
  const [v, setV] = useState(() => ({ ...doReport(jogador, vereditos, inicio), motivo: "", nivel: "", motivoBan: "", admin: cat.admin_id }));
  const { estado, descartar, simular } = useSimulacao(api);
  const mudar = (campo: "reportante" | "prova" | "descricao" | "motivo" | "nivel" | "motivoBan" | "admin", valor: string) => {
    descartar(); setV((x) => ({ ...x, [campo]: valor }));
  };
  const trocar = (id: string) => {            // outra partida: nada da anterior fica, nem o motivo nem a punição
    descartar(); setPartida(id); setV((x) => ({ ...doReport(jogador, vereditos, id), motivo: "", nivel: "", motivoBan: "", admin: x.admin }));
  };
  const dados = doReport(jogador, vereditos, partida);
  // só o ban leva motivo; sem escolha vale o padrão da toxicidade, e sem lista do app não se pede ban
  const bane = v.nivel === cat.nivel_ban;
  const ban = bane ? motivoBan(cat, "toxicidade", v.motivoBan) : "";
  const falta = !/^\d{1,12}$/.test(v.admin.trim()) ? "Falta o seu ID de admin."
    : !v.nivel || !v.motivo || !v.prova.trim() || !v.reportante || !v.descricao.trim()
      ? "Falta: a punição, o motivo, a prova, quem denunciou e o que aconteceu."
    : bane && !ban ? "Falta o motivo do banimento."
    : v.descricao.trim().length > 1000 ? "O texto passa de 1000 caracteres: encurte."
    : "";
  const enviar = () => simular({ modalidade: "toxicidade", admin_id: v.admin.trim(), reportante: v.reportante, partida,
    motivo_id: v.motivo, descricao: v.descricao.trim(), prova: v.prova.trim(), jogadores: [{ conta: jogador.id_gc, nivel: v.nivel }],
    ...(bane ? { motivo_ban: ban } : {}) });
  return (
    <form className="punir-campos detalhe" aria-label="Punir a partir da semana" onSubmit={(e) => { e.preventDefault(); if (!falta) enviar(); }}>
      <p className="texto-2 pequeno">{PUNIR_DESLIGADO}</p>
      <div className="punir-linha">
        <label className="punir-campo"><span>Partida</span>
          <select className="campo mono" value={partida} onChange={(e) => trocar(e.target.value)}>
            {jogador.partidas.map((x) => <option key={x.id} value={x.id}>{x.id}</option>)}
          </select></label>
        <label className="punir-campo"><span>Quem denunciou</span>
          <select className="campo" value={v.reportante} onChange={(e) => mudar("reportante", e.target.value)}>
            {dados.reporters.map(([id, nome]) => <option key={id} value={id}>{nome} ({id})</option>)}
          </select></label>
        <label className="punir-campo"><span>Punição</span>
          <select className="campo" value={v.nivel} onChange={(e) => mudar("nivel", e.target.value)}>
            <option value="">Escolha</option>
            {cat.niveis.map((n) => <option key={n.valor} value={n.valor}>{n.rotulo}</option>)}
            <option value={cat.nivel_ban}>Ban</option>
          </select></label>
        <label className="punir-campo"><span>Motivo</span>
          <select className="campo" value={v.motivo} onChange={(e) => mudar("motivo", e.target.value)}>
            <option value="">Selecione o motivo</option>
            {cat.motivos.map((x) => <option key={x.valor} value={x.valor}>{x.rotulo}</option>)}
          </select></label>
      </div>
      {bane && <SelecaoMotivoBan cat={cat} valor={ban} aoMudar={(x) => mudar("motivoBan", x)} />}
      <label className="punir-campo"><span>Link da prova</span>
        <input className="campo" value={v.prova} maxLength={500} autoComplete="off" onChange={(e) => mudar("prova", e.target.value)} /></label>
      <label className="punir-campo"><span>O que o jogador disse ou fez</span>
        <textarea className="campo" rows={3} value={v.descricao} onChange={(e) => mudar("descricao", e.target.value)} /></label>
      <label className="punir-campo"><span>Seu ID de admin</span>
        <input className="campo mono" inputMode="numeric" value={v.admin} maxLength={12} onChange={(e) => mudar("admin", e.target.value)} /></label>
      <div className="caso-decidir"><BotaoSimular desligado={Boolean(falta) || !!estado.lendo} /></div>
      <Simulacao estado={estado} falta={falta} />
    </form>
  );
}
