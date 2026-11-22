import { haQuanto, mesesNormalizados, quando, ultimosMeses, mesCurto } from "./formato.js";

// Ficha comparativa (uma coluna por conta), na ordem do que a staff olha primeiro: conta (criação na Steam e na GC, horas,
// verificado, assinatura), situação (bans e punições), atividade (partidas dos 3 meses), computador (CPU, GPU, Windows,
// nome do PC) e as outras peças. Função pura (testada em exemplos/testar-comparativo.mjs).
//
// Célula: { texto, extra?, tom?, bate?, copiar?, mono? }  ·  lista: { valores: [{texto, bate}], ... }  ·  meses: { meses: [...] }
// `bate` = o mesmo valor aparece em outra conta. `tom`: "ruim" (banida), "aviso" (atenção), "ok", "mudo" (sem dado).
const ORDEM_HARDWARE = ["WINDOWS", "GPU", "MOTHERBOARD", "HDD", "RAM", "MONITOR", "TPM EK SHA256", "PC", "ANTI-SPOOFER"];
export const ROTULO_HARDWARE = {
  WINDOWS: "Windows (instalação)", GPU: "Placa de vídeo", MOTHERBOARD: "Placa-mãe", HDD: "Disco", RAM: "Memória RAM",
  MONITOR: "Monitor", "TPM EK SHA256": "TPM", PC: "Nome do PC", "ANTI-SPOOFER": "Anti-spoofer",
};
// nomes de PC de fábrica: aparecem, mas não contam como igual (mesma lista do Scanner)
const PCS_GENERICOS = new Set(["PC", "USER-PC", "ADMIN-PC", "DESKTOP", "COMPUTER", "WINDOWS", "HOME-PC", "USUARIO-PC", "USER",
  "ADMIN", "MYPC", "MEU-PC", "GAMER", "PC-GAMER"]);

const vazio = { texto: "—", tom: "mudo" };
const norm = (v) => String(v ?? "").trim().toLowerCase();
const item = (x) => (typeof x === "string" ? { valor: x, generico: false } : { valor: String(x?.valor ?? ""), generico: !!x?.generico });

function celulaDeBloco(conta, bloco, buscando, fazer) {
  const falhou = Array.isArray(conta?.falhas) && conta.falhas.includes(bloco);
  const valor = conta?.[bloco];
  if (valor == null && buscando && !falhou) return { texto: "…", tom: "mudo", carregando: true };
  if (valor == null) return { texto: "não leu", tom: "aviso" };
  return fazer(valor);
}

// "2 meses", "15 dias", "3 anos" -> meses aproximados (null se não der para ler)
export function mesesDeTexto(t) {
  const s = norm(t);
  const m = /(\d+)\s*(dia|semana|m[eê]s|mes|ano)/.exec(s);
  if (!m) return null;
  const n = Number(m[1]);
  if (m[2].startsWith("dia")) return n / 30;
  if (m[2].startsWith("semana")) return n / 4.3;
  if (m[2].startsWith("ano")) return n * 12;
  return n;
}
export const CONTA_NOVA_MESES = 6;

const dataCurta = (t) => {
  const s = String(t ?? "").trim();
  const iso = /^(\d{4})-(\d{2})-(\d{2})/.exec(s);
  if (iso) return `${iso[3]}/${iso[2]}/${iso[1]}`;
  const br = /^(\d{2}\/\d{2}\/\d{4})/.exec(s);
  return br ? br[1] : s;
};

// Hardware de todas as contas: por tipo, as listas e quantas contas têm cada valor (só valores não genéricos contam).
export function analisarHardware(letras, contas) {
  const tipos = [...new Set(letras.flatMap((L) => Object.keys(contas?.[L]?.emac?.hardware || {})))];
  tipos.sort((a, b) => {
    const ia = ORDEM_HARDWARE.indexOf(a), ib = ORDEM_HARDWARE.indexOf(b);
    return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b);
  });
  const porTipo = {};
  for (const tipo of tipos) {
    const listas = letras.map((L) => (contas?.[L]?.emac?.hardware?.[tipo] || []).map(item).filter((x) => x.valor));
    const contagem = {};
    listas.forEach((l) => new Set(l.filter((x) => !x.generico).map((x) => norm(x.valor))).forEach((v) => { contagem[v] = (contagem[v] || 0) + 1; }));
    porTipo[tipo] = { listas, contagem };
  }
  const emComum = tipos.map((tipo) => ({ tipo, rotulo: ROTULO_HARDWARE[tipo] || tipo,
    n: Object.values(porTipo[tipo].contagem).filter((k) => k > 1).length })).filter((t) => t.n > 0);
  return { tipos, porTipo, emComum };
}

// RUID igual entre contas, ignorando o genérico de fábrica: [["A","B"], ...]
export function gruposRuidReais(letras, contas) {
  const por = new Map();
  for (const L of letras) {
    const e = contas?.[L]?.emac;
    if (!e?.system_uuid || e.system_uuid_generico) continue;
    const k = norm(e.system_uuid);
    por.set(k, [...(por.get(k) || []), L]);
  }
  return [...por.values()].filter((g) => g.length > 1);
}

