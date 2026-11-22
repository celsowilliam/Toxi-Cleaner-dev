import { useCallback, useEffect, useRef, useState } from "react";
import { iniciarPar, lerPar } from "./api.js";

const ESPERA_ABRIR_MS = 250;   // setas rápidas não disparam uma leitura por par
const INTERVALO_MS = 350;      // leitura do cache (pré-lida) aparece quase na hora
const LIMITE_MS = 3 * 60 * 1000;

// A resposta é do par aberto? Resposta de outro par (leitura antiga ainda no servidor) nunca é mostrada.
function ehDoPar(par, r) {
  // Comparar contas: o par não tem id (leitura da lista sempre tem), então só vale resposta sem id
  if (Array.isArray(par.entradas)) return r.id == null;
  if (par.id != null && r.id != null) return String(r.id) === String(par.id);
  const c = r.contas;
  if (c?.A?.steam && c?.B?.steam) return c.A.steam === par.steam_a && c.B.steam === par.steam_b;
  return par.id == null;
}

// Abre a leitura do par e acompanha até ficar pronta. Só leitura: nada aqui pune ou grava.
export function usePar(par, aoSemSessao) {
  const [leitura, setLeitura] = useState(null);
  const [tentativa, setTentativa] = useState({ n: 0, reler: false });
  const resolvidos = useRef({ par: null, steams: null });   // Steam achadas no Comparar contas, para o Reler

  useEffect(() => {
    if (!par) { setLeitura(null); return undefined; }
    let vivo = true;
    let timer = null;
    const inicio = Date.now();
    if (resolvidos.current.par !== par) resolvidos.current = { par, steams: null };
    setLeitura({ estado: "buscando", mensagem: "", contas: null, steams: null });

    const falhar = (mensagem) => vivo && setLeitura({ estado: "erro", mensagem, contas: null });
    const tratar = (e) => {
      if (e?.message === "sem_sessao") { aoSemSessao?.(); return; }
      falhar("Não deu para falar com o app. Tente de novo.");
    };

    const acompanhar = async () => {
      try {
        const r = await lerPar();
        if (!vivo) return;
        if (!r.ok && r.erro) return falhar(r.mensagem || r.erro || "Não deu para ler este par.");
        if (!ehDoPar(par, r)) {
          // ainda é a leitura anterior: espera a nova assumir
          if (Date.now() - inicio > LIMITE_MS) return falhar("A leitura demorou demais.");
          timer = setTimeout(acompanhar, INTERVALO_MS);
          return;
        }
        // 'parado' logo após o POST: a leitura ainda vai assumir; continua acompanhando
        const pendente = r.estado === "buscando" || r.estado === "parado";
        // Steam já achadas (2 a 6, na ordem das entradas); servidor antigo manda só steam_a/steam_b
        const steams = Array.isArray(r.steams) && r.steams.length ? r.steams : (r.steam_a && r.steam_b ? [r.steam_a, r.steam_b] : null);
        if (steams && steams.every(Boolean)) resolvidos.current = { par, steams };
        setLeitura({ estado: pendente ? "buscando" : r.estado, mensagem: r.mensagem || "", contas: r.contas || null,
          steams,
          lidoEm: r.estado === "pronto" ? new Date() : null });
        if (pendente) {
          if (Date.now() - inicio > LIMITE_MS) return falhar("A leitura demorou demais.");
          timer = setTimeout(acompanhar, INTERVALO_MS);
        }
      } catch (e) { tratar(e); }
    };

    timer = setTimeout(async () => {
      try {
        // Reler no Comparar contas usa as Steam já achadas (sem converter o texto de novo)
        const ja = resolvidos.current;
        const alvo = tentativa.reler && Array.isArray(par.entradas) && ja.par === par && ja.steams
          ? { entradas: ja.steams } : par;
        const r = await iniciarPar(alvo, tentativa.reler);
        if (!vivo) return;
        if (!(r.status === 202 || r.ok)) return falhar(r.mensagem || r.erro || "Não deu para iniciar a leitura deste par.");
        acompanhar();
      } catch (e) { tratar(e); }
    }, ESPERA_ABRIR_MS);

    return () => { vivo = false; clearTimeout(timer); };
  }, [par, tentativa, aoSemSessao]);

  // repetir(true) = reler ignorando o cache do servidor; repetir(["B"]) = reler só a conta B
  const repetir = useCallback((reler = false) => setTentativa((t) => ({
    n: t.n + 1, reler: reler === true || (Array.isArray(reler) && reler.length > 0 ? reler : false),
  })), []);
  return { leitura, repetir };
}
