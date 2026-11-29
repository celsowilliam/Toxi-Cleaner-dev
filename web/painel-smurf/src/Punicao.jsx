import React, { useEffect, useRef, useState } from "react";
import { confirmarPunicao, lerPunicao, prepararPunicao } from "./api.js";

// Pop-up de punição do Painel. A página só PEDE: o app executa depois do "Confirmar punição". Fluxo:
//   escolha (quem é a principal, quem é smurf, nível) -> resumo (o que vai acontecer) -> andamento -> resultado.
// "Não punir" não altera conta: mostra o resumo e, confirmado, o par sai da lista e o app marca "Não" no EMAC.
// Nunca mandamos ID de conta para punir, só as letras do quadro; `steams` (os que ESTA aba mostra) vai junto só para o
// servidor recusar se o par lido por último for o de outra aba. `aoFechar(executou, decidido)`: decidido = veredito dado
// (Não punir confirmado ou punição concluída), e a lista tira o par.
const TITULO = { punir_principal: "Punir a principal", sem_punir_principal: "Sem punir a principal", nao_punir: "Não punir" };
const ESTADO = {
  concluido: ["Concluído", "ok"], falhou: ["Falhou", "ruim"], ignorado: ["Não executado", "aviso"],
  interrompido: ["Interrompido", "aviso"], pendente: ["Aguardando", "espera"], executando: ["Executando", "espera"],
};
const INTERVALO_MS = 1500;
const ESPERA_INICIO_MS = 3 * 60 * 1000;     // o app tem esse tempo para começar (abre o navegador, pede login...)

