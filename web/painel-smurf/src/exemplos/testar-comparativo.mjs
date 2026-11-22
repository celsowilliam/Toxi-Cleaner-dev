// Roda com: node src/exemplos/testar-comparativo.mjs
import assert from "node:assert/strict";
import { mesesDeTexto, montarCabecalhos, montarLinhas } from "../comparativo.js";

const hw = (pares) => Object.fromEntries(Object.entries(pares).map(([t, vs]) => [t, vs.map((v) => (typeof v === "string" ? { valor: v, generico: false } : v))]));
const emac = (extra) => ({ nick: "n", nome_steam: "", level: 13, tipo_conta: "Free", gc_id: "1", ultimo_login: "12/11/2026 04:55", n_hwids: 2, n_ips: 1,
  n_contas: 1, system_uuid: "{AA}", system_uuid_generico: false, hardware: {}, pcs: [], ...extra });
const adm = (extra) => ({ banido: false, ja_foi_banido: false, punicoes: [], observacoes: [], partidas_por_mes: [], membro_desde: "",
  horas_steam: "", verificado: false, assinatura: "Não", ...extra });
const conta = (e, admin = adm({})) => ({ emac: e, perfil_publico: { lobby_partidas: 10, vitorias: 5, derrotas: 5, em_partida: false }, admin, falhas: [] });
const todas = (g) => g.flatMap((x) => x.linhas);
const achar = (g, rotulo) => todas(g).find((l) => l.rotulo === rotulo);
const pc = (cpu, gpu, windows, nome) => ({ cpu, gpu, ram: "16 GB", windows, nome, data: "x" });

const A = conta(emac({ nick: "Principal", nome_steam: "Droga Bololo", tempo_steam: "3 anos", system_uuid: "{AA}",
  hardware: hw({ WINDOWS: ["w1", "w2"], HDD: ["h1", "h2", "h3"], RAM: [{ valor: "ram (Serial: 00000000)", generico: true }] }),
  pcs: [pc("Intel i5-12400F", "RTX 3060", "Windows 10 Pro", "DESKTOP-AB12"), pc("Intel i5-12400F", "GTX 1050", "Windows 10 Pro", "PC")] }),
  adm({ membro_desde: "2026-09-02 16:35:15", horas_steam: "1.234", verificado: true, assinatura: "Premium",
        partidas_por_mes: [{ mes: "09/2026", partidas: 22 }, { mes: "10/2026", partidas: 46 }, { mes: "11/2026", partidas: 14 }] }));
const B = conta(emac({ nick: "Smurf", tempo_steam: "2 meses", system_uuid: "{aa}",
  hardware: hw({ WINDOWS: ["W1"], HDD: ["H1"], RAM: [{ valor: "ram (Serial: 00000000)", generico: true }] }),
  pcs: [pc("Intel i5-12400F", "RTX 3060", "Windows 11 Home", "PC")] }),
  adm({ banido: true, motivo_ban: "Smurf", punicoes: [{}], partidas_por_mes: [{ mes: "09/2026", partidas: 38 }] }));
const g = montarLinhas({ letras: ["A", "B"], steams: ["1", "2"], contas: { A, B }, buscando: false });

// ordem: o que a staff olha primeiro
assert.deepEqual(g.map((x) => x.titulo), ["Conta", "Situação na GC", "Atividade", "Computador", "Outras peças e identificadores"]);
assert.deepEqual(g[0].linhas.map((l) => l.rotulo), ["Criada na Steam", "Criada na GC", "Horas na Steam (CS)", "Verificada", "Assinatura"]);

// conta: criação na Steam (nova = atenção), criação na GC, horas, verificado, assinatura
const steam = achar(g, "Criada na Steam").celulas;
assert.equal(steam[0].texto, "3 anos"); assert.equal(steam[0].tom, undefined);
assert.equal(steam[1].texto, "2 meses"); assert.equal(steam[1].tom, "aviso"); assert.equal(steam[1].extra, "conta Steam nova");
assert.equal(achar(g, "Criada na GC").celulas[0].texto, "02/09/2026");
assert.equal(achar(g, "Criada na GC").celulas[1].texto, "não mostrado");
assert.equal(achar(g, "Horas na Steam (CS)").celulas[0].texto, "1.234");
assert.deepEqual(achar(g, "Verificada").celulas.map((c) => c.texto), ["Sim", "Não"]);
assert.deepEqual(achar(g, "Assinatura").celulas.map((c) => c.texto), ["Premium", "Não tem"]);

