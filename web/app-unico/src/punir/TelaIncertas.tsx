import { useRef, useState } from "react";
import { AcaoIndisponivel, ErroApi, type ClienteApi } from "../api";
import { CONFIRMACAO } from "../reports/acaoReal";
import { RespostaEstranha, mensagemErro, useLeituraDaChave } from "../reports/dados";

// Aviso de ação incerta no Limpar Toxi (M1), que só aparece quando existe alguma: a lista de app_unico/secoes/acoes_pendentes (só número do report, letras, tipo e hora;
// resposta com qualquer outra coisa é erro) e o resolver, um por vez e em dois passos (tipo registro.resolver), depois
// de o staff conferir no site. Resolver só anota no registro: nada é feito no site.

// os tipos de toxigarga_core/acoes/donos.py. Tipo novo lá precisa entrar aqui: senão a tela recusa a lista.
const TIPOS: Record<string, string> = {
  "toxi.punir": "Punir (Toxi)", "toxi.resultado": "Resultado do report", "toxi.devolver_rp": "Devolver RP", "garga.punir": "Punir (Garga)", "smurf.punir": "Punir (Smurf)",
  "garga.placar": "Corrigir número do placar", "garga.planilha": "Enviar para a planilha", "emac.marcar": "Marcar Sim/Não no EMAC",
  "replay.planilha": "Gravar na planilha (Replay)", "replay.drive": "Enviar ao Drive (Replay)", "replay.apagar": "Apagar arquivos (Replay)",
};
// letras por tipo: no Toxi até 6 jogadores; no Garga e nos demais até 12 contas (A a L). R = denunciante
const letraDoTipo = (tipo: string) => (tipo.startsWith("toxi.") ? /^[A-FR]$/ : /^(?:\p{L}|R)$/u);   // alerta de até 100 contas usa A-Z, a-z e letras gregas (10/12)

type Pendente = { id: number; tipo: string; numero: string; letras: string[]; desde: string };
const CHAVES = ["id", "tipo", "numero", "letras", "desde"];

/** Objeto com exatamente estas chaves. */
function exato(v: unknown, chaves: string[]): v is Record<string, unknown> {
  if (v === null || typeof v !== "object" || Array.isArray(v)) return false;
  const k = Object.keys(v);
  return k.length === chaves.length && chaves.every((c) => k.includes(c));
}

function valida(p: unknown): boolean {
  if (!exato(p, CHAVES)) return false;
  const { id, tipo, numero, letras, desde } = p;
  return Number.isInteger(id)
    && typeof tipo === "string" && Object.prototype.hasOwnProperty.call(TIPOS, tipo)
    && typeof numero === "string" && /^\d{0,12}$/.test(numero)
    && Array.isArray(letras) && letras.every((l, n) => typeof l === "string" && letraDoTipo(tipo).test(l) && letras.indexOf(l) === n && (tipo.startsWith("toxi.") ? (l !== "R" || n === letras.length - 1) : true))
    && typeof desde === "string" && /^\d{2}\/\d{2} \d{2}:\d{2}$/.test(desde);
}

export async function lerPendentes(cliente: ClienteApi): Promise<Pendente[]> {
  const r = await cliente.ler<unknown>("/api/acoes_pendentes/lista", {});
  if (!exato(r, ["pendentes"]) || !Array.isArray(r.pendentes) || !r.pendentes.every(valida)) throw new RespostaEstranha();
  const lista = r.pendentes as Pendente[];
  if (new Set(lista.map((p) => p.id)).size !== lista.length) throw new RespostaEstranha();
  return lista;
}

function resumoLetras(l: string[]): string {
  if (!l.length) return "contas não registradas";
  const nome = (x: string) => (x === "R" ? "Denunciante" : x);
  return l.length <= 6 ? l.map(nome).join(", ") : `${l.length} contas (${nome(l[0])} a ${nome(l[l.length - 1])})`;
}

function mensagem(e: unknown): string {
  if (e instanceof ErroApi) return e.status === 503 ? "Não consegui ler o registro. Confira no site." : "Erro de leitura.";
  return mensagemErro(e);
}


type Decisao = "aplicada" | "nao_aplicada";
const ROTULO: Record<Decisao, string> = { aplicada: "Foi aplicada", nao_aplicada: "Não foi aplicada" };
type Escolha = { id: number; decisao: Decisao; token?: string };

const RECUSAS: Record<string, string> = {
  nao_esta_incerta: "Esta ação já não está incerta.",
  ficha_mudou: "O registro mudou. Escolha de novo.",
  outra_acao_em_andamento: "Há outra ação em andamento. Aguarde e escolha de novo.",
  pedido_vencido: "O pedido venceu. Escolha de novo.",
  pedido_diferente: "O pedido mudou. Escolha de novo.",
  registro_indisponivel: "Não consegui ler o registro de ações.",
};
function mensagemResolver(e: unknown): string {
  if (e instanceof AcaoIndisponivel) return "Resolver está indisponível neste PC: nada mudou.";
  if (e instanceof ErroApi) return RECUSAS[e.codigo] ?? "Não consegui resolver. Confira a lista.";
  if (e instanceof RespostaEstranha) return "Erro de leitura: confira a lista antes de repetir.";
  return "Não sei se foi resolvida: confira a lista antes de repetir.";
}

