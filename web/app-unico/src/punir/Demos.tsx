import { useEffect, useState } from "react";
import type { ClienteApi } from "../api";

type Demo = { partida: string; estado: string; motivo: string };
export const INTERVALO_DEMO_MS = 3000;

const frase = (d: Demo) => (d.estado === "salva" ? `Demo da partida ${d.partida} salva${d.motivo ? ` (${d.motivo})` : ""}.`
  : d.estado === "ja_salva" ? `Demo da partida ${d.partida} já estava salva.`
  : d.estado === "guardando" ? `Guardando a demo da partida ${d.partida}${d.motivo ? `: ${d.motivo}` : ""}...`
  : `Ban aplicado, demo NÃO salva (partida ${d.partida}): ${d.motivo}.`);

/** Depois de um ban: o que aconteceu com a demo. Só aparece no PC configurado para guardar. */
export default function Demos({ cliente }: { cliente: ClienteApi }) {
  const [demos, setDemos] = useState<Demo[]>([]);
  useEffect(() => {
    let vivo = true;
    let relogio: number | undefined;
    const ler = () => cliente.ler<{ demos?: Demo[] }>("/api/punir/demo", {}).then((r) => {
      if (!vivo || !Array.isArray(r?.demos)) return;
      setDemos(r.demos);
      if (r.demos.some((d) => d.estado === "guardando")) relogio = window.setTimeout(ler, INTERVALO_DEMO_MS);
    }, () => {});
    ler();
    return () => { vivo = false; window.clearTimeout(relogio); };
  }, [cliente]);
  return <>{demos.map((d) => <p key={d.partida} className={d.estado === "falhou" ? "faixa-erro" : "texto-2"} role="status">{frase(d)}</p>)}</>;
}
