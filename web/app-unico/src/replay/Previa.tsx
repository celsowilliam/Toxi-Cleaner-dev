import { useMemo, useRef, useState } from "react";
import { LoaderCircle } from "lucide-react";
import { ErroApi, type ClienteApi } from "../api";
import { useCliente } from "../contexto";
import { RespostaEstranha } from "../reports/dados";
import ConfirmarAcao, { type Passo } from "../ConfirmarAcao";
import { AbrirDriveDoCaso } from "./Abrir";
import { mensagemReplay } from "./dados";

// Planilha, Drive e excluir do Replay (LEIAME, "Planilha, Drive e excluir"). Primeiro a prévia, montada pelo app; depois
// Preparar e Confirmar (ConfirmarAcao). Sem a chave deste PC o app responde 501 e a tela manda usar o Replay GC.

export const DESLIGADO = "Isto está desligado neste PC (a chave desta ação não está ligada): use o Replay GC.";

// recusas dadas antes de o Replay fazer qualquer coisa (depois do pedido a ele, o app responde 502)
const CODIGOS = ["rascunho_vencido", "semana_ja_gravada", "semana_nao_extraida", "semana_na_fila", "semana_vazia", "semana_inexistente",
  "drive_fechado", "sem_voz_pronta", "comparacao_rodando", "item_na_fila", "item_inexistente", "comparacao_inexistente",
  "nada_para_apagar", "replay_desatualizado", "replay_fechado", "jogador_inexistente"];
const recusas = () => Object.fromEntries(CODIGOS.map((c) => [c, c === "rascunho_vencido" ? "A prévia venceu. Peça de novo."
  : mensagemReplay(new ErroApi(409, c))]));

/** O que fica travado: o mesmo alvo numa prévia nova (ou com outra opção) também não repete. */
function alvo(p: Pedido): string {
  switch (p.acao) {
    case "planilha": return `planilha|${p.semana}`;
    case "apagar_semana": return `apagar_semana|${p.semana}`;
    case "drive_prova": return `drive_prova|${p.partida}|${p.ref}`;
    case "drive_prova_pronta": return `drive_prova_pronta|${p.tipo}|${p.ref}|${p.titulo}`;
    case "drive_smurf": case "apagar_smurf": return `${p.acao}|${p.comparacao}`;
    case "apagar_voz": return `apagar_voz|${p.item}`;
    case "nome": return "nome";
  }
}

async function andamento(cliente: ClienteApi, caso: string): Promise<Passo | null> {
  const r = await cliente.ler<unknown>("/api/replay/andamento", { caso });
  if (!obj(r) || r.ok !== true || !["nada", "executando", "feito", "erro"].includes(r.estado as string)
      || !txts(r, "mensagem", "link")) throw new RespostaEstranha();
  return r.estado === "nada" ? null : (r as unknown as Passo);
}

export type Pedido =
  | { acao: "planilha"; semana: string }
  | { acao: "drive_prova"; partida: string; ref: string }
  | { acao: "drive_smurf" | "apagar_smurf"; comparacao: string }
  | { acao: "apagar_voz"; item: string }
  | { acao: "nome"; nome: string; nick: string }
  | { acao: "drive_prova_pronta"; tipo: "avulsa" | "chat"; ref: string; titulo: string }
  | { acao: "apagar_semana"; semana: string; jogador?: string; com_sem_veredito: boolean; com_soltas: boolean };

type Obj = Record<string, unknown>;
const obj = (v: unknown): v is Obj => v !== null && typeof v === "object" && !Array.isArray(v);
const nums = (o: Obj, ...c: string[]) => c.every((k) => typeof o[k] === "number");
const txts = (o: Obj, ...c: string[]) => c.every((k) => typeof o[k] === "string");

