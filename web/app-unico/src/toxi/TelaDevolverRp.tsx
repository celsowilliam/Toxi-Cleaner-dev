import { acharSecao, acharSub } from "../secoes";

// ToxiCleaner > Devolver RP: o formulário do ToxiCleaner antigo (rp_visoes.py), TODO DESLIGADO. A tela não usa o cliente
// da API: não busca nem envia nada.

// modulos/toxi/bot/rp.MOTIVOS_PARTIDA e MOTIVOS_JOGADOR
const MOTIVOS_PARTIDA = ["Não definido (sem notificação)", "Instabilidade de Serviço", "Instabilidade de Servidor", "Cheater",
  "Toxicidade", "Outros"];
const MOTIVOS_JOGADOR = [...MOTIVOS_PARTIDA.slice(0, 5), "Premiação de campeonatos", ...MOTIVOS_PARTIDA.slice(5)];

export default function TelaDevolverRp({ aba, aoAba }: { aba?: string; aoAba?: (id: string) => void }) {
  const abas = acharSub(acharSecao("toxi"), "rp").abas!;
  const atual = abas.find((a) => a.id === aba) ?? abas[0];
  return (
    <div className="tela-hist">
      <div className="abas" role="tablist" aria-label="Devolver RP">
        {abas.map((a) => (
          <button key={a.id} type="button" role="tab" aria-selected={a.id === atual.id} className={a.id === atual.id ? "aba atual" : "aba"}
                  onClick={() => aoAba?.(a.id)}>{a.titulo}</button>
        ))}
      </div>
      <p className="aviso-fonte" role="status">Devolver RP está desligado no app novo: use o Clássico. Nada é buscado nem enviado.</p>
      {atual.id === "jogador" ? <PorJogador /> : <PorPartida />}
    </div>
  );
}

function Campo({ rotulo, exemplo }: { rotulo: string; exemplo?: string }) {
  return <label>{rotulo}<input className="caso-campo largo" placeholder={exemplo} /></label>;
}

function Motivo({ opcoes }: { opcoes: string[] }) {
  return <label>Motivo<select defaultValue={opcoes[0]}>{opcoes.map((m) => <option key={m}>{m}</option>)}</select></label>;
}

function PorPartida() {
  return (
    <fieldset className="rp-form" disabled aria-label="Devolver RP por partida">
      <p className="texto-2 pequeno">Veja quantos pontos cada jogador perdeu na partida e devolva (ou retire) RP.</p>
      <div className="detalhe caso-decidir">
        <Campo rotulo="ID da partida" exemplo="ex.: 27845268" />
        <button type="button" className="botao primario">Buscar</button>
      </div>
      <div className="rp-times">
        {["A", "B"].map((t) => (
          <div key={t} className="detalhe">
            <h3 className="hist-titulo">Time {t}</h3>
            <table className="tabela"><thead><tr><th>Jogador</th><th>Pontos</th><th>RP a adicionar</th></tr></thead></table>
            <p className="texto-3 pequeno">A lista aparece depois da busca, no Clássico.</p>
          </div>
        ))}
      </div>
      <div className="detalhe caso-decidir">
        <Motivo opcoes={MOTIVOS_PARTIDA} />
        <button type="button" className="botao">Preencher quem perdeu</button>
        <button type="button" className="botao">Limpar</button>
        <button type="button" className="botao primario">Devolver RP</button>
      </div>
    </fieldset>
  );
}

function PorJogador() {
  return (
    <fieldset className="rp-form" disabled aria-label="Devolver RP por jogador">
      <p className="texto-2 pequeno">Abre o perfil do jogador na GC e adiciona (ou retira) rating points.</p>
      <div className="detalhe caso-decidir">
        <Campo rotulo="ID do jogador (GC ID)" exemplo="ex.: 2512789" />
        <button type="button" className="botao primario">Buscar</button>
      </div>
      <div className="detalhe">
        <h3 className="hist-titulo">Adicionar rating points</h3>
        <div className="caso-decidir">
          <Campo rotulo="RP a adicionar (negativo retira)" exemplo="ex.: 12 ou -12" />
          <Motivo opcoes={MOTIVOS_JOGADOR} />
          <button type="button" className="botao primario">Enviar</button>
        </div>
      </div>
      <div className="detalhe">
        <h3 className="hist-titulo">Desafio RP e Freeze RP</h3>
        <div className="caso-decidir">
          <Campo rotulo="Desafio RP restantes" />
          <button type="button" className="botao">Alterar Desafio RP</button>
          <Campo rotulo="Freeze RP restantes" />
          <button type="button" className="botao">Alterar Freeze RP</button>
        </div>
      </div>
    </fieldset>
  );
}
