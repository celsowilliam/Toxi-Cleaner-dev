import React from "react";

// Qualquer erro ao desenhar a tela cai aqui: uma mensagem e o botão Recarregar, nunca tela preta.
export default class LimiteErro extends React.Component {
  constructor(props) { super(props); this.state = { erro: null }; }
  static getDerivedStateFromError(erro) { return { erro }; }
  componentDidCatch(erro) { try { console.error("Painel de Smurf:", erro); } catch { /* ignore */ } }
  render() {
    if (!this.state.erro) return this.props.children;
    return (
      <main className="centro">
        <div className="cartao">
          <h1>Algo deu errado nesta tela</h1>
          <p className="muted">Recarregue a página. Se continuar, abra de novo pelo app: Garga → Painel de Smurf.</p>
          <p className="muted pequeno">{String(this.state.erro?.message || this.state.erro).slice(0, 200)}</p>
          <button className="botao" onClick={() => window.location.reload()}>Recarregar</button>
        </div>
      </main>
    );
  }
}