async function preparar(cliente: ClienteApi, id: number, decisao: Decisao): Promise<string> {
  const r = await cliente.ler<unknown>("/api/acao/preparar", { tipo: "registro.resolver", id, decisao });
  if (!exato(r, ["token", "expira_em", "resumo"]) || typeof r.token !== "string" || !r.token
      || !exato(r.resumo, ["id", "decisao"]) || r.resumo.id !== id || r.resumo.decisao !== decisao) throw new RespostaEstranha();
  return r.token;
}

async function resolver(cliente: ClienteApi, e: Required<Escolha>): Promise<void> {
  const r = await cliente.agir<unknown>("/api/acao/confirmar",
    { tipo: "registro.resolver", id: e.id, decisao: e.decisao, confirmacao: CONFIRMACAO }, e.token);
  if (!exato(r, ["executada", "estado"]) || r.executada !== true || r.estado !== (e.decisao === "aplicada" ? "feito" : "falhou")) {
    throw new RespostaEstranha();
  }
}

export default function Incertas({ cliente }: { cliente: ClienteApi }) {
  const [vez, setVez] = useState(0);
  const lida = useLeituraDaChave(() => lerPendentes(cliente), `incertas|${vez}`, mensagem);
  const [escolha, setEscolha] = useState<Escolha | null>(null);
  const [entendi, setEntendi] = useState(false);
  const [aviso, setAviso] = useState<{ texto: string; erro: boolean } | null>(null);
  const ocupado = useRef(false);

  const escolher = (id: number, decisao: Decisao) => {
    if (ocupado.current) return;
    ocupado.current = true; setEntendi(false); setAviso(null); setEscolha({ id, decisao });
    preparar(cliente, id, decisao).then(
      (token) => setEscolha({ id, decisao, token }),
      (e) => { setEscolha(null); setAviso({ texto: mensagemResolver(e), erro: true }); })
      .finally(() => { ocupado.current = false; });
  };
  const confirmar = () => {
    if (ocupado.current || !escolha?.token || !entendi) return;
    ocupado.current = true;
    const e = escolha as Required<Escolha>;
    setEscolha(null);
    resolver(cliente, e).then(
      () => setAviso({ texto: `Resolvida como "${ROTULO[e.decisao]}".`, erro: false }),
      (x) => setAviso({ texto: mensagemResolver(x), erro: true }))
      .finally(() => { ocupado.current = false; setVez((v) => v + 1); });     // a lista é relida em qualquer desfecho
  };

  const recado = aviso && <p className={aviso.erro ? "faixa-erro" : "texto-2"} role={aviso.erro ? "alert" : "status"}>{aviso.texto}</p>;
  if (lida.carregando) return recado;
  if (lida.erro || !lida.dados) return <>{recado}<p className="faixa-erro" role="alert">{lida.erro ?? "Erro de leitura."}</p></>;
  if (!lida.dados.length) return recado;
  const alvo = escolha && lida.dados.find((p) => p.id === escolha.id);
  return (
    <>
      <section className="incertas" role="note" aria-label="Ação incerta">
        <header><b>Ações incertas ({lida.dados.length})</b>
          <span>Confira no site se a ação aconteceu, marque e confirme. Só anota no registro; até lá o app não repete.</span></header>
        {recado}
        {lida.dados.map((p) => (
          <article key={p.id} className="incerta-item">
            <div className="incerta-info">
              <b>{TIPOS[p.tipo]}</b>
              <span className="incerta-num">{p.numero || "Sem número"}</span>
              <span className="incerta-hora">{p.desde}</span>
              <span className="incerta-letras">{resumoLetras(p.letras)}</span>
            </div>
            <div className="incerta-botoes">
              {(["aplicada", "nao_aplicada"] as const).map((d) => (
                <button key={d} type="button" className={d === "aplicada" ? "botao" : "botao suave"} aria-label={`${ROTULO[d]}: ${p.numero || "sem número"}, ${p.desde}`}
                        onClick={() => escolher(p.id, d)}>{ROTULO[d]}</button>
              ))}
            </div>
          </article>
        ))}
      </section>
      {escolha?.token && alvo && (
        <div className="caso-decidir" role="group" aria-label="Confirmar a resolução">
          <span>{TIPOS[alvo.tipo]}, report {alvo.numero || "sem número"}, {alvo.desde}: <b>{ROTULO[escolha.decisao]}</b>.</span>
          <label className="marcar"><input type="checkbox" checked={entendi} onChange={(e) => setEntendi(e.target.checked)} />{CONFIRMACAO}</label>
          <button type="button" className="botao perigo-cheio" disabled={!entendi} onClick={confirmar}>Confirmar</button>
          <button type="button" className="botao" onClick={() => setEscolha(null)}>Cancelar</button>
        </div>
      )}
    </>
  );
}
