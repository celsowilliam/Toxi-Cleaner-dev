import { useCallback, useEffect, useState } from "react";
import Verificado from "../Verificado";
import { ErroApi, type ClienteApi } from "../api";
import { useCliente } from "../contexto";

// Conta do trabalho (login com o Google da GC, no navegador do sistema) e, para o dono, os acessos de cada pessoa.
// Quem decide é o servidor: a tela só pede. Nada aqui guarda e-mail no navegador.

type Estado = { configurado: boolean; entrando: boolean; email: string; erro: string; liberado: boolean; dono: boolean; principal: boolean; bloqueio: boolean };
type Membro = { email: string; dono: boolean; principal: boolean; ativo: boolean; entrou: boolean; funcoes: string[] };

export const FUNCOES: [string, string][] = [["limpar_toxi", "Limpar Toxi"], ["punir", "Punir"], ["devolver_rp", "Devolver RP"],
  ["replay_gc", "Replay GC"], ["report_jogo", "Reports da semana"], ["emac", "EMAC / Smurf"]];

const FRASES: Record<string, string> = {
  servidor_nao_configurado: "Este PC ainda não sabe qual é o servidor da equipe.", banco_sem_acessos: "O banco ainda não tem os acessos (falta rodar o .sql).",
  sem_login: "Entre com a conta do trabalho.", acesso_negado: "Esta conta não está na lista de acessos.", sem_conexao: "Sem conexão com o servidor.",
  conta_fora_do_dominio: "Use a conta Google da GC.", login_nao_feito: "O login não foi concluído a tempo.", login_recusado: "O login foi recusado.",
  porta_ocupada: "Outro programa ocupa a porta do login.", so_o_dono: "Só o dono vê os acessos.", so_o_principal: "Só o dono principal pode mudar isto.",
  limite_de_tres: "Esta função já está com 3 pessoas: desligue de uma antes.", principal_protegido: "O dono principal não pode ser mudado.",
  email_invalido: "Use um e-mail @gamersclub.com.br.", membro_inexistente: "Essa pessoa não está ativa.",
};
const frase = (codigo: string) => FRASES[codigo] ?? "Não consegui agora.";
const doErro = (e: unknown) => frase(e instanceof ErroApi ? e.codigo : "");

function useEstado(cliente: ClienteApi | null) {
  const [estado, setEstado] = useState<Estado | null>(null);
  const [erro, setErro] = useState("");
  const [vez, setVez] = useState(0);
  useEffect(() => {
    if (!cliente) return;
    let vivo = true, espera: ReturnType<typeof setTimeout> | undefined;
    cliente.ler<Estado>("/api/conta/estado", {}).then((r) => {
      if (!vivo) return;
      setEstado(r);
      if (r.entrando) espera = setTimeout(() => setVez((v) => v + 1), 2000);
    }, (e) => vivo && setErro(doErro(e)));
    return () => { vivo = false; clearTimeout(espera); };
  }, [cliente, vez]);
  return { estado, erro, setErro, reler: useCallback(() => setVez((v) => v + 1), []) };
}

export function ContaDoTrabalho() {
  const cliente = useCliente();
  const { estado, erro, setErro, reler } = useEstado(cliente);
  if (!cliente) return null;
  const pedir = (rota: string) => { setErro(""); cliente.ler(`/api/conta/${rota}`, {}).then(reler, (e) => setErro(doErro(e))); };
  return (
    <section className="detalhe fila-replay" aria-label="Conta do trabalho">
      <h3 className="hist-titulo">Conta do trabalho</h3>
      {estado && (
        <>
          <p className="texto-2" role="status">
            {estado.email && estado.liberado && <Verificado />}{estado.entrando ? "Esperando você entrar no navegador." : estado.email ? `Conectado como ${estado.email}.`
              : estado.configurado ? "Ninguém entrou neste PC." : frase("servidor_nao_configurado")}
          </p>
          {estado.email && !estado.liberado && !estado.entrando && <p className="semana-aviso">O servidor não confirmou o acesso desta conta.</p>}
          <div className="caso-decidir">
            {estado.email ? <button type="button" className="botao" onClick={() => pedir("sair")}>Sair da conta</button>
              : <button type="button" className="botao primario" disabled={!estado.configurado || estado.entrando} onClick={() => pedir("entrar")}>Entrar com Google</button>}
          </div>
          {!estado.bloqueio && <p className="texto-3 pequeno">As permissões por pessoa ainda não estão ligadas: nada é bloqueado.</p>}
        </>
      )}
      {(erro || estado?.erro) && <p className="faixa-erro" role="alert">{erro || frase(estado!.erro)}</p>}
    </section>
  );
}