// situação
const ban = achar(g, "Banimento").celulas;
assert.equal(ban[0].texto, "Não banida"); assert.equal(ban[1].tom, "ruim"); assert.equal(ban[1].extra, "Smurf");
assert.equal(achar(g, "Punições").celulas[1].tom, "aviso");

// atividade: 3 meses do mais antigo ao mais novo, com escala comum
const meses = achar(g, "Partidas nos últimos 3 meses").celulas;
assert.equal(meses[0].meses.length, 3); assert.equal(meses[0].texto, "82 no total");
assert.equal(Math.max(...meses.flatMap((c) => c.meses.map((m) => m.pct))), 100);

// computador: CPU igual bate; GPU só a que repete; nome de PC de fábrica ("PC") não bate
const cpu = achar(g, "Processador (CPU)").celulas;
assert.deepEqual(cpu.map((c) => c.bate), [true, true]); assert.equal(cpu[0].valores.length, 1);   // repetido some
const gpu = achar(g, "Placa de vídeo (GPU)").celulas;
assert.deepEqual(gpu[0].valores.map((v) => v.bate), [true, false]);
const nomePc = achar(g, "Nome do PC").celulas;
assert.deepEqual(nomePc.map((c) => !!c.bate), [false, false]);
assert.equal(achar(g, "Windows (versão)").celulas[0].bate, false);
const winId = achar(g, "Windows (instalação)").celulas;                  // instalação do Windows (HWID): w1 = W1
assert.deepEqual(winId.map((c) => c.bate), [true, true]); assert.equal(winId[0].texto, "1 em comum");

// outras peças: RUID (sem diferenciar caixa), resumo das peças em comum; genérico de fábrica não conta; detalhe recolhido
assert.deepEqual(achar(g, "RUID").celulas.map((c) => !!c.bate), [true, true]);
assert.deepEqual(achar(g, "Peças em comum").celulas.map((c) => c.texto), ["Disco 1", "Disco 1"]);
const ram = achar(g, "Memória RAM");
assert.equal(ram.oculta, true); assert.deepEqual(ram.celulas.map((c) => !!c.bate), [false, false]);

// cabeçalho: nick, nome na Steam, banida
const cab = montarCabecalhos({ letras: ["A", "B"], steams: ["1", "2"], contas: { A, B } });
assert.equal(cab[0].nomeSteam, "Droga Bololo"); assert.equal(cab[1].banida, true);

// "2 meses", "15 dias", "3 anos"
assert.equal(mesesDeTexto("2 meses"), 2); assert.equal(mesesDeTexto("3 anos"), 36); assert.equal(Math.round(mesesDeTexto("15 dias") * 10), 5);
assert.equal(mesesDeTexto("Não informado"), null);

// bloco que não leu: aviso; ainda lendo: carregando; nada lido: não quebra; servidor antigo (sem pcs/hardware) também não
const semAdmin = { ...A, admin: null, falhas: ["admin"] };
assert.equal(achar(montarLinhas({ letras: ["A"], steams: ["1"], contas: { A: semAdmin }, buscando: false }), "Punições").celulas[0].tom, "aviso");
assert.equal(achar(montarLinhas({ letras: ["A"], steams: ["1"], contas: { A: { ...A, admin: undefined, falhas: [] } }, buscando: true }), "Punições").celulas[0].carregando, true);
assert.doesNotThrow(() => montarLinhas({ letras: ["A", "B"], steams: [null, null], contas: {}, buscando: true }));
const velho = { A: conta({ ...emac({}), hardware: undefined, pcs: undefined }), B: conta({ ...emac({}), hardware: undefined, pcs: undefined }) };
assert.doesNotThrow(() => montarLinhas({ letras: ["A", "B"], steams: ["1", "2"], contas: velho, buscando: false }));
assert.equal(achar(montarLinhas({ letras: ["A", "B"], steams: ["1", "2"], contas: velho, buscando: false }), "Processador (CPU)").celulas[0].texto, "o EMAC não mostrou");
console.log("comparativo: tudo certo");
