import { acharSecao, acharSub } from "../secoes";
import { TelaEquipe, TelaLimpezas, TelaMeuTrabalho, TelaPlacar } from "./Telas";

// ToxiCleaner > Meu histórico: as quatro telas de leitura do histórico em abas. A aba fica no endereço
// ("#/toxi/historico/placar"); aba desconhecida cai na primeira.

// "Punições do Garga": a mesma lista da Equipe, só com o que veio do Garga (key: nada passa de uma aba para a outra)
const Garga = () => <TelaEquipe key="garga" modulo="garga" />;
const TELA = { meu: TelaMeuTrabalho, equipe: TelaEquipe, garga: Garga, placar: TelaPlacar, limpezas: TelaLimpezas } as const;

export default function TelaMeuHistorico({ aba, aoAba }: { aba?: string; aoAba?: (id: string) => void }) {
  const abas = acharSub(acharSecao("toxi"), "historico").abas!;
  const atual = abas.find((a) => a.id === aba) ?? abas[0];
  const Tela = TELA[atual.id as keyof typeof TELA];
  return (
    <div className="tela-hist">
      <div className="abas" role="tablist" aria-label="Meu histórico">
        {abas.map((a) => (
          <button key={a.id} type="button" role="tab" aria-selected={a.id === atual.id} className={a.id === atual.id ? "aba atual" : "aba"}
                  onClick={() => aoAba?.(a.id)}>{a.titulo}</button>
        ))}
      </div>
      <Tela />
    </div>
  );
}