// Identificação de cada coluna (vai no cabeçalho, não em linhas)
export function montarCabecalhos({ letras, steams, contas }) {
  return letras.map((L, i) => {
    const e = contas?.[L]?.emac;
    return { letra: L, nick: e?.nick || `Conta ${L}`, nomeSteam: e?.nome_steam || "", level: e?.level ?? "", tipo: e?.tipo_conta || "",
             steam: steams[i] || "", gc: e?.gc_id ? String(e.gc_id) : "", banida: contas?.[L]?.admin?.banido === true };
  });
}

// Uma linha de lista (CPU, GPU...): valores distintos de cada conta e o que se repete entre elas
function linhaLista(rotulo, letras, contas, buscando, valoresDe, generico = () => false) {
  const listas = letras.map((L) => {
    const e = contas?.[L]?.emac;
    return e ? [...new Set(valoresDe(e).map((v) => String(v ?? "").trim()).filter(Boolean))] : null;
  });
  const contagem = {};
  listas.forEach((l) => new Set((l || []).filter((v) => !generico(v)).map(norm)).forEach((v) => { contagem[v] = (contagem[v] || 0) + 1; }));
  return {
    rotulo, lista: true,
    celulas: listas.map((l, i) => {
      if (l == null) return celulaDeBloco(contas?.[letras[i]], "emac", buscando, () => vazio);
      if (!l.length) return { texto: "o EMAC não mostrou", tom: "mudo" };
      const valores = l.map((v) => ({ texto: v, bate: !generico(v) && contagem[norm(v)] > 1 }));
      return { texto: valores[0].texto, valores, bate: valores.some((v) => v.bate) };
    }),
  };
}

