import { useEffect, useMemo, useState } from "react";
import type { ClienteApi } from "../api";
import { useLeituraDaChave } from "../reports/dados";
import { mensagemPunir, punir, type Catalogo } from "./dados";
import { BotaoSimular, Simulacao, useSimulacao } from "./Simulacao";
import { useEscrita, VistaEscrita } from "./Escrita";
import { SEM_FANTASMA, useFantasma } from "../config/garga";
import { SelecaoMotivoBan, motivoBan } from "./MotivoBan";

// Punir a partir do par aberto no Smurf (F6, D2), como o Painel: principal e smurfs por LETRA. Nenhum Steam vai no
// pedido: só a marca do par que o app leu. "Não punir" é marcar "Não" no EMAC (só simulação).

const OPCOES = [
  ["punir", "Banir a smurf e punir a principal"],
  ["observacao", "Banir a smurf e só observação na principal (passou de 1 mês)"],
  ["sem", "Sem punir a principal (observação com o link das secundárias)"],
] as const;

export default function PunirPar({ cliente, marca, letras }: { cliente: ClienteApi; marca: string; letras: string[] }) {
  const api = useMemo(() => punir(cliente), [cliente]);
  const cat = useLeituraDaChave(() => api.catalogo(), "catalogo", mensagemPunir);
  if (cat.carregando) return <p className="texto-3">Lendo as opções...</p>;
  if (cat.erro || !cat.dados) return <p className="faixa-erro" role="alert">{cat.erro ?? "Não consegui ler as opções."}</p>;
  return <Par cliente={cliente} api={api} cat={cat.dados} marca={marca} letras={letras} />;
}

function Par({ cliente, api, cat, marca, letras }: {
  cliente: ClienteApi; api: ReturnType<typeof punir>; cat: Catalogo; marca: string; letras: string[];
}) {
  const fantasma = useFantasma(cliente);
  return (
    <>
      <label className="marcar"><input type="checkbox" checked={fantasma.invisivel} onChange={(e) => fantasma.mudar(e.target.checked)} />Navegador escondido</label>
      {fantasma.erro && <span className="texto-3 pequeno">{SEM_FANTASMA}</span>}
      <Decidir api={api} cat={cat} marca={marca} letras={letras} invisivel={fantasma.invisivel} />
      <Marcar cliente={cliente} marca={marca} invisivel={fantasma.invisivel} />
    </>
  );
}

