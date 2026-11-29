import type { ClienteApi } from "../api";
import { useCliente } from "../contexto";
import { lerPendentes } from "../punir/TelaIncertas";
import { RespostaEstranha, mensagemErro, useLeituraDaChave } from "../reports/dados";
import { smurf } from "../smurf/dados";
import { toxicidade } from "../toxi/dados";

// Início, SÓ LEITURA: três contagens. Número só aparece quando a fonte foi lida por inteiro; qualquer outra coisa é
// "não consegui ler" (nunca zero no lugar do que não se sabe).

type Contador = { titulo: string; href: string; ler: (c: ClienteApi) => Promise<number>; semLeitura?: string };

const CONTADORES: Contador[] = [
  {
    titulo: "Reports em revisão manual", href: "#/toxi/revisao",
    // toxicidade_dia/fila responde 503 sem o CSV; caso_aberto/casos responderia lista vazia (um zero falso)
    // caso sem número legível continua em revisão: entra na contagem
    ler: async (c) => { const f = await toxicidade(c).fila(); return f.casos.length + f.semNumero; },
  },
  {
    titulo: "Pares de smurf na lista", href: "#/smurf/pares", semLeitura: "Sem busca pronta: busque em Pares do EMAC.",
    ler: async (c) => {
      const foto = await smurf(c).estadoPares();
      if (foto?.estado !== "pronto" || !Array.isArray(foto.pares)) throw new RespostaEstranha();
      return foto.pares.length;
    },
  },
  { titulo: "Ações incertas", href: "#/punir/incertas", ler: async (c) => (await lerPendentes(c)).length },
];

export default function TelaInicio() {
  const cliente = useCliente();
  return (
    <div className="tela-hist">
      {!cliente && <p className="aviso-fonte" role="status">Abra pelo app para ver os números.</p>}
      <div className="contadores">
        {CONTADORES.map((x) => <Cartao key={x.titulo} x={x} cliente={cliente} />)}
      </div>
    </div>
  );
}

function Cartao({ x, cliente }: { x: Contador; cliente: ClienteApi | null }) {
  const lido = useLeituraDaChave(cliente ? () => x.ler(cliente) : () => Promise.reject(new RespostaEstranha()), x.titulo, mensagemErro);
  const leu = !lido.carregando && !lido.erro && typeof lido.dados === "number";
  return (
    <a className="contador" href={x.href} aria-label={x.titulo}>
      <span className="texto-2">{x.titulo}</span>
      {lido.carregando ? <span className="texto-3">Lendo...</span>
        : leu ? <b>{lido.dados}</b>
        : <><span className="contador-erro">Não consegui ler</span>{x.semLeitura && <small className="texto-3">{x.semLeitura}</small>}</>}
    </a>
  );
}