export function montarLinhas({ letras, steams, contas, buscando }) {
  const c = (L) => contas?.[L];
  const emac = (fazer) => letras.map((L) => celulaDeBloco(c(L), "emac", buscando, fazer));
  const lobby = (fazer) => letras.map((L) => celulaDeBloco(c(L), "perfil_publico", buscando, fazer));
  const admin = (fazer) => letras.map((L) => celulaDeBloco(c(L), "admin", buscando, fazer));
  const n = (v) => (v == null || v === "" ? "—" : String(v));
  const grupos = [];
  const grupo = (titulo, descricao, linhas) => grupos.push({ titulo, descricao, linhas: linhas.filter(Boolean) });

  // 1) Conta: criação, horas, verificado, assinatura
  grupo("Conta", "Quando foi criada e quanto já jogou", [
    { rotulo: "Criada na Steam", celulas: emac((e) => {
      if (!e.tempo_steam) return { texto: "o EMAC não mostrou", tom: "mudo" };
      const m = mesesDeTexto(e.tempo_steam);
      return { texto: e.tempo_steam, extra: m != null && m < CONTA_NOVA_MESES ? "conta Steam nova" : "", tom: m != null && m < CONTA_NOVA_MESES ? "aviso" : undefined };
    }) },
    { rotulo: "Criada na GC", celulas: letras.map((L) => {
      const data = c(L)?.admin?.membro_desde || c(L)?.emac?.registrado_em;
      if (data) return { texto: dataCurta(data), extra: haQuanto(data) || "" };
      return c(L)?.admin || c(L)?.emac ? { texto: "não mostrado", tom: "mudo" } : celulaDeBloco(c(L), "admin", buscando, () => vazio);
    }) },
    { rotulo: "Horas na Steam (CS)", celulas: letras.map((L) => {
      const h = c(L)?.admin?.horas_steam || c(L)?.emac?.horas_cs;
      if (h) return { texto: h };
      return c(L)?.admin || c(L)?.emac ? { texto: "não informado", tom: "mudo" } : celulaDeBloco(c(L), "admin", buscando, () => vazio);
    }) },
    { rotulo: "Verificada", celulas: admin((a) => (a.verificado ? { texto: "Sim", tom: "ok" } : { texto: "Não" })) },
    { rotulo: "Assinatura", celulas: admin((a) => (a.assinatura && a.assinatura !== "Não" ? { texto: a.assinatura, tom: "ok" } : { texto: "Não tem" })) },
  ]);

  // 2) Situação na GC
  grupo("Situação na GC", "Banimentos e punições", [
    { rotulo: "Banimento", celulas: admin((a) => (a.banido === true ? { texto: "Banida", tom: "ruim", extra: a.motivo_ban || "" }
      : { texto: "Não banida", extra: a.ja_foi_banido ? "já foi banida antes" : "" })) },
    { rotulo: "Punições", celulas: admin((a) => {
      const p = Array.isArray(a.punicoes) ? a.punicoes.length : null;
      return { texto: n(p), tom: p > 0 ? "aviso" : undefined };
    }) },
    { rotulo: "Observações", celulas: admin((a) => ({ texto: n(Array.isArray(a.observacoes) ? a.observacoes.length : null) })) },
  ]);

  // 3) Atividade: partidas dos últimos 3 meses primeiro
  const meses = ultimosMeses(3).slice().reverse();
  const porConta = letras.map((L) => mesesNormalizados(c(L)?.admin?.partidas_por_mes));
  const maximo = Math.max(1, ...porConta.flatMap((pm) => meses.map((m) => pm[m] || 0)));
  grupo("Atividade", "Partidas e acesso", [
    { rotulo: "Partidas nos últimos 3 meses", celulas: admin((_, i) => null).map((cel, i) => (cel?.tom === "aviso" || cel?.carregando ? cel : {
      meses: meses.map((m) => ({ mes: mesCurto(m), n: porConta[i][m] || 0, pct: Math.round(((porConta[i][m] || 0) * 100) / maximo) })),
      texto: `${meses.reduce((s, m) => s + (porConta[i][m] || 0), 0)} no total`,
    })) },
    { rotulo: "Partidas no lobby", celulas: lobby((p) => {
      const total = Number(p.lobby_partidas), vit = Number(p.vitorias);
      if (p.lobby_partidas == null) return vazio;
      const extra = p.vitorias == null ? "" : `${p.vitorias} vitórias${total > 0 && Number.isFinite(vit) ? ` (${Math.round((vit * 100) / total)}%)` : ""}`;
      return { texto: String(p.lobby_partidas), extra };
    }) },
    { rotulo: "Último login", celulas: emac((e) => {
      const rel = haQuanto(e.ultimo_login);
      return e.ultimo_login ? { texto: rel || quando(e.ultimo_login), extra: rel ? quando(e.ultimo_login) : "" } : vazio;
    }) },
  ]);

  // 4) Computador: CPU, GPU, Windows, nome do PC (da tabela de PCs do EMAC) e a instalação do Windows (HWID)
  const hw = analisarHardware(letras, contas);
  const linhaHardware = (tipo, oculta = false) => {
    const { listas, contagem } = hw.porTipo[tipo];
    return {
      rotulo: ROTULO_HARDWARE[tipo] || tipo, hardware: true, oculta,
      celulas: listas.map((l, i) => {
        if (!l.length) return c(letras[i])?.emac ? vazio : celulaDeBloco(c(letras[i]), "emac", buscando, () => vazio);
        const valores = l.map((x) => ({ texto: x.valor, generico: x.generico, bate: !x.generico && contagem[norm(x.valor)] > 1 }));
        const comuns = valores.filter((v) => v.bate).length;
        return { texto: comuns ? `${comuns} em comum` : "nenhum em comum", bate: comuns > 0, hw: { total: l.length, comuns, valores } };
      }),
    };
  };
  grupo("Computador", "Peças principais e o Windows", [
    linhaLista("Processador (CPU)", letras, contas, buscando, (e) => (e.pcs || []).map((p) => p.cpu)),
    linhaLista("Placa de vídeo (GPU)", letras, contas, buscando, (e) => (e.pcs || []).map((p) => p.gpu)),
    linhaLista("Windows (versão)", letras, contas, buscando, (e) => (e.pcs || []).map((p) => p.windows)),
    linhaLista("Nome do PC", letras, contas, buscando, (e) => (e.pcs || []).map((p) => p.nome), (v) => PCS_GENERICOS.has(String(v).trim().toUpperCase())),
    hw.porTipo.WINDOWS ? linhaHardware("WINDOWS") : null,
  ]);

  // 5) Peças e identificadores: RUID e um resumo das outras peças (o detalhe por peça fica recolhido)
  const ruids = letras.map((L) => (c(L)?.emac?.system_uuid_generico ? "" : norm(c(L)?.emac?.system_uuid)));
  const outras = hw.tipos.filter((t) => t !== "WINDOWS");
  grupo("Outras peças e identificadores", "Nem sempre aparecem, mas quando batem pesam", [
    { rotulo: "RUID", celulas: emac((e) => (e.system_uuid ? { texto: e.system_uuid, mono: true, copiar: e.system_uuid, extra: e.system_uuid_generico ? "genérico de fábrica: não conta" : "" } : vazio))
        .map((cel, i) => (ruids[i] && ruids.filter((x) => x === ruids[i]).length > 1 ? { ...cel, bate: true } : cel)) },
    outras.length ? { rotulo: "Peças em comum", celulas: letras.map((L, i) => {
      if (!c(L)?.emac) return celulaDeBloco(c(L), "emac", buscando, () => vazio);
      const iguais = outras.map((t) => {
        const { listas, contagem } = hw.porTipo[t];
        const k = listas[i].filter((x) => !x.generico && contagem[norm(x.valor)] > 1).length;
        return k ? `${ROTULO_HARDWARE[t] || t} ${k}` : null;
      }).filter(Boolean);
      return iguais.length ? { texto: iguais.join(" · "), bate: true } : { texto: "nenhuma", tom: "mudo" };
    }) } : null,
    { rotulo: "HWIDs · IPs · Contas ligadas", celulas: emac((e) => ({ texto: `${n(e.n_hwids)} · ${n(e.n_ips)} · ${n(e.n_contas)}` })) },
    ...outras.map((t) => linhaHardware(t, true)),
  ]);

  return grupos.filter((g) => g.linhas.length);
}
