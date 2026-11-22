import type { Conta, FotoPar } from "./dados";

// Fichas das contas do par, lado a lado (A, B...). Só os campos do resumo: IP, e-mail e hardware ficam para as faixas
// e para o caso de smurf (passo 2). Bloco que não foi lido diz "Não consegui ler", nunca fica em branco.
const BLOCOS: Record<string, string> = { emac: "EMAC", admin: "Admin GC", perfil_publico: "Perfil público" };

type Linha = [string, unknown];

function texto(v: unknown): string {
  if (v === undefined || v === null || v === "") return "";
  return String(v);
}

function linhas(c: Conta): Linha[] {
  const e = c.emac ?? {};
  return [
    ["Conta GC", e.gc_id], ["Level", e.level], ["Tipo", e.tipo_conta], ["Nome Steam", e.nome_steam],
    ["Conta Steam", e.tempo_steam], ["Contas no EMAC", e.n_contas], ["Último login", e.ultimo_login],
  ];
}

export default function Ficha({ foto }: { foto: FotoPar }) {
  const contas = foto.contas ?? {};
  const letras = Object.keys(contas).sort();
  if (!letras.length) return null;
  return (
    <section className="fichas" aria-label="Contas">
      {letras.map((L) => {
        const c = contas[L];
        const banido = c.admin?.banido === true;
        const falhas = (c.falhas ?? []).map((f) => BLOCOS[f] ?? f);
        return (
          <div key={L} className={`ficha${banido ? " banida" : ""}`} aria-label={`Conta ${L}`}>
            <div className="ficha-topo">
              <span className="letra">{L}</span>
              <div>
                <b>{texto(c.emac?.nick) || (c.emac ? "Sem nick" : "Não consegui ler")}</b>
                <small className="mono">{c.steam}</small>
              </div>
              {c.admin ? (
                <span className={`selo ${banido ? "selo-perigo" : "selo-ok"}`}>{banido ? "Banida" : "Não banida"}</span>
              ) : (
                <span className="selo selo-neutro">Ban: não consegui ler</span>
              )}
            </div>
            {banido && texto(c.admin?.motivo_ban) && <p className="ficha-ban">{texto(c.admin?.motivo_ban)}</p>}
            <dl>
              {linhas(c).map(([rotulo, v]) => (
                <div key={rotulo} className="ficha-linha">
                  <dt>{rotulo}</dt>
                  <dd className={texto(v) ? "" : "texto-3"}>{texto(v) || "Não consegui ler"}</dd>
                </div>
              ))}
            </dl>
            {falhas.length > 0 && <p className="ficha-falha">Não consegui ler: {falhas.join(", ")}. Use o Reler na janela Clássica.</p>}
            {c.lido_em && <p className="texto-3 pequeno">Lido às {c.lido_em}</p>}
          </div>
        );
      })}
    </section>
  );
}