const TIPO: Record<Pedido["acao"], string> = {
  planilha: "replay.planilha", drive_prova: "replay.drive", drive_smurf: "replay.drive",
  apagar_semana: "replay.apagar", apagar_voz: "replay.apagar", apagar_smurf: "replay.apagar",
  nome: "replay.drive", drive_prova_pronta: "replay.drive",
};

/** A foto tem de ser do alvo pedido: outra semana, partida, jogador ou opção é erro, nunca mostrado. */
function fotoConfere(p: Pedido, f: Obj): boolean {
  switch (p.acao) {
    case "nome": return f.nome === p.nome && f.nick === p.nick;
    case "drive_prova_pronta": return f.tipo === p.tipo && f.ref === p.ref && f.titulo === p.titulo && txts(f, "pasta");
    case "planilha": return f.semana === p.semana && nums(f, "jogadores");
    case "drive_prova": return f.partida === p.partida && txts(f, "nome", "pasta");
    case "drive_smurf": return f.comparacao === p.comparacao && nums(f, "perfis", "audios") && txts(f, "pasta");
    case "apagar_smurf": return f.comparacao === p.comparacao && nums(f, "perfis", "audios") && txts(f, "quando");
    case "apagar_voz": return f.item === p.item && txts(f, "nome", "quando") && typeof f.demo === "boolean";
    case "apagar_semana": return f.semana === p.semana && f.jogador === (p.jogador ?? "") && f.com_sem_veredito === p.com_sem_veredito
      && f.com_soltas === p.com_soltas && nums(f, "soltas", "mb") && Array.isArray(f.partidas)
      && f.partidas.every((x) => obj(x) && txts(x, "id") && typeof x.decidida === "boolean" && nums(x, "demo_mb", "replay_mb"));
  }
}

export async function pedirPrevia(cliente: ClienteApi, pedido: Pedido): Promise<{ caso: string; tipo: string; foto: Obj }> {
  const r = await cliente.ler<unknown>("/api/replay/rascunho", pedido);
  if (!obj(r) || r.ok !== true || typeof r.caso !== "string" || !/^c_[A-Za-z0-9_-]{16,64}$/.test(r.caso) || r.tipo !== TIPO[pedido.acao]
      || r.decisao !== "executar" || !Array.isArray(r.letras) || r.letras.join() !== "A" || !obj(r.foto) || !fotoConfere(pedido, r.foto)) {
    throw new RespostaEstranha();
  }
  return { caso: r.caso, tipo: r.tipo as string, foto: r.foto };
}

/** Botão que pede a prévia e a mostra. Quem monta usa `key` com o alvo: trocou o alvo, a prévia some. */
export default function Previa({ pedido, rotulo }: { pedido: Pedido; rotulo: string }) {
  const cliente = useCliente();
  const [estado, setEstado] = useState<{ lendo?: boolean; r?: { caso: string; tipo: string; foto: Obj }; erro?: string; de?: string }>({});
  const vez = useRef(0);
  const chave = useMemo(() => JSON.stringify(pedido), [pedido]);
  if (!cliente) return null;
  const ver = () => {
    const n = ++vez.current;
    setEstado({ lendo: true, de: chave });
    pedirPrevia(cliente, pedido).then((r) => { if (n === vez.current) setEstado({ r, de: chave }); },
                                      (e) => { if (n === vez.current) setEstado({ erro: mensagemReplay(e), de: chave }); });
  };
  const atual = estado.de === chave ? estado : {};          // opção mudou: a prévia anterior não vale
  return (
    <>
      <button type="button" className="botao" disabled={!!atual.lendo} onClick={ver}>{rotulo}</button>
      {atual.lendo && <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Conferindo...</p>}
      {atual.erro && <p className="faixa-erro previa" role="alert">{atual.erro}</p>}
      {atual.r && (
        <div className="punir-simulacao previa" role="region" aria-label={`Prévia: ${rotulo}`}>
          <p><b>Prévia: nada foi feito.</b></p>
          <Foto acao={pedido.acao} f={atual.r.foto} />
          <ConfirmarAcao key={atual.r.caso} cliente={cliente} a={{
            tipo: atual.r.tipo, decisao: "executar", caso: atual.r.caso, acao: pedido.acao, foto: atual.r.foto,
            alvo: alvo(pedido), desligada: DESLIGADO, recusas: recusas(), andamento,
            depois: (_c, caso, passo) => (passo.link ? <AbrirDriveDoCaso caso={caso} /> : null),
          }} />
        </div>
      )}
    </>
  );
}

