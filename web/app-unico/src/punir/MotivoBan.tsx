import { Motivos } from "../Motivos";
import type { Catalogo } from "./dados";

// Motivo do banimento (select#pMotivoBan do site; CONTRATO_PUNIR.md). A lista e o padrão vêm SÓ do app
// (punir/catalogo). Sem lista não há o que escolher: quem usa não deixa enviar um ban.

export const SEM_MOTIVOS_BAN = "Não li os motivos de banimento: não dá para pedir um ban.";
export const ROTULO_BAN = "Motivo do banimento";
// o que o robô preenche no formulário do site (modulos/garga/core.py, _aplicar_ban): o "Tipo" fica como vem
export const DETALHE_BAN = "Tempo: 99999 (permanente). A Observação interna é preenchida com a prova e o texto desta tela; o Tipo do site não muda.";

export type ModalidadeBan = "smurf" | "smurf_sem_punicao" | "inversao" | "toxicidade";

/** O escolhido pelo staff ou, sem escolha, o padrão da modalidade. Vazio = não há motivo válido. */
export function motivoBan(cat: Catalogo | undefined, modalidade: ModalidadeBan, escolhido: string): string {
  const v = escolhido || cat?.motivo_ban_padrao[modalidade] || "";
  return cat?.motivos_ban.some((m) => m.valor === v) ? v : "";
}

export function SelecaoMotivoBan({ cat, valor, aoMudar, semDetalhe }: { cat: Catalogo; valor: string; aoMudar: (v: string) => void; semDetalhe?: boolean }) {
  if (!cat.motivos_ban.length) return <p className="faixa-erro" role="alert">{SEM_MOTIVOS_BAN}</p>;
  return (
    <>
    <Motivos rotulo={ROTULO_BAN} valor={valor} opcoes={cat.motivos_ban.map((m) => [m.valor, m.rotulo] as const)} aoMudar={aoMudar} />
    {!semDetalhe && <p className="texto-3 pequeno">{DETALHE_BAN}</p>}
    </>
  );
}
