import type { Faixa, FotoPar, NomeFaixa, Voz, smurf } from "./dados";

// Leituras que vêm DEPOIS da ficha pronta (as três telas do Smurf usam igual): faixa Conta, partidas -> faixa Jogo,
// faixa Voz e as comparações de voz da ficha. `atual()` diz se a tela ainda quer a resposta (trocou de par = descarta).

export type Faixas3 = Partial<Record<NomeFaixa, Faixa | "lendo">>;
type Api = ReturnType<typeof smurf>;

export const LIMITE_MS = 11 * 60 * 1000;      // o login pode levar até 10 min; a leitura continua depois dele

export function dormir(ms: number) {
  return new Promise((r) => setTimeout(r, ms));
}

const semLeitura = (porque = "Não consegui ler esta faixa agora."): Faixa => ({ estado: "nao_consegui_ler", porque, pares: [] });

export function carregarDepoisDaFicha(api: Api, foto: FotoPar, atual: () => boolean, intervaloMs: number,
                                      aoFaixa: (nome: NomeFaixa, f: Faixa | "lendo") => void, aoVoz: (v: Voz) => void) {
  (["conta", "jogo", "voz"] as NomeFaixa[]).forEach((n) => aoFaixa(n, "lendo"));
  const pronta = (nome: NomeFaixa) => (f: Faixa) => { if (atual()) aoFaixa(nome, f); };
  const falhou = (nome: NomeFaixa) => () => { if (atual()) aoFaixa(nome, semLeitura()); };
  api.faixa("conta").then(pronta("conta"), falhou("conta"));
  api.faixa("voz").then(pronta("voz"), falhou("voz"));
  api.vozEstado().then((v) => { if (atual()) aoVoz(v); });
  (async () => {
    const steams = (foto.steams ?? []).filter(Boolean);
    if (steams.length < 2) { pronta("jogo")(semLeitura("Faltam as contas para cruzar as partidas.")); return; }
    await api.lerJogo(steams);
    const inicio = Date.now();
    for (;;) {
      const j = await api.estadoJogo();
      if (!atual()) return;
      if (j.estado !== "buscando") break;
      if (Date.now() - inicio > LIMITE_MS) { pronta("jogo")(semLeitura("A leitura das partidas demorou demais.")); return; }
      await dormir(intervaloMs);
    }
    pronta("jogo")(await api.faixa("jogo"));
  })().catch(falhou("jogo"));
}
