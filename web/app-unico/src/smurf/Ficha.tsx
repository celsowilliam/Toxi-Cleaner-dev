import type { Conta, FotoPar } from "./dados";

// Comparação das contas do par, uma coluna por conta (A, B...), como o painel antigo: a conta, o computador e o hardware
// (HWID) com a data do último login de cada peça. O que aparece em mais de uma conta e não é genérico (serial de fábrica,
// "Default string") vem marcado "em comum". Bloco que não foi lido diz "Não consegui ler", nunca fica em branco.
const BLOCOS: Record<string, string> = { emac: "EMAC", admin: "Admin GC", perfil_publico: "Perfil público" };
const NAO_LI = "Não consegui ler";

type Registro = Record<string, unknown>;
type Peca = { valor: string; generico: boolean; primeiro: string; ultimo: string };

function texto(v: unknown): string {
  if (v === undefined || v === null || v === "") return "";
  return String(v);
}

const emacDe = (c: Conta): Registro => (c.emac ?? {}) as Registro;

function partidas(c: Conta): string {
  const p = (c.perfil_publico ?? {}) as Registro;
  const n = p.lobby_partidas, v = p.vitorias;
  if (typeof n !== "number") return "";
  return typeof v === "number" && n > 0 ? `${n} (${v} vitórias, ${Math.round((v * 100) / n)}%)` : String(n);
}

function pecas(c: Conta, tipo: string): Peca[] {
  const lista = (emacDe(c).hardware as Record<string, Registro[]> | undefined)?.[tipo];
  return (lista ?? []).map((x) => ({ valor: texto(x.valor), generico: x.generico === true, primeiro: texto(x.primeiro), ultimo: texto(x.ultimo) }));
}

const PCS: [string, string][] = [["Processador", "cpu"], ["Placa de vídeo", "gpu"], ["Memória (MB)", "ram"], ["Windows", "windows"], ["Nome do PC", "nome"]];
const pcs = (c: Conta, campo: string): string[] =>
  [...new Set(((emacDe(c).pcs as Registro[] | undefined) ?? []).map((p) => texto(p[campo])).filter(Boolean))];

/** valores (maiúsculos) que aparecem em 2 ou mais contas */
function comuns(porConta: string[][]): Set<string> {
  const conta = new Map<string, number>();
  porConta.forEach((vs) => new Set(vs.map((v) => v.toUpperCase())).forEach((v) => conta.set(v, (conta.get(v) ?? 0) + 1)));
  return new Set([...conta].filter(([, n]) => n > 1).map(([v]) => v));
}

