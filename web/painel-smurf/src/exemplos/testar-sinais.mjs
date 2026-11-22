// Roda com: node src/exemplos/testar-sinais.mjs
import assert from "node:assert/strict";
import { montarSinais, resumoSinais } from "../sinais.js";

const hw = (pares) => Object.fromEntries(Object.entries(pares).map(([t, vs]) => [t, vs.map((v) => (typeof v === "string" ? { valor: v, generico: false } : v))]));
const conta = (emac, perfil = { lobby_partidas: 300, vitorias: 150 }, admin = { banido: false, punicoes: [], observacoes: [] }) => ({ emac, perfil_publico: perfil, admin, falhas: [] });
const emac = (o) => ({ nick: "n", system_uuid: "", system_uuid_generico: false, hardware: {}, contas: [], ...o });
const par = { id: 1, similaridade: 0.168, mesmo_hwid: true, mesmo_ip: false };
const S = ["76561198000000001", "76561198000000002"];
const de = (sinais, id) => sinais.find((s) => s.id === id);

// ordem do Bobkov e sem nota
const vazio = montarSinais({ par, letras: ["A", "B"], steams: S, contas: {}, cruz: { fase: "ocioso" }, podeCruzar: false, motivo: "m" });
assert.deepEqual(vazio.map((s) => s.id), ["voz", "partidas", "hardware", "ligadas", "conta_nova", "historico"]);
assert.ok(!("nota" in resumoSinais(vazio)));
assert.equal(de(vazio, "partidas").acao.tipo, "cruzar"); assert.equal(de(vazio, "partidas").acao.desligado, true);
assert.equal(de(vazio, "hardware").nivel, "sem_dado");

// voz: par do EMAC pede para ouvir; contas digitadas não têm voz
assert.equal(de(vazio, "voz").nivel, "atencao"); assert.match(de(vazio, "voz").resumo, /0\.168/);
assert.equal(de(montarSinais({ par: { comparar: true }, letras: ["A", "B"], steams: S, contas: {} }), "voz").nivel, "sem_dado");

// hardware: RUID igual = forte; genérico de fábrica NUNCA conta
const A = conta(emac({ system_uuid: "{03FF0210-04E0-0508-2606-5A0700080009}", hardware: hw({ HDD: ["d1", "d2"], RAM: ["r1"] }) }));
const B = conta(emac({ system_uuid: "{03ff0210-04e0-0508-2606-5a0700080009}", hardware: hw({ HDD: ["d1"], RAM: ["r9"] }) }));
assert.equal(de(montarSinais({ par, letras: ["A", "B"], steams: S, contas: { A, B } }), "hardware").nivel, "forte");
const Ag = conta(emac({ hardware: hw({ MOTHERBOARD: [{ valor: "Gigabyte (Serial: Default string)", generico: true }] }) }));
const Bg = conta(emac({ hardware: hw({ MOTHERBOARD: [{ valor: "Gigabyte (Serial: Default string)", generico: true }] }) }));
assert.equal(de(montarSinais({ par: { ...par, mesmo_hwid: false }, letras: ["A", "B"], steams: S, contas: { A: Ag, B: Bg } }), "hardware").nivel, "nenhum");
const ruidGen = { A: conta(emac({ system_uuid: "{00000000-0000-0000-0000-000000000000}", system_uuid_generico: true })),
                  B: conta(emac({ system_uuid: "{00000000-0000-0000-0000-000000000000}", system_uuid_generico: true })) };
assert.equal(de(montarSinais({ par: { ...par, mesmo_hwid: false }, letras: ["A", "B"], steams: S, contas: ruidGen }), "hardware").nivel, "nenhum");
// um tipo em comum = atenção; dois ou mais = forte
const A1 = conta(emac({ hardware: hw({ HDD: ["d1"], RAM: ["r1"] }) })), B1 = conta(emac({ hardware: hw({ HDD: ["d1"], RAM: ["r2"] }) }));
assert.equal(de(montarSinais({ par: { ...par, mesmo_hwid: false }, letras: ["A", "B"], steams: S, contas: { A: A1, B: B1 } }), "hardware").nivel, "atencao");
const B2 = conta(emac({ hardware: hw({ HDD: ["D1"], RAM: ["R1"] }) }));          // sem diferenciar maiúscula
assert.equal(de(montarSinais({ par, letras: ["A", "B"], steams: S, contas: { A: A1, B: B2 } }), "hardware").nivel, "forte");

