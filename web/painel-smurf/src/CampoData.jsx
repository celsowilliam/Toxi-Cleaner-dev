import React, { useEffect, useRef, useState } from "react";
import { formatarBr, lerCompleta, lerDataHora, lerIntervalo, mascara } from "./datas.js";

// Campo 'dd/mm/aaaa hh:mm' digitável, com máscara. Guarda para fora só o formato do servidor ('AAAA-MM-DDTHH:MM'),
// ou '' enquanto o texto não for uma data completa e válida. Colar '18/09 00:00' preenche o campo; colar um intervalo
// inteiro ('18/09/2026 00:00 até 19/09/2026 10:58') preenche os dois (aoColarIntervalo).
export default function CampoData({ rotulo, valor, aoMudar, aoColarIntervalo }) {
  const [texto, setTexto] = useState(formatarBr(valor));
  const [tocado, setTocado] = useState(false);

  // valor que veio de fora (atalho, colagem, F5) e não é o que está digitado: passa a ser mostrado
  useEffect(() => {
    if (valor && valor !== lerCompleta(texto)) setTexto(formatarBr(valor));
  }, [valor]);   // eslint-disable-line react-hooks/exhaustive-deps

  const mudar = (e) => {
    const novo = e.target.value;
    let digitos = novo.replace(/\D/g, "").slice(0, 12);
    // apagou só uma barra/dois-pontos/espaço: sem isso a máscara devolveria o separador e o cursor travaria
    if (novo.length < texto.length && digitos === texto.replace(/\D/g, "")) digitos = digitos.slice(0, -1);
    const t = mascara(digitos);
    setTexto(t);
    aoMudar(lerCompleta(t) ?? "");
  };

  const colar = (e) => {
    const colado = e.clipboardData?.getData("text") ?? "";
    const par = lerIntervalo(colado);
    if (par) { e.preventDefault(); aoColarIntervalo?.(par[0], par[1]); return; }
    const um = lerDataHora(colado);
    if (um) { e.preventDefault(); setTexto(formatarBr(um)); aoMudar(um); }
  };

  // Calendário: o seletor nativo do navegador (dia, mês e hora por clique). Fica escondido e é aberto pelo botão; o valor
  // dele ('AAAA-MM-DDTHH:MM') já é o formato que o servidor usa.
  const nativo = useRef(null);
  const abrirCalendario = () => {
    const el = nativo.current;
    if (!el) return;
    try { el.showPicker ? el.showPicker() : el.focus(); } catch { el.focus(); }
  };
  const escolheu = (e) => {
    const v = e.target.value;
    if (v && lerDataHora(v)) { setTexto(formatarBr(v)); aoMudar(v); setTocado(true); }
  };

  const incompleto = tocado && texto.length > 0 && !lerCompleta(texto);
  return (
    <label>
      {rotulo}
      <span className="campo-data">
        <input className={incompleto ? "data invalida" : "data"} value={texto} inputMode="numeric" autoComplete="off"
               placeholder="dd/mm/aaaa hh:mm" maxLength={40} onChange={mudar} onPaste={colar}
               onBlur={() => setTocado(true)} />
        <button type="button" className="calendario" title="Escolher no calendário" aria-label={`Escolher ${rotulo} no calendário`}
                onClick={abrirCalendario}>
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8"
               strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <rect x="3.5" y="5" width="17" height="15.5" rx="2.5" /><path d="M3.5 10h17M8 3v4M16 3v4" />
          </svg>
        </button>
        <input ref={nativo} className="data-nativa" type="datetime-local" tabIndex={-1} aria-hidden="true"
               value={lerCompleta(texto) ?? ""} onChange={escolheu} />
      </span>
      {incompleto && <span className="erro-campo">Data incompleta ou inválida</span>}
    </label>
  );
}
