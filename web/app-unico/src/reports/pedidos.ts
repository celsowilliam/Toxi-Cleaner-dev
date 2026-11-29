import type { ClienteApi } from "../api";

// Atalho entre telas ("abrir este caso", "ver este dia"): fica só em memória, nunca no endereço nem no armazenamento.
// A tela de destino lê ao montar e descarta.

export type CasoPedido = { caso: string; numero: string };

export const casosPedidos = new WeakMap<ClienteApi, CasoPedido>();
export const diasPedidos = new WeakMap<ClienteApi, string>();