// ligadas no EMAC
const AL = conta(emac({ contas: [{ steam: S[1], conta: "smurf" }] }));
assert.equal(de(montarSinais({ par, letras: ["A", "B"], steams: S, contas: { A: AL, B: conta(emac({})) } }), "ligadas").nivel, "forte");
assert.equal(de(montarSinais({ par, letras: ["A", "B"], steams: S, contas: { A: conta(emac({})), B: conta(emac({})) } }), "ligadas").nivel, "nenhum");

// conta nova com vitória alta (regra explícita)
const nova = conta(emac({}), { lobby_partidas: 38, vitorias: 25 });
assert.equal(de(montarSinais({ par, letras: ["A", "B"], steams: S, contas: { A: conta(emac({})), B: nova } }), "conta_nova").nivel, "atencao");
const normal = conta(emac({}), { lobby_partidas: 38, vitorias: 19 });
assert.equal(de(montarSinais({ par, letras: ["A", "B"], steams: S, contas: { A: conta(emac({})), B: normal } }), "conta_nova").nivel, "nenhum");

// histórico
const ban = conta(emac({}), undefined, { banido: true, motivo_ban: "Smurf", punicoes: [{}], observacoes: [] });
const h = de(montarSinais({ par, letras: ["A", "B"], steams: S, contas: { A: conta(emac({})), B: ban } }), "historico");
assert.equal(h.nivel, "atencao"); assert.ok(h.linhas.some((l) => l.includes("já está banida: Smurf")));

// partidas: troca = forte; ao mesmo tempo = atenção (compartilhamento); nada = fraco; buscando = carregando
const pronto = (pares) => ({ fase: "pronto", resultado: { contas: ["A", "B"], partidas: {}, pares } });
assert.equal(de(montarSinais({ par, letras: ["A", "B"], steams: S, contas: {}, cruz: pronto([{ a: "A", b: "B", sequencias: [{ intervalo_min: 4 }], sobrepostas: [], total_a: 10, total_b: 5 }]) }), "partidas").nivel, "forte");
assert.equal(de(montarSinais({ par, letras: ["A", "B"], steams: S, contas: {}, cruz: pronto([{ a: "A", b: "B", sequencias: [], sobrepostas: [{}], total_a: 10, total_b: 5 }]) }), "partidas").nivel, "atencao");
const nada = de(montarSinais({ par, letras: ["A", "B"], steams: S, contas: {}, cruz: pronto([{ a: "A", b: "B", sequencias: [], sobrepostas: [], total_a: 10, total_b: 5 }]) }), "partidas");
assert.equal(nada.nivel, "fraco"); assert.match(nada.resumo, /15 partidas lidas \(3 meses, segundo a GC\)/);
assert.equal(de(montarSinais({ par, letras: ["A", "B"], steams: S, contas: {}, cruz: { fase: "buscando" } }), "partidas").carregando, true);
// formato antigo de 2 contas também vale
assert.equal(de(montarSinais({ par, letras: ["A", "B"], steams: S, contas: {}, cruz: { fase: "pronto", resultado: { sequencias: [{ intervalo_min: 2 }], sobrepostas: [], total_a: 3, total_b: 3 } } }), "partidas").nivel, "forte");

