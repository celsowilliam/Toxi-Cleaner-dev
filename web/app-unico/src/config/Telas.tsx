import { useEffect, useState } from "react";
import Verificado from "../Verificado";
import { TelaDiagnostico } from "../ferramentas/Telas";
import { useCliente } from "../contexto";
import type { ClienteApi } from "../api";
import { PADRAO, gravar } from "../menuPreferencias";
import { ComConfig, DaEquipe, LogDasPunicoes, Preferencias } from "./TelaGarga";
import TelaToxi from "./TelaToxi";
import { ContaDoTrabalho } from "./Contas";

// Configurações: Minha conta, Logins, Aparência e menu, Equipe e Suporte. Tudo vale só neste PC.

export function TelaConta() {
  return (
    <div className="tela-hist">
      <ContaDoTrabalho />
      <ComConfig>{(api, dados) => <Preferencias api={api} inicial={dados} />}</ComConfig>
      <TelaToxi />
    </div>
  );
}

export function TelaEquipeConfig() {
  return <div className="tela-hist"><ComConfig>{(api, dados) => <DaEquipe api={api} inicial={dados.equipe} />}</ComConfig></div>;
}

export function TelaSuporte() {
  return (
    <div className="tela-hist">
      <LogDasPunicoes />
      <h3 className="hist-titulo">Diagnóstico de voz</h3>
      <TelaDiagnostico />
    </div>
  );
}

export function TelaAparencia() {
  const [feito, setFeito] = useState(false);
  return (
    <div className="tela-hist">
      <section className="detalhe fila-replay" aria-label="Menu">
        <h3 className="hist-titulo">Menu</h3>
        <p className="texto-2">No menu, arraste os grupos e os itens (ou use Alt + setas) e marque a estrela para pôr nos Favoritos.</p>
        <div><button type="button" className="botao" onClick={() => { gravar(PADRAO); setFeito(true); }}>Restaurar o menu padrão</button></div>
        {feito && <p className="texto-2" role="status">Menu de volta ao padrão.</p>}
      </section>
    </div>
  );
}

const SITUACAO: Record<string, string> = {
  entrou: "Logado (nesta abertura do app).", aguardando: "Esperando você entrar na janela do navegador.",
  sem_login: "Sem login: a última limpeza não conseguiu abrir o Drive.", nao_conferido: "Ainda não conferido nesta abertura do app.",
};

export function TelaLogins() {
  const cliente = useCliente();
  return cliente ? <Logins cliente={cliente} /> : <p className="aviso-tela">Sem conexão com o app.</p>;
}

function Logins({ cliente }: { cliente: ClienteApi }) {
  const [drive, setDrive] = useState("");
  const [erro, setErro] = useState("");
  const [vez, setVez] = useState(0);
  useEffect(() => {
    let vivo = true, espera: ReturnType<typeof setTimeout> | undefined;
    cliente.ler<{ drive?: string }>("/api/limpar_toxi/logins", {}).then((r) => {
      if (!vivo) return;
      setDrive(String(r?.drive ?? ""));
      if (r?.drive === "aguardando") espera = setTimeout(() => setVez((v) => v + 1), 2000);
    }, () => vivo && setErro("Não consegui ler a situação do login."));
    return () => { vivo = false; clearTimeout(espera); };
  }, [cliente, vez]);
  const entrar = () => {
    setErro("");
    cliente.ler("/api/limpar_toxi/login_drive", {}).then(() => setVez((v) => v + 1),
      (e) => setErro((e as { codigo?: string })?.codigo === "ja_rodando" ? "Há uma limpeza rodando: espere terminar." : "Não consegui abrir a tela de login."));
  };
  return (
    <div className="tela-hist">
      <section className="detalhe fila-replay" aria-label="Google (Drive das provas)">
        <h3 className="hist-titulo">Google (Drive das provas)</h3>
        <p className="texto-2" role="status">{(SITUACAO[drive] ?? "").startsWith("Logado") && <Verificado />}{SITUACAO[drive] ?? "Lendo..."}</p>
        <div><button type="button" className={(SITUACAO[drive] ?? "").startsWith("Logado") ? "botao" : "botao primario"} disabled={drive === "aguardando"} onClick={entrar}>
          {(SITUACAO[drive] ?? "").startsWith("Logado") ? "Entrar de novo" : "Entrar"}</button></div>
        {erro && <p className="faixa-erro" role="alert">{erro}</p>}
      </section>
      <section className="detalhe fila-replay" aria-label="Outros logins">
        <h3 className="hist-titulo">Gamers Club (site e admin), EMAC e Steam</h3>
        <p className="texto-2">Sem botão aqui: a janela de login abre sozinha quando uma tela precisa, e a leitura continua depois.</p>
      </section>
    </div>
  );
}
