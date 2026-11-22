// Roda com: node src/exemplos/testar-meses.mjs
// "Partidas por mês" chega como lista (servidor real) ou dicionário (exemplo do contrato). Nunca pode virar objeto na tela.
import assert from "node:assert/strict";
import { mesesNormalizados, mesCurto, ultimosMeses, haQuanto } from "../formato.js";

// o formato REAL do servidor (contas.py): lista de {mes: "MM/AAAA", partidas: n}
assert.deepEqual(
  mesesNormalizados([{ mes: "10/2026", partidas: 7 }, { mes: "09/2026", partidas: 12 }]),
  { "2026-10": 7, "2026-09": 12 });

// o formato do exemplo do contrato
assert.deepEqual(mesesNormalizados({ "2026-09": 41, "2026-10": 63 }), { "2026-09": 41, "2026-10": 63 });

// tuplas [mes, n] e dicionário com chave MM/AAAA
assert.deepEqual(mesesNormalizados([["10/2026", 3]]), { "2026-10": 3 });
assert.deepEqual(mesesNormalizados({ "10/2026": 5 }), { "2026-10": 5 });

// mesma competência repetida soma; lixo é ignorado em vez de quebrar
assert.deepEqual(mesesNormalizados([{ mes: "10/2026", partidas: 2 }, { mes: "2026-10", partidas: 3 }]), { "2026-10": 5 });
for (const ruim of [null, undefined, 0, "x", [], {}, [null], [{}], [{ mes: "10/2026" }], [{ mes: "10/2026", partidas: "abc" }]]) {
  assert.deepEqual(mesesNormalizados(ruim), {}, String(JSON.stringify(ruim)));
}

// TODO valor devolvido é número: nunca um objeto (era o erro #31 do React)
for (const entrada of [[{ mes: "10/2026", partidas: 7 }], { "2026-10": 7 }, [["10/2026", 7]]]) {
  for (const v of Object.values(mesesNormalizados(entrada))) assert.equal(typeof v, "number");
}

// ordem certa entre anos: com texto "MM/AAAA" 01/2027 viria antes de 10/2026
const chaves = Object.keys(mesesNormalizados([{ mes: "01/2027", partidas: 1 }, { mes: "10/2026", partidas: 1 }])).sort();
assert.deepEqual(chaves, ["2026-10", "2027-01"]);
assert.equal(mesCurto("2026-10"), "10/26");

// últimos 3 meses: o atual e os dois anteriores, inclusive na virada de ano
assert.deepEqual(ultimosMeses(3, new Date(2026, 10, 17)), ["2026-11", "2026-10", "2026-09"]);
assert.deepEqual(ultimosMeses(3, new Date(2027, 0, 5)), ["2027-01", "2026-12", "2026-11"]);
assert.deepEqual(ultimosMeses(3, new Date(2026, 2, 31)), ["2026-03", "2026-02", "2026-01"]);   // dia 31 não pula fevereiro
assert.equal(ultimosMeses(3).length, 3);

// "há quanto tempo" do último login (formato do EMAC e ISO); data ruim ou no futuro não inventa nada
const ref = new Date(2026, 10, 17, 12, 0);
assert.equal(haQuanto("17/11/2026 11:59", ref), "agora");
assert.equal(haQuanto("17/11/2026 11:30", ref), "há 30 min");
assert.equal(haQuanto("17/11/2026 04:55", ref), "há 7 h");
assert.equal(haQuanto("16/11/2026 11:00", ref), "há 1 dia");
assert.equal(haQuanto("12/11/2026 04:55", ref), "há 5 dias");
assert.equal(haQuanto("2026-11-10T09:00:00", ref), "há 7 dias");
assert.equal(haQuanto("15/09/2026 01:32", ref), "há 2 meses");
for (const ruim of [null, undefined, "", "N/A", "31/02/9999x", "18/11/2026 12:00"]) assert.equal(haQuanto(ruim, ref), null, String(ruim));

console.log("meses: tudo certo");
