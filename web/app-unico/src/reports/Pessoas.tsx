import { useState } from "react";
import { ExternalLink } from "lucide-react";
import type { ClienteApi } from "../api";
import { mensagemReplay, replay } from "../replay/dados";
import type { Jogador } from "./reportVivo";

/** O nome do jogador: clicar abre o perfil da GC no navegador (o app monta o endereço, a tela só manda o ID). */
export function NomePerfil({ cliente, nome, id }: { cliente: ClienteApi; nome: string; id: string }) {
  const [erro, setErro] = useState("");
  if (!/^\d{1,12}$/.test(id)) return <b className="rp-nome">{nome}</b>;
  return (
    <>
      <button type="button" className="rp-nome" aria-label={`Abrir o perfil de ${nome} na GC`} title="Abrir o perfil na GC"
              onClick={(e) => { e.stopPropagation(); setErro(""); replay(cliente).mandar("abrir_perfil", { jogador: id }).catch((x) => setErro(mensagemReplay(x))); }}>
        {nome}<ExternalLink size={12} aria-hidden="true" />
      </button>
      {erro && <small role="alert">{erro}</small>}
    </>
  );
}

/** Só quem são, sem ficha: para o report que não se responde mais daqui. */
export function ListaReportados({ cliente, jogadores }: { cliente: ClienteApi; jogadores: Jogador[] }) {
  return (
    <section aria-label="Jogadores reportados">
      <h4 className="rp-titulo">{jogadores.length > 1 ? "Jogadores reportados" : "Jogador reportado"}</h4>
      {jogadores.map((j) => (
        <div key={j.letra} className="rp-jogador"><div className="rp-topo parado">
          <span className="rp-av" aria-hidden="true">{j.letra}</span>
          <div className="rp-quem"><NomePerfil cliente={cliente} nome={j.nick || `Jogador ${j.letra}`} id={j.id} /><small>ID <span className="mono">{j.id}</span></small></div>
        </div></div>
      ))}
    </section>
  );
}