function Decidir({ api, cat, marca, letras, invisivel }: {
  api: ReturnType<typeof punir>; cat: Catalogo; marca: string; letras: string[]; invisivel: boolean;
}) {
  const [opcao, setOpcao] = useState("");                  // nada vem escolhido: quem decide é o staff
  const [principal, setPrincipal] = useState("");
  const [smurfs, setSmurfs] = useState<string[]>([]);
  const [nivel, setNivel] = useState(cat.nivel_padrao);
  const [inativa, setInativa] = useState(false);
  const [admin, setAdmin] = useState(cat.admin_id);
  const [escolhidoBan, setEscolhidoBan] = useState("");
  const ban = motivoBan(cat, opcao === "sem" ? "smurf_sem_punicao" : "smurf", escolhidoBan);     // as três opções banem a smurf
  const { estado, descartar, simular } = useSimulacao(api);
  useEffect(() => { descartar(); }, [invisivel]);   // eslint-disable-line react-hooks/exhaustive-deps
  const falta = !opcao ? "Escolha o que fazer." : !principal ? "Escolha a conta principal."
    : !smurfs.length ? "Marque pelo menos uma smurf." : !/^\d{1,12}$/.test(admin.trim()) ? "Falta o seu ID de admin."
    : !ban ? "Falta o motivo do banimento." : "";
  const enviar = () => {
    if (falta) return;
    simular({
      modalidade: opcao === "sem" ? "smurf_sem_punicao" : "smurf", origem: "par", admin_id: admin.trim(), marca, principal,
      smurfs: letras.filter((l) => smurfs.includes(l)), motivo_ban: ban,
      ...(opcao === "punir" ? { nivel, principal_inativa: inativa } : {}),
      ...(opcao === "observacao" ? { so_observacao: true } : {}),
      ...(invisivel ? { invisivel: true } : {}),
    });
  };
  return (
    <form className="punir-campos" aria-label="Punir a partir do par" onSubmit={(e) => { e.preventDefault(); enviar(); }}>
      <div className="punir-modalidades" role="radiogroup" aria-label="O que fazer">
        {OPCOES.map(([v, t]) => (
          <label key={v} className="marcar"><input type="radio" name="opcao-par" checked={opcao === v} onChange={() => { descartar(); setOpcao(v); }} />{t}</label>
        ))}
      </div>
      <div className="punir-linha">
        <label className="punir-campo"><span>Conta principal</span>
          <select className="campo" value={principal} onChange={(e) => {
            descartar(); setPrincipal(e.target.value); setSmurfs((s) => s.filter((l) => l !== e.target.value));
          }}>
            <option value="">Escolha</option>
            {letras.map((l) => <option key={l} value={l}>Conta {l}</option>)}
          </select>
        </label>
        <fieldset className="punir-jogadores">
          <legend>Smurfs (serão banidas)</legend>
          {letras.filter((l) => l !== principal).map((l) => (
            <label key={l} className="marcar"><input type="checkbox" checked={smurfs.includes(l)}
              onChange={() => { descartar(); setSmurfs((s) => (s.includes(l) ? s.filter((x) => x !== l) : [...s, l])); }} />Smurf {l}</label>
          ))}
        </fieldset>
      </div>
      {opcao === "punir" && (
        <div className="punir-linha">
          <label className="punir-campo"><span>Nível da principal</span>
            <select className="campo" value={nivel} onChange={(e) => { descartar(); setNivel(e.target.value); }}>
              {cat.niveis.map((n) => <option key={n.valor} value={n.valor}>{n.rotulo}</option>)}
            </select>
          </label>
          <label className="marcar"><input type="checkbox" checked={inativa} onChange={(e) => { descartar(); setInativa(e.target.checked); }} />Principal inativa (vira alerta)</label>
        </div>
      )}
      <SelecaoMotivoBan cat={cat} valor={ban} aoMudar={(v) => { descartar(); setEscolhidoBan(v); }} />
      <label className="punir-campo"><span>Seu ID de admin</span>
        <input className="campo mono" inputMode="numeric" maxLength={12} value={admin} onChange={(e) => { descartar(); setAdmin(e.target.value); }} />
      </label>
      <div className="caso-decidir">
        <BotaoSimular desligado={Boolean(falta) || !!estado.lendo} />
      </div>
      <Simulacao estado={estado} falta={falta} confirmar />
    </form>
  );
}

/** Marcar o par no EMAC (Sim/Não): o app confere se é um par da busca e diz o que marcaria. */
function Marcar({ cliente, marca, invisivel }: { cliente: ClienteApi; marca: string; invisivel: boolean }) {
  const { estado, descartar, simular } = useEscrita(cliente);
  useEffect(() => { descartar(); }, [invisivel]);   // eslint-disable-line react-hooks/exhaustive-deps
  const pedir = (resposta: "sim" | "nao") => simular({ acao: "emac", marca, resposta, invisivel });
  return (
    <div className="punir-campos" role="group" aria-label="Marcar no EMAC">
      <div className="caso-decidir">
        <button type="button" className="botao" disabled={!!estado.lendo} onClick={() => pedir("nao")}>Não punir (marcar Não)</button>
        <button type="button" className="botao" disabled={!!estado.lendo} onClick={() => pedir("sim")}>Marcar Sim no EMAC</button>
      </div>
      <VistaEscrita estado={estado} />
    </div>
  );
}
