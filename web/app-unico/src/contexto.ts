import { createContext, useContext } from "react";
import type { ClienteApi } from "./api";

// O cliente da API para as telas (o App cria um; os testes passam um falso).
export const ClienteContexto = createContext<ClienteApi | null>(null);

export function useCliente(): ClienteApi | null {
  return useContext(ClienteContexto);
}
