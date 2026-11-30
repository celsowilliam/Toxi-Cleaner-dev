import { useMemo, useState } from "react";
import { LoaderCircle, RefreshCw } from "lucide-react";
import type { ClienteApi } from "../api";
import { useCliente } from "../contexto";
import Copiar from "../Copiar";
import { mensagemRegistros, registros } from "../punir/registros";
import { useLeituraDaChave } from "../reports/dados";

// Configurações > Garga (F8): o fim do log das punições (já com os segredos mascarados pelo app). Modo fantasma salvo,
// abrir a pasta dos logs e o código da equipe escrevem e seguem desligados.

export default function TelaGarga() {
  const cliente = useCliente();
  if (!cliente) return <p className="aviso-tela">Abra pelo app para ver as configurações.</p>;
  return <Garga cliente={cliente} />;
}

function Garga({ cliente }: { cliente: ClienteApi }) {
  const api = useMemo(() => registros(cliente), [cliente]);
  const [vez, setVez] = useState(0);
  const lido = useLeituraDaChave(() => api.log(200), `log|${vez}`, mensagemRegistros);
  return (
    <div className="tela-hist">
      <section className="detalhe fila-replay" aria-label="Preferências do Garga">
        <h3 className="hist-titulo">Preferências</h3>
        <div className="caso-decidir">
          <label className="marcar"><input type="checkbox" disabled />Modo fantasma ao abrir</label>
          <button type="button" className="botao" disabled>Abrir a pasta dos logs</button>
          <label>Código da equipe<input className="campo" type="password" disabled autoComplete="off" /></label>
          <button type="button" className="botao" disabled>Salvar o código</button>
        </div>
        <p className="texto-2 pequeno">Estas opções ainda estão desligadas no app novo: use o Clássico. Na tela de punição dá para pedir o navegador escondido.</p>
      </section>
      <section className="detalhe fila-replay" aria-label="Log das punições">
        <div className="detalhe-topo">
          <h3 className="hist-titulo">Log das punições</h3>
          <button type="button" className="botao" onClick={() => setVez((v) => v + 1)}><RefreshCw size={14} aria-hidden="true" />Ler de novo</button>
        </div>
        {lido.carregando ? <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo...</p>
          : lido.erro || !lido.dados ? <p className="faixa-erro" role="alert">{lido.erro ?? "Não consegui ler."}</p>
          : !lido.dados.existe ? <p className="texto-2">Ainda não há log neste PC.</p>
          : (
            <>
              <div><Copiar texto={lido.dados.texto} rotulo="Copiar o log" /></div>
              <pre className="texto-cru log-texto" tabIndex={0}>{lido.dados.texto}</pre>
            </>
          )}
      </section>
    </div>
  );
}