export default function Punicao({ decisao, letras, steams, contas, aoFechar, aoSemSessao }) {
  const [etapa, setEtapa] = useState(decisao === "nao_punir" ? "carregando" : "escolha");
  const [opcoes, setOpcoes] = useState(null);
  const [principal, setPrincipal] = useState(null);
  const [smurfs, setSmurfs] = useState([]);
  const [nivel, setNivel] = useState("");
  const [inativa, setInativa] = useState(false);
  const [soObs, setSoObs] = useState(false);         // principal só recebe observação (excludente com a inativa)
  const [resumo, setResumo] = useState(null);
  const [token, setToken] = useState(null);
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [execucao, setExecucao] = useState(null);
  const vivo = useRef(true);
  const timer = useRef(null);
  const executou = useRef(false);
  const [confirmouNao, setConfirmouNao] = useState(false);
  const [ciente, setCiente] = useState(false);       // "Entendo que não pode ser desfeita", como na tela Smurf

  const sessao = (e) => { if (e?.message === "sem_sessao") { aoSemSessao?.(); return true; } return false; };
  const nome = (L) => contas?.[L]?.emac?.nick || `Conta ${L}`;

  useEffect(() => { vivo.current = true; return () => { vivo.current = false; clearTimeout(timer.current); }; }, []);

  // opções do app (níveis) e, para "Não punir", o resultado direto
  useEffect(() => {
    (async () => {
      try {
        const r = await lerPunicao();
        if (!vivo.current) return;
        setOpcoes(r);
        if (r.nivel_padrao) setNivel(String(r.nivel_padrao));
        if (decisao === "nao_punir") {
          const p = await prepararPunicao({ decisao, steams });
          if (!vivo.current) return;
          if (!p.ok) { setErro(p.erro || "Não deu para registrar a decisão."); setEtapa("fim"); return; }
          setResumo(p.resumo); setEtapa("confirma_nao");
        }
      } catch (e) {
        if (!sessao(e) && vivo.current) { setErro("Não deu para falar com o app."); setEtapa(decisao === "nao_punir" ? "fim" : "escolha"); }
      }
    })();
  }, []);   // eslint-disable-line react-hooks/exhaustive-deps

  // Esc fecha, menos com a punição rodando
  useEffect(() => {
    const tecla = (e) => { if (e.key === "Escape" && etapa !== "executando") fechar(); };
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  });

  // eslint-disable-next-line no-use-before-define
  const fechar = () => aoFechar(executou.current, decisao === "nao_punir" ? confirmouNao : etapa === "fim" && veredito[1] === "ok");

  const confirmarNao = async () => {
    if (ocupado) return;
    setOcupado(true); setErro("");
    try {
      const p = await prepararPunicao({ decisao, confirmado: true, steams });
      if (!vivo.current) return;
      if (!p.ok) { setErro(p.erro || "Não deu para registrar a decisão."); setEtapa("fim"); return; }
      setResumo(p.resumo); setConfirmouNao(true); setEtapa("fim");
    } catch (e) { if (!sessao(e)) { setErro("Não deu para falar com o app."); setEtapa("fim"); } }
    finally { if (vivo.current) setOcupado(false); }
  };

  const escolherPrincipal = (L) => { setPrincipal(L); setSmurfs(letras.filter((x) => x !== L)); };
  const alternarSmurf = (L) => setSmurfs(smurfs.includes(L) ? smurfs.filter((x) => x !== L) : [...smurfs, L]);
  const punindo = decisao === "punir_principal";
  const podeContinuar = principal && smurfs.length > 0 && (!punindo || soObs || nivel);

  const continuar = async () => {
    setOcupado(true); setErro("");
    try {
      const r = await prepararPunicao({ decisao, principal, smurfs, steams, ...(!punindo ? {} : soObs ? { so_observacao: true } : { nivel, principal_inativa: inativa }) });
      if (!vivo.current) return;
      if (!r.ok) { setErro(r.erro || "Não deu para preparar a punição."); return; }
      setResumo(r.resumo); setToken(r.token); setCiente(false); setEtapa("resumo");
    } catch (e) { if (!sessao(e)) setErro("Não deu para falar com o app."); }
    finally { if (vivo.current) setOcupado(false); }
  };

  const acompanhar = (inicio) => async () => {
    try {
      const r = await lerPunicao();
      if (!vivo.current) return;
      const ex = r.execucao;
      if (ex) {
        setExecucao(ex);
        const comecou = ex.estado !== "aceita";
        if (comecou && !ex.em_curso) { setEtapa("fim"); return; }
      }
      if (Date.now() - inicio > ESPERA_INICIO_MS && (!ex || ex.estado === "aceita")) {
        setErro("O app não começou a punição a tempo. Confira o app Garga antes de tentar de novo.");
        setEtapa("fim"); return;
      }
    } catch (e) { if (sessao(e)) return; }
    timer.current = setTimeout(acompanhar(inicio), INTERVALO_MS);
  };

  const confirmar = async () => {
    if (ocupado) return;
    setOcupado(true); setErro("");
    try {
      const r = await confirmarPunicao(token, steams);
      if (!vivo.current) return;
      setToken(null);                                     // uso único: não dá para confirmar de novo com este pedido
      if (!r.ok) { setErro(r.erro || "O app não aceitou a punição. Nada foi aplicado."); setEtapa("falha"); return; }
      executou.current = true;
      setEtapa("executando");
      acompanhar(Date.now())();
    } catch (e) { if (!sessao(e)) { setErro("Não deu para falar com o app. Confira o app Garga antes de tentar de novo."); setEtapa("falha"); } }
    finally { if (vivo.current) setOcupado(false); }
  };

  // --- resultado
  const porSteam = Object.fromEntries((resumo?.linhas || []).map((l) => [l.steam, l]));
  const alvos = execucao?.alvos || [];
  const falhas = alvos.filter((a) => a.estado === "falhou").length;
  const incompletos = alvos.filter((a) => !["concluido", "falhou"].includes(a.estado)).length;
  let veredito = ["Punição concluída", "ok"];
  if (execucao?.estado === "recusada") veredito = ["Recusada pelo app", "ruim"];
  else if (erro) veredito = ["Nada foi aplicado", "ruim"];
  else if (decisao === "nao_punir") veredito = ["Não é smurf: nada foi punido", "ok"];
  else if (falhas) veredito = ["Concluída com falhas", "ruim"];
  else if (incompletos || !alvos.length) veredito = ["Interrompida", "aviso"];

  return (
    <div className="modal-fundo" role="presentation" onMouseDown={(e) => { if (e.target === e.currentTarget && etapa !== "executando") fechar(); }}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={TITULO[decisao]}>
        <header className="modal-topo">
          <h3>{TITULO[decisao]}</h3>
          {etapa !== "executando" && <button className="mini" onClick={fechar} title="Fechar (Esc)">✕</button>}
        </header>

        {etapa === "carregando" && <p className="status"><span className="girando" />Conferindo...</p>}

        {etapa === "confirma_nao" && resumo && (
          <>
            <p>Confirma que <b>não é smurf</b>?</p>
            <p className="muted">{resumo.mensagem}</p>
            {erro && <p className="status erro">{erro}</p>}
            <footer className="modal-acoes">
              <button className="botao secundario" disabled={ocupado} onClick={fechar}>Cancelar</button>
              <button className="botao" disabled={ocupado} onClick={confirmarNao} autoFocus>{ocupado ? "Enviando..." : "Confirmar: não é smurf"}</button>
            </footer>
          </>
        )}

        {etapa === "escolha" && (
          <>
            {opcoes && opcoes.ligado === false && <p className="status erro">Punir pelo Painel não está ligado neste app.</p>}
            <p className="muted pequeno">Escolha qual é a conta principal. As outras viram smurf (você pode desmarcar).</p>
            <ul className="escolha">
              {letras.map((L, i) => (
                <li key={L} className={principal === L ? "marcada" : ""}>
                  <label className="linha-escolha">
                    <input type="radio" name="principal" checked={principal === L} onChange={() => escolherPrincipal(L)} />
                    <span className="lado mini-lado">{L}</span>
                    <span className="quem"><b>{nome(L)}</b><small>{steams[i]}</small></span>
                    <span className="muted pequeno">principal</span>
                  </label>
                  {principal && principal !== L && (
                    <label className="smurf-marca">
                      <input type="checkbox" checked={smurfs.includes(L)} onChange={() => alternarSmurf(L)} /> smurf (será banida)
                    </label>
                  )}
                </li>
              ))}
            </ul>
            {punindo && (
              <div className="opcoes-punir">
                <label>Nível de punição da principal
                  <select value={nivel} disabled={soObs} onChange={(e) => setNivel(e.target.value)}>
                    {(opcoes?.niveis || []).map((n) => <option key={n.valor} value={n.valor}>{n.rotulo}</option>)}
                  </select>
                </label>
                <label className="check"><input type="checkbox" checked={inativa} onChange={(e) => { setInativa(e.target.checked); if (e.target.checked) setSoObs(false); }} />
                  Principal inativa (vira alerta)</label>
                <label className="check"><input type="checkbox" checked={soObs} onChange={(e) => { setSoObs(e.target.checked); if (e.target.checked) setInativa(false); }} />
                  Principal: só observação (passou de 1 mês)</label>
              </div>
            )}
            {erro && <p className="status erro">{erro}</p>}
            <footer className="modal-acoes">
              <button className="botao secundario" onClick={fechar}>Cancelar</button>
              <button className="botao" disabled={!podeContinuar || ocupado || opcoes?.ligado === false} onClick={continuar}>
                {ocupado ? "Conferindo..." : "Continuar"}
              </button>
            </footer>
          </>
        )}

        {etapa === "resumo" && resumo && (
          <>
            <p className="muted pequeno">Confira o que vai acontecer. Isto é feito no site da GC e não pode ser desfeito.</p>
            <ul className="resumo-punir">
              {resumo.linhas.map((l) => (
                <li key={l.letra} className={`papel-${l.papel}`}>
                  <span className="lado mini-lado">{l.letra}</span>
                  <span className="quem"><b>{l.nick}</b><small>{l.steam}</small></span>
                  <span className={`selo-papel ${l.papel}`}>{l.papel === "principal" ? "Principal" : l.papel === "smurf" ? "Smurf" : "Fora"}</span>
                  <span className="acao">{l.acao}</span>
                </li>
              ))}
            </ul>
            {resumo.avisos?.map((a) => <p key={a} className="status aviso-p">{a}</p>)}
            {resumo.mensagem && <p className="muted pequeno">{resumo.mensagem}</p>}
            <label className="check ciencia"><input type="checkbox" checked={ciente} onChange={(e) => setCiente(e.target.checked)} />
              Entendo que a ação não pode ser desfeita</label>
            {erro && <p className="status erro">{erro}</p>}
            <footer className="modal-acoes">
              <button className="botao secundario" disabled={ocupado} onClick={() => { setEtapa("escolha"); setToken(null); setErro(""); }}>Voltar</button>
              <button className="botao perigo" disabled={ocupado || !ciente} onClick={confirmar}>{ocupado ? "Enviando..." : soObs ? "Banir smurf e observar a principal" : "Confirmar punição"}</button>
            </footer>
          </>
        )}

        {(etapa === "executando" || etapa === "fim" || etapa === "falha") && (
          <>
            {etapa === "executando" && (
              <p className="status"><span className="girando" />
                {!execucao || execucao.estado === "aceita" ? "O app está começando (pode abrir o navegador ou pedir login)..." : "Punindo... não feche o app."}
              </p>
            )}
            {(etapa === "fim" || etapa === "falha") && <p className={`veredito ${veredito[1]}`}>{veredito[0]}</p>}
            {(execucao?.mensagem || erro) && etapa !== "executando" && <p className="status erro">{execucao?.mensagem || erro}</p>}
            {decisao === "nao_punir" && resumo && !erro && <p className="muted">{resumo.mensagem}</p>}
            {alvos.length > 0 && (
              <ul className="resumo-punir">
                {alvos.map((a) => {
                  const l = porSteam[a.id];
                  const fim = etapa !== "executando";
                  const chave = fim && !["concluido", "falhou"].includes(a.estado) ? "interrompido" : a.estado;
                  const [texto, cor] = ESTADO[chave] || [a.estado, "aviso"];
                  return (
                    <li key={a.id} className={`papel-${l?.papel || "fora"}`}>
                      <span className="lado mini-lado">{l?.letra || "?"}</span>
                      <span className="quem"><b>{l?.nick || a.id}</b><small>{l ? l.acao : a.id}</small></span>
                      <span className={`resultado ${cor}`}>{cor === "espera" && <span className="girando" />}{texto}</span>
                      {a.detalhe && <span className="acao muted">{a.detalhe}</span>}
                    </li>
                  );
                })}
              </ul>
            )}
            {etapa !== "executando" && resumo?.linhas?.some((l) => l.papel === "fora") && (
              <p className="muted pequeno">Não alterada: {resumo.linhas.filter((l) => l.papel === "fora").map((l) => `${l.letra} (${l.nick})`).join(", ")}.</p>
            )}
            {etapa !== "executando" && (
              <footer className="modal-acoes">
                <button className="botao" onClick={fechar}>Fechar</button>
              </footer>
            )}
          </>
        )}
      </div>
    </div>
  );
}
