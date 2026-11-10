import { useCallback, useEffect, useRef, useState } from "react";
import { iniciarCruzar, lerCruzar } from "./api.js";

export const MESES_CRUZAR = 3;
const INTERVALO_MS = 1000;
const LIMITE_MS = 5 * 60 * 1000;

// Dispara o cruzamento e acompanha até terminar. Só leitura. O componente que usa é recriado a cada par (key), então
// nada de um par aparece em outro.
export function useCruzar(steams, aoSemSessao) {
  const chave = steams.join(",");
  const [estado, setEstado] = useState({ fase: "ocioso", mensagem: "", resultado: null });
  const vivo = useRef(true);
  const timer = useRef(null);
  const ficha = useRef(0);

  useEffect(() => {
    vivo.current = true;
    return () => { vivo.current = false; clearTimeout(timer.current); };
  }, []);

  const iniciar = useCallback(async () => {
    clearTimeout(timer.current);
    const minha = ++ficha.current;
    const ativo = () => vivo.current && minha === ficha.current;
    const falhar = (mensagem) => ativo() && setEstado({ fase: "erro", mensagem, resultado: null });
    const inicio = Date.now();
    setEstado({ fase: "buscando", mensagem: "", resultado: null });

    const tratar = (e) => {
      if (e?.message === "sem_sessao") { aoSemSessao?.(); return; }
      falhar("Não deu para falar com o app. Tente de novo.");
    };
    const acompanhar = async () => {
      try {
        const r = await lerCruzar();
        if (!ativo()) return;
        if (!r.ok && r.erro) return falhar(r.mensagem || r.erro);
        if (r.estado === "erro") return falhar(r.mensagem || "Não deu para cruzar as partidas.");
        // resultado de outro par nunca é mostrado (sem identificação, também não: na dúvida, não mostra)
        const doPar = Array.isArray(r.steams)
          ? r.steams.length === steams.length && r.steams.every((x, i) => x === steams[i])
          : steams.length === 2 && r.steam_a === steams[0] && r.steam_b === steams[1];
        if (r.estado === "pronto" && !doPar) return falhar("O app devolveu o resultado de outro par. Tente de novo.");
        if (r.estado === "pronto") {
          if (!r.resultado) return falhar("O app terminou sem resultado.");
          setEstado({ fase: "pronto", mensagem: "", resultado: r.resultado });
          return;
        }
        if (Date.now() - inicio > LIMITE_MS) return falhar("A busca demorou demais.");
        setEstado({ fase: "buscando", mensagem: r.mensagem || "", resultado: null });
        timer.current = setTimeout(acompanhar, INTERVALO_MS);
      } catch (e) { tratar(e); }
    };

    try {
      const r = await iniciarCruzar(steams, MESES_CRUZAR);
      if (!ativo()) return;
      if (!(r.status === 202 || r.ok)) return falhar(r.mensagem || r.erro || "Não deu para iniciar o cruzamento.");
      acompanhar();
    } catch (e) { tratar(e); }
  }, [chave, aoSemSessao]);   // eslint-disable-line react-hooks/exhaustive-deps

  return { estado, iniciar };
}