export function TelaAcessos() {
  const cliente = useCliente();
  return cliente ? <Acessos cliente={cliente} /> : <p className="aviso-tela">Sem conexão com o app.</p>;
}

function Acessos({ cliente }: { cliente: ClienteApi }) {
  const { estado, erro: erroEstado } = useEstado(cliente);
  const [membros, setMembros] = useState<Membro[] | null>(null);
  const [erro, setErro] = useState("");
  const [novo, setNovo] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const dono = !!estado?.dono;
  const ler = useCallback(() => cliente.ler<{ membros: Membro[] }>("/api/conta/membros", {}).then((r) => setMembros(r.membros), (e) => setErro(doErro(e))), [cliente]);
  useEffect(() => { if (dono) void ler(); }, [dono, ler]);
  const mudar = (rota: string, corpo: Record<string, unknown>) => {
    setErro(""); setOcupado(true);
    cliente.ler(`/api/conta/${rota}`, corpo).then(() => undefined, (e) => setErro(doErro(e))).then(ler).finally(() => setOcupado(false));
  };
  if (!estado) return erroEstado ? <p className="faixa-erro" role="alert">{erroEstado}</p> : <p className="lendo">Lendo...</p>;
  if (!dono) return <p className="aviso-fonte" role="status">{estado.email ? frase("so_o_dono") : frase("sem_login")}</p>;
  return (
    <div className="tela-hist">
      <form className="barra-busca" onSubmit={(e) => { e.preventDefault(); if (novo.trim()) { mudar("membro", { email: novo.trim(), ativo: true }); setNovo(""); } }}>
        <label>Adicionar conta<input className="campo" type="email" value={novo} maxLength={120} placeholder="nome@gamersclub.com.br" onChange={(e) => setNovo(e.target.value)} /></label>
        <button type="submit" className="botao" disabled={ocupado || !novo.trim()}>Adicionar</button>
      </form>
      {erro && <p className="faixa-erro" role="alert">{erro}</p>}
      <div className="scanner-rola">
        <table className="tabela">
          <thead><tr><th>Conta</th><th>Entrou</th>{FUNCOES.map(([id, nome]) => <th key={id}>{nome}</th>)}<th>Dono</th><th></th></tr></thead>
          <tbody>
            {(membros ?? []).filter((m) => m.ativo).map((m) => {
              const travado = ocupado || (!estado.principal && m.dono);
              return (
                <tr key={m.email}>
                  <td>{m.email}</td><td>{m.entrou ? "Sim" : "Falta"}</td>
                  {FUNCOES.map(([id, nome]) => (
                    <td key={id}><input type="checkbox" aria-label={`${nome}: ${m.email}`} checked={m.funcoes.includes(id)} disabled={travado}
                                        onChange={(e) => mudar("permissao", { email: m.email, funcao: id, ligada: e.target.checked })} /></td>
                  ))}
                  <td><input type="checkbox" aria-label={`Dono: ${m.email}`} checked={m.dono} disabled={ocupado || !estado.principal || m.principal}
                             onChange={(e) => mudar("dono", { email: m.email, ligado: e.target.checked })} /></td>
                  <td>{!m.principal && <button type="button" className="botao perigo" disabled={travado}
                                               onClick={() => mudar("membro", { email: m.email, ativo: false })}>Remover</button>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