type Partida = { id: string; decidida: boolean; demo_mb: number; replay_mb: number };

function Foto({ acao, f }: { acao: Pedido["acao"]; f: Obj }) {
  const v = (k: string) => String(f[k]);
  if (acao === "planilha") return <p>Gravar a <b>{v("semana")}</b> na planilha dos reports: {v("jogadores")} jogadores.</p>;
  if (acao === "drive_prova") return <p>Enviar ao Drive a prova de <b>{v("nome")}</b> (partida {v("partida")}), na pasta {v("pasta")}.</p>;
  if (acao === "drive_smurf") return <p>Enviar ao Drive {v("audios")} áudios de {v("perfis")} perfis, na pasta {v("pasta")}.</p>;
  if (acao === "apagar_smurf") return <p>Excluir a comparação de {v("quando")}: {v("perfis")} perfis e {v("audios")} áudios.</p>;
  if (acao === "nome") return <p>Publicar no quadro do time (pasta compartilhada do Drive): <b>{v("nome")}</b> ({v("nick")}).</p>;
  if (acao === "drive_prova_pronta") {
    return <p>Enviar ao Drive a prova {f.tipo === "chat" ? "de chat" : "do áudio avulso"} <b>{v("titulo")}</b>, na pasta {v("pasta")}.</p>;
  }
  if (acao === "apagar_voz") return <p>Excluir {f.demo ? "a demo" : "o áudio"} <b>{v("nome") || "sem nome"}</b>, de {v("quando")}.</p>;
  const partidas = f.partidas as Partida[];
  return (
    <>
      <p>Apagar da <b>{v("semana")}</b>{f.jogador ? ` (só o jogador ${v("jogador")})` : ""}: {partidas.length} partidas
        {Number(f.soltas) > 0 ? ` e ${v("soltas")} demos soltas` : ""}, {v("mb")} MB.</p>
      <table className="tabela">
        <thead><tr><th>Partida</th><th>Situação</th><th className="num">Demo (MB)</th><th className="num">Replay (MB)</th></tr></thead>
        <tbody>
          {partidas.map((x) => (
            <tr key={x.id}><td className="mono">#{x.id}</td><td>{x.decidida ? "Decidida" : "Sem veredito"}</td><td className="num">{x.demo_mb}</td><td className="num">{x.replay_mb}</td></tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

/** "Limpar as demos" da semana (ou de um jogador dela), com as opções antes de pedir a prévia. */
export function LimparDemos({ semana, jogador }: { semana: string; jogador?: string }) {
  const [semVeredito, setSemVeredito] = useState(false);
  const [soltas, setSoltas] = useState(false);
  const pedido: Pedido = { acao: "apagar_semana", semana, ...(jogador ? { jogador } : {}), com_sem_veredito: semVeredito,
    com_soltas: jogador ? false : soltas };
  return (
    <div className="caso-decidir">
      <label className="marcar"><input type="checkbox" checked={semVeredito} onChange={(e) => setSemVeredito(e.target.checked)} />Incluir sem veredito</label>
      {!jogador && <label className="marcar"><input type="checkbox" checked={soltas} onChange={(e) => setSoltas(e.target.checked)} />Incluir demos soltas</label>}
      <Previa pedido={pedido} rotulo={jogador ? "Limpar as demos deste jogador" : "Limpar as demos da semana"} />
    </div>
  );
}
