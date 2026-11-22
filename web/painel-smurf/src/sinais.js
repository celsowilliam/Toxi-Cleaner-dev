import { analisarHardware, gruposRuidReais } from "./comparativo.js";
import { explicarCruzamento, normalizar } from "./cruzamento.js";

// Sinais de smurf, na ordem em que a staff analisa (método do Bobkov): voz, com quem/quando joga, hardware, ligação no
// EMAC, conta nova com vitória alta e histórico. SEM NOTA: cada sinal diz o que foi visto e o quanto pesa; quem decide é a
// staff. Função pura (testada em exemplos/testar-sinais.mjs).
//
// nivel: "forte" (aponta a mesma pessoa), "atencao" (precisa olhar), "fraco" (combina, não prova),
//        "nenhum" (olhado, nada encontrado), "sem_dado" (não deu para olhar ainda).
export const NIVEIS = {
  forte: "Forte", atencao: "Atenção", fraco: "Fraco", nenhum: "Nada encontrado", sem_dado: "Sem dado",
};
export const REGRA_CONTA_NOVA = { maxPartidas: 100, minVitoriaPct: 60 };

const lista = (v) => (Array.isArray(v) ? v : []);
const qtd = (v) => (Array.isArray(v) ? v.length : Number(v) || 0);
const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;

function sinalVoz(par) {
  if (!par || par.comparar) {
    return { id: "voz", titulo: "Voz", nivel: "sem_dado", resumo: "Contas digitadas à mão: o EMAC não pareou estas contas pela voz.", linhas: [] };
  }
  const sim = typeof par.similaridade === "number" ? ` (similaridade ${par.similaridade.toFixed(3)})` : "";
  return {
    id: "voz", titulo: "Voz", nivel: "atencao",
    resumo: `O EMAC juntou as duas contas pela voz${sim}.`,
    linhas: ["É o primeiro sinal da análise: ouça as duas vozes antes de decidir."],
    acao: { tipo: "link", href: "https://ac.gcsys.ws/panel/smurfs", rotulo: "Ouvir no EMAC" },
  };
}

function sinalPartidas(cruz, podeCruzar, motivo) {
  const base = { id: "partidas", titulo: "Jogam juntos?" };
  if (!cruz || cruz.fase === "ocioso") {
    return { ...base, nivel: "sem_dado", resumo: "Ainda não verificado nas partidas dos últimos 3 meses.", linhas: [],
             acao: { tipo: "cruzar", rotulo: "Verificar agora", desligado: !podeCruzar, motivo } };
  }
  if (cruz.fase === "buscando") return { ...base, nivel: "sem_dado", carregando: true, resumo: cruz.mensagem || "Lendo as partidas...", linhas: [] };
  if (cruz.fase === "erro") {
    return { ...base, nivel: "sem_dado", resumo: cruz.mensagem || "Não deu para ler as partidas.", linhas: [],
             acao: { tipo: "cruzar", rotulo: "Tentar de novo", desligado: !podeCruzar, motivo } };
  }
  const r = normalizar(cruz.resultado);
  let seq = 0, sobre = 0, ate = 0, lidas = 0;
  for (const p of r.pares) {
    seq += lista(p.sequencias).length;
    sobre += lista(p.sobrepostas).length;
    ate = Math.max(ate, ...lista(p.sequencias).map((s) => Number(s.intervalo_min) || 0));
    lidas += (Number(p.total_a) || 0) + (Number(p.total_b) || 0);
  }
  if (!lidas) lidas = r.contas.reduce((s, L) => s + lista(r.partidas?.[L]).length, 0);
  const escopo = lidas ? `nas ${lidas} partidas lidas (3 meses, segundo a GC)` : "nas partidas lidas (3 meses, segundo a GC)";
  const linhas = explicarCruzamento(r);      // de onde vêm os dados, a regra e cada caso (data, conta, horário, partida)
  if (seq) {
    return { ...base, nivel: "forte", linhas,
             resumo: `${plural(seq, "troca", "trocas")} de conta em até ${Math.ceil(Math.max(ate, 1))} min ${escopo}: uma termina e a outra começa, como a mesma pessoa revezando.` };
  }
  if (sobre) {
    return { ...base, nivel: "atencao", linhas,
             resumo: `${plural(sobre, "partida", "partidas")} ao mesmo tempo ${escopo}: duas pessoas jogando (indica compartilhamento, não a mesma pessoa).` };
  }
  if (lidas) {
    return { ...base, nivel: "fraco", linhas,
             resumo: `Nunca ao mesmo tempo nem em troca rápida ${escopo}. Combina com uma pessoa só, mas não prova.` };
  }
  return { ...base, nivel: "sem_dado", resumo: "Nenhuma partida no período para comparar.", linhas: [] };
}

