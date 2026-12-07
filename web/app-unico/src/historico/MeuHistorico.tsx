import { acharSecao, acharSub } from "../secoes";
import TelaRegistros from "../punir/TelaRegistros";
import { TelaLimpezas, TelaMeuTrabalho, TelaPlacar, TelaRegistrosDaEquipe } from "./Telas";

// Histórico: um lugar só (o antigo "Meu histórico" e o "Punir > Registros"). A aba fica no endereço
// ("#/toxi/historico/placar"); aba desconhecida cai na primeira.

const TELA = { registros: TelaRegistrosDaEquipe, meu: TelaMeuTrabalho, placar: TelaPlacar, limpezas: TelaLimpezas, dia: TelaRegistros } as const;

export default function TelaMeuHistorico({ aba, aoAba }: { aba?: string; aoAba?: (id: string) => void }) {
  const abas = acharSub(acharSecao("toxi"), "historico").abas!;
  const atual = abas.find((a) => a.id === aba) ?? abas[0];
  const Tela = TELA[atual.id as keyof typeof TELA];
  return (
    <div className="tela-hist">
      <div className="abas" role="tablist" aria-label="Histórico">
        {abas.map((a) => (
          <button key={a.id} type="button" role="tab" aria-selected={a.id === atual.id} className={a.id === atual.id ? "aba atual" : "aba"}
                  onClick={() => aoAba?.(a.id)}>{a.titulo}</button>
        ))}
      </div>
      <Tela />
    </div>
  );
}
