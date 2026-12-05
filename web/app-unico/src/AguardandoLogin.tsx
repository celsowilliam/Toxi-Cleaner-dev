import { useEffect, useState } from "react";
import { LoaderCircle } from "lucide-react";
import type { ClienteApi } from "./api";

// "Aguardando login no navegador" (app_unico/LEIAME.md, "Login nas leituras"): a janela do navegador vem sozinha na tela
// de login, o staff entra e a mesma leitura continua. Enquanto isso o app mostra só este aviso (os "Lendo..." somem
// pelo CSS). O Replay é outro processo: nele o sinal vem no texto do andamento (replay/preparar.ts).

export const AGUARDANDO = "Aguardando login no navegador";
export const INTERVALO_LOGIN_MS = 2000;
const CLASSE = "aguardando-login";

export default function AguardandoLogin({ cliente, intervaloMs = INTERVALO_LOGIN_MS }: { cliente: ClienteApi; intervaloMs?: number }) {
  const [aguardando, setAguardando] = useState(false);
  useEffect(() => {
    let vivo = true;
    let relogio: number | undefined;
    const ler = () => {
      cliente.ler<{ aguardando?: unknown }>("/api/nucleo/login", {})
        .then((r) => { if (vivo) setAguardando(r?.aguardando === true); }, () => { if (vivo) setAguardando(false); })
        .finally(() => { if (vivo) relogio = window.setTimeout(ler, intervaloMs); });
    };
    ler();
    return () => { vivo = false; window.clearTimeout(relogio); };
  }, [cliente, intervaloMs]);
  useEffect(() => {
    document.body.classList.toggle(CLASSE, aguardando);
    return () => document.body.classList.remove(CLASSE);
  }, [aguardando]);
  if (!aguardando) return null;
  return <p className="faixa-login" role="status"><LoaderCircle size={15} className="girando" aria-hidden="true" />{AGUARDANDO}</p>;
}