function sinalHardware(par, letras, contas) {
  const base = { id: "hardware", titulo: "Hardware (HWID)" };
  const lidas = letras.filter((L) => contas?.[L]?.emac);
  if (lidas.length < 2) return { ...base, nivel: "sem_dado", resumo: "Precisa do EMAC de pelo menos duas contas.", linhas: [] };
  const ruid = gruposRuidReais(letras, contas);
  const hw = analisarHardware(letras, contas);
  const linhas = [];
  for (const g of ruid) linhas.push(`RUID igual: ${g.join(" = ")}`);
  if (hw.emComum.length) linhas.push(`Em comum: ${hw.emComum.map((t) => `${t.rotulo} (${t.n})`).join(", ")}`);
  if (par && !par.comparar) linhas.push(`Pareamento do EMAC: HWID ${par.mesmo_hwid ? "igual" : "diferente"} · IP ${par.mesmo_ip ? "igual" : "diferente"}`);
  linhas.push("Valores genéricos de fábrica (\"Default string\", serial zerado) não contam.");
  if (ruid.length || hw.emComum.length >= 2) {
    return { ...base, nivel: "forte", linhas,
             resumo: ruid.length ? "Mesmo computador: o RUID se repete entre as contas." : `${hw.emComum.length} tipos de peça em comum entre as contas.` };
  }
  if (hw.emComum.length === 1 || (par && !par.comparar && par.mesmo_hwid)) {
    return { ...base, nivel: "atencao", linhas, resumo: "Algum hardware em comum, mas pouco para afirmar o mesmo PC." };
  }
  return { ...base, nivel: "nenhum", linhas, resumo: "Nenhuma peça em comum entre as contas." };
}

function sinalLigadas(letras, steams, contas) {
  const base = { id: "ligadas", titulo: "Ligadas no EMAC" };
  const lidas = letras.filter((L) => contas?.[L]?.emac);
  if (!lidas.length) return { ...base, nivel: "sem_dado", resumo: "EMAC ainda não lido.", linhas: [] };
  const linhas = [];
  letras.forEach((X) => {
    const ligadas = new Set(lista(contas?.[X]?.emac?.contas).map((c) => String((c && typeof c === "object" ? c.steam : c) ?? "")));
    letras.forEach((Y, j) => { if (X !== Y && steams[j] && ligadas.has(String(steams[j]))) linhas.push(`O EMAC lista ${Y} entre as contas ligadas de ${X}.`); });
  });
  if (linhas.length) return { ...base, nivel: "forte", resumo: "O próprio EMAC já liga estas contas.", linhas };
  return { ...base, nivel: lidas.length === letras.length ? "nenhum" : "sem_dado",
           resumo: lidas.length === letras.length ? "Nenhuma conta aparece na lista de ligadas da outra." : "Falta ler o EMAC de alguma conta.", linhas: [] };
}

function sinalContaNova(letras, contas) {
  const base = { id: "conta_nova", titulo: "Conta nova com vitória alta" };
  const linhas = [], marcadas = [];
  for (const L of letras) {
    const p = contas?.[L]?.perfil_publico;
    if (!p || p.lobby_partidas == null) continue;
    const total = Number(p.lobby_partidas), vit = Number(p.vitorias);
    const pct = total > 0 && Number.isFinite(vit) ? Math.round((vit * 100) / total) : null;
    linhas.push(`${L}: ${plural(total, "partida", "partidas")}${pct != null ? ` · ${pct}% de vitória` : ""}`);
    if (total < REGRA_CONTA_NOVA.maxPartidas && pct != null && pct >= REGRA_CONTA_NOVA.minVitoriaPct) marcadas.push(L);
  }
  if (!linhas.length) return { ...base, nivel: "sem_dado", resumo: "Lobby da GC ainda não lido.", linhas: [] };
  const regra = `menos de ${REGRA_CONTA_NOVA.maxPartidas} partidas e ${REGRA_CONTA_NOVA.minVitoriaPct}% ou mais de vitória`;
  if (marcadas.length) return { ...base, nivel: "atencao", resumo: `${marcadas.join(", ")}: ${regra}. Difícil de defender.`, linhas };
  return { ...base, nivel: "nenhum", resumo: `Nenhuma conta com ${regra}.`, linhas };
}

function sinalHistorico(letras, contas) {
  const base = { id: "historico", titulo: "Histórico na GC" };
  const linhas = [];
  let lidos = 0, banidas = 0;
  for (const L of letras) {
    const a = contas?.[L]?.admin;
    if (!a) continue;
    lidos += 1;
    if (a.banido === true) { banidas += 1; linhas.push(`${L} já está banida${a.motivo_ban ? `: ${a.motivo_ban}` : ""}.`); }
    const p = qtd(a.punicoes), o = qtd(a.observacoes);
    if (p || o) linhas.push(`${L}: ${plural(p, "punição", "punições")} · ${plural(o, "observação", "observações")}`);
  }
  if (!lidos) return { ...base, nivel: "sem_dado", resumo: "Admin GC ainda não lido.", linhas: [] };
  if (banidas) return { ...base, nivel: "atencao", resumo: `${plural(banidas, "conta já banida", "contas já banidas")}.`, linhas };
  if (linhas.length) return { ...base, nivel: "atencao", resumo: "Há punições ou observações registradas.", linhas };
  return { ...base, nivel: "nenhum", resumo: "Sem bans, punições nem observações.", linhas };
}

export function montarSinais({ par, letras, steams, contas, cruz, podeCruzar = false, motivo = "" }) {
  return [
    sinalVoz(par),
    sinalPartidas(cruz, podeCruzar, motivo),
    sinalHardware(par, letras, contas),
    sinalLigadas(letras, steams, contas),
    sinalContaNova(letras, contas),
    sinalHistorico(letras, contas),
  ];
}

export function resumoSinais(sinais) {
  const c = (n) => sinais.filter((s) => s.nivel === n).length;
  return { forte: c("forte"), atencao: c("atencao"), fraco: c("fraco"), sem_dado: c("sem_dado") };
}