// detalhes do sinal "Jogam juntos?": de onde vêm os dados, a regra e cada caso (data, conta, horário, partida)
const pA = { id: "111", inicio: "2026-11-05T21:00:00", fim: "2026-11-05T21:47:10", mapa: "de_mirage", placar: "13x9" };
const pB = { id: "222", inicio: "2026-11-05T21:52:00", fim: "2026-11-05T22:30:00", mapa: "de_inferno", placar: "11x13" };
const troca = { de: "A", fim: pA.fim, inicio_seguinte: pB.inicio, intervalo_min: 4.8, a: pA, b: pB };
const juntas = { a: { id: "333", inicio: "2026-11-06T20:00:00", fim: "2026-11-06T20:40:00" }, b: { id: "444", inicio: "2026-11-06T20:10:00", fim: "2026-11-06T20:50:00" }, minutos_juntos: 30 };
const det = de(montarSinais({ par, letras: ["A", "B"], steams: S, contas: {}, cruz: pronto([{ a: "A", b: "B", sequencias: [troca], sobrepostas: [juntas], mesma_partida: ["555", "666"], total_a: 300, total_b: 387 }]) }), "partidas");
const texto = det.linhas.join("\n");
assert.match(texto, /Partidas lidas: A 300, B 387/);
assert.match(texto, /Início e fim: a GC não informa/);
assert.match(texto, /em até 10 min/);
assert.match(texto, /05\/11\/2026 · A terminou às 21:47 \(partida #111, de_mirage, 13x9\) e B começou às 21:52 \(partida #222, de_inferno, 11x13\): 5 min depois/);
assert.match(texto, /06\/11\/2026 · A e B jogaram ao mesmo tempo por 30 min \(partidas #333 e #444\)/);
assert.match(texto, /estiveram na mesma partida 2 vezes: #555, #666/);
assert.match(texto, /é indício, não prova/);
// quem terminou vem do horário, não do campo `de` (B termina primeiro aqui)
const trocaB = { de: "A", fim: pB.fim, inicio_seguinte: "2026-11-05T22:33:00", intervalo_min: 3, a: pA, b: pB };
assert.match(de(montarSinais({ par, letras: ["A", "B"], steams: S, contas: {}, cruz: pronto([{ a: "A", b: "B", sequencias: [trocaB], sobrepostas: [], total_a: 1, total_b: 1 }]) }), "partidas").linhas.join("\n"), /B terminou às 22:30/);
// sem as partidas (só o intervalo): não quebra e diz "Uma conta terminou"
const sem = de(montarSinais({ par, letras: ["A", "B"], steams: S, contas: {}, cruz: pronto([{ a: "A", b: "B", sequencias: [{ intervalo_min: 4 }], sobrepostas: [], total_a: 10, total_b: 5 }]) }), "partidas");
assert.match(sem.linhas.join("\n"), /Uma conta terminou às — e a outra começou às —: 4 min depois/);
// nada achado: a explicação diz o que foi procurado
assert.match(nada.linhas.join("\n"), /nenhuma partida ao mesmo tempo e nenhuma troca de conta em até 10 min/);
// mais de 10 casos: os 10 mais novos por extenso e o resto resumido
const muitas = Array.from({ length: 13 }, (_, i) => ({ ...troca, fim: `2026-11-${String(i + 1).padStart(2, "0")}T21:00:00`, inicio_seguinte: `2026-11-${String(i + 1).padStart(2, "0")}T21:03:00`, a: { ...pA, fim: `2026-11-${String(i + 1).padStart(2, "0")}T21:00:00` } }));
const lm = de(montarSinais({ par, letras: ["A", "B"], steams: S, contas: {}, cruz: pronto([{ a: "A", b: "B", sequencias: muitas, sobrepostas: [], total_a: 1, total_b: 1 }]) }), "partidas").linhas;
assert.equal(lm.filter((l) => /terminou às/.test(l)).length, 10);
assert.ok(lm.some((l) => l === "... e mais 3."));
assert.ok(lm.findIndex((l) => l.startsWith("13/11/2026")) < lm.findIndex((l) => l.startsWith("04/11/2026")), "mais novos primeiro");

assert.deepEqual(resumoSinais([{ nivel: "forte" }, { nivel: "forte" }, { nivel: "atencao" }, { nivel: "sem_dado" }]), { forte: 2, atencao: 1, fraco: 0, sem_dado: 1 });
console.log("sinais: tudo certo");