export default function Ficha({ foto }: { foto: FotoPar }) {
  const contas = foto.contas ?? {};
  const letras = Object.keys(contas).sort();
  if (!letras.length) return null;
  const tipos = [...new Set(letras.flatMap((L) => Object.keys((emacDe(contas[L]).hardware as object | undefined) ?? {})))].sort();

  const linha = (rotulo: string, valor: (c: Conta) => unknown) => (
    <tr key={rotulo}>
      <th scope="row">{rotulo}</th>
      {letras.map((L) => {
        const v = texto(valor(contas[L]));
        return <td key={L} className={v ? "" : "texto-3"}>{v || NAO_LI}</td>;
      })}
    </tr>
  );

  return (
    <section className="fichas" aria-label="Contas">
      <div className="tabela-par">
        <table className="comparar-contas">
          <thead>
            <tr>
              <th scope="col"><span className="visualmente-oculto">Item</span></th>
              {letras.map((L) => {
                const c = contas[L];
                const banido = c.admin?.banido === true;
                return (
                  <th key={L} scope="col" className={banido ? "banida" : ""} aria-label={`Conta ${L}`}>
                    <span className="letra">{L}</span>
                    <b>{texto(c.emac?.nick) || (c.emac ? "Sem nick" : NAO_LI)}</b>
                    <small className="mono">{c.steam}</small>
                    {c.admin ? (
                      <span className={`selo ${banido ? "selo-perigo" : "selo-ok"}`}>{banido ? "Banida" : "Não banida"}</span>
                    ) : (
                      <span className="selo selo-neutro">Ban: não consegui ler</span>
                    )}
                    {banido && texto(c.admin?.motivo_ban) && <small className="ficha-ban">{texto(c.admin?.motivo_ban)}</small>}
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            <tr className="grupo"><th colSpan={letras.length + 1}>Conta</th></tr>
            {linha("Conta GC", (c) => emacDe(c).gc_id)}
            {linha("Level", (c) => emacDe(c).level)}
            {linha("Tipo", (c) => emacDe(c).tipo_conta)}
            {linha("Nome Steam", (c) => emacDe(c).nome_steam)}
            <tr>
              <th scope="row">E-mail</th>
              {letras.map((L) => {
                const e = texto(emacDe(contas[L]).email).toLowerCase();
                const igual = !!e && letras.filter((M) => texto(emacDe(contas[M]).email).toLowerCase() === e).length > 1;
                return (
                  <td key={L} className={e ? "" : "texto-3"}>
                    {e ? <span className={igual ? "em-comum" : ""}>{e}{igual && <span className="marca-comum"> em comum</span>}</span> : NAO_LI}
                  </td>
                );
              })}
            </tr>
            {linha("Conta Steam", (c) => emacDe(c).tempo_steam)}
            {linha("Contas no EMAC", (c) => emacDe(c).n_contas)}
            {linha("Último login da conta", (c) => emacDe(c).ultimo_login)}
            {linha("Partidas no lobby", partidas)}

            <tr className="grupo"><th colSpan={letras.length + 1}>Computador</th></tr>
            {PCS.map(([rotulo, campo]) => {
              const iguais = comuns(letras.map((L) => pcs(contas[L], campo)));
              return (
                <tr key={campo}>
                  <th scope="row">{rotulo}</th>
                  {letras.map((L) => {
                    const vs = pcs(contas[L], campo);
                    return (
                      <td key={L} className={vs.length ? "" : "texto-3"}>
                        {vs.length ? vs.map((v) => (
                          <div key={v} className={iguais.has(v.toUpperCase()) ? "em-comum" : ""}>{v}{iguais.has(v.toUpperCase()) && <span className="marca-comum"> em comum</span>}</div>
                        )) : NAO_LI}
                      </td>
                    );
                  })}
                </tr>
              );
            })}

            <tr className="grupo"><th colSpan={letras.length + 1}>Hardware (HWID) e último login em cada peça</th></tr>
            {tipos.length === 0 && <tr><td colSpan={letras.length + 1} className="texto-3">{NAO_LI}</td></tr>}
            {tipos.map((tipo) => {
              const iguais = comuns(letras.map((L) => pecas(contas[L], tipo).filter((p) => !p.generico).map((p) => p.valor)));
              return (
                <tr key={tipo}>
                  <th scope="row">{tipo}{iguais.size > 0 && <small className="marca-comum"> {iguais.size} em comum</small>}</th>
                  {letras.map((L) => {
                    const ps = pecas(contas[L], tipo);
                    return (
                      <td key={L} className={ps.length ? "" : "texto-3"}>
                        {ps.length ? ps.map((p) => {
                          const igual = !p.generico && iguais.has(p.valor.toUpperCase());
                          return (
                            <div key={p.valor} className={igual ? "em-comum" : ""}>
                              <span className="mono">{p.valor}</span>
                              {igual && <span className="marca-comum"> em comum</span>}
                              {p.generico && <span className="texto-3"> (genérico)</span>}
                              <small className="texto-3 bloco">último login: {p.ultimo || p.primeiro || "sem data"}</small>
                            </div>
                          );
                        }) : "—"}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {letras.map((L) => {
        const falhas = (contas[L].falhas ?? []).map((f) => BLOCOS[f] ?? f);
        return falhas.length ? <p key={L} className="ficha-falha">Conta {L}: não consegui ler {falhas.join(", ")}. Use o Reler na janela Clássica.</p> : null;
      })}
    </section>
  );
}
