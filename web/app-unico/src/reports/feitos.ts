import { useEffect, useState } from "react";
import type { ClienteApi } from "../api";
import { ENVIADA, travasDe } from "./PassosReais";

/** Concluído = a ação voltou gravada. Enviada sem resposta ou incerta não ganha o check. */
export const feito = (cliente: ClienteApi, caso: string) => {
  const t = travasDe(cliente).get(caso);
  return !!t && t !== ENVIADA && !t.erro;
};

export type Conclusao = { resultado: string; punicao: string; por: string; quando: string };
export const resumoDe = (c: Conclusao) => [c.resultado, c.punicao, c.por && `por ${c.por}`, c.quando].filter(Boolean).join(" · ");

const vistas = new WeakMap<ClienteApi, Record<string, Conclusao>>();   // quem abrir depois já sabe, sem ler o site

/** O que já foi respondido, aqui ou em outro PC da equipe. Relê a cada minuto; falhou, fica o que já tinha. */
export function useConclusoes(cliente: ClienteApi, numeros: string[], vez = 0): Record<string, Conclusao> {
  const [dados, setDados] = useState<Record<string, Conclusao>>(() => vistas.get(cliente) ?? {});
  const chave = numeros.join();
  useEffect(() => {
    if (!chave) return;
    let vivo = true;
    const ler = () => cliente.ler<{ concluidos?: Record<string, Conclusao> }>("/api/report_vivo/concluidos", { numeros: chave.split(",") })
      .then((r) => {
        const ok = Object.entries(r?.concluidos ?? {}).filter(([, c]) => typeof c?.resultado === "string");
        if (!ok.length) return;
        const todas = { ...vistas.get(cliente), ...Object.fromEntries(ok) };
        vistas.set(cliente, todas);
        if (vivo) setDados(todas);
      }, () => {});
    ler();
    const relogio = setInterval(ler, 60_000);
    return () => { vivo = false; clearInterval(relogio); };
  }, [cliente, chave, vez]);
  return dados;
}
