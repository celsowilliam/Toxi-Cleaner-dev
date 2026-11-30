import { useEffect, useState } from "react";
import { PRESENCA_INDISPONIVEL, type Caso, type casoAberto } from "./casoAberto";

// Presença no caso aberto: SÓ AVISO ("outro admin está neste report"). Não libera nem bloqueia nada. Aviso vazio é o
// único jeito de dizer "ninguém"; sem resposta ou com erro, a tela diz que não deu para saber. O nome do outro admin
// fica só aqui no desenho: nada de console nem localStorage.

export const INTERVALO_PRESENCA_MS = 45_000;

export default function Presenca({ api, caso }: { api: ReturnType<typeof casoAberto>; caso: Caso }) {
  const [aviso, setAviso] = useState("Conferindo se outro admin está neste report...");

  useEffect(() => {
    let vivo = true;
    let voo: Promise<void> | null = null;
    const sair = () => { api.sairPresenca(caso).catch(() => {}); };       // melhor esforço: a presença vence sozinha
    const bater = () => {
      if (voo) { setAviso(PRESENCA_INDISPONIVEL); return; }               // a anterior não voltou: não vale o aviso velho
      voo = api.presenca(caso)
        .then((a) => { if (vivo) setAviso(a); }, () => { if (vivo) setAviso(PRESENCA_INDISPONIVEL); })
        .finally(() => { voo = null; });
    };
    bater();
    const relogio = window.setInterval(bater, INTERVALO_PRESENCA_MS);
    window.addEventListener("pagehide", sair);
    return () => {
      vivo = false;
      window.clearInterval(relogio);
      window.removeEventListener("pagehide", sair);
      if (voo) voo.finally(sair);          // depois da batida pendente, para ela não recolocar a presença
      else sair();
    };
    // um caso por montagem (a tela usa key={caso.caso})
  }, []);   // eslint-disable-line react-hooks/exhaustive-deps

  if (!aviso) return null;
  return <p className="semana-aviso" aria-live="polite" data-presenca="">{aviso}</p>;
}
