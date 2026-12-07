import type { ClienteApi } from "../api";
import { ENVIADA, travasDe } from "./PassosReais";

/** Concluído = a ação voltou gravada. Enviada sem resposta ou incerta não ganha o check. */
export const feito = (cliente: ClienteApi, caso: string) => {
  const t = travasDe(cliente).get(caso);
  return !!t && t !== ENVIADA && !t.erro;
};
