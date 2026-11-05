# ToxiBot: regras do projeto

## Lei: analisar o impacto antes de mudar

Vale para toda mudança de código, por menor que pareça, e para todos os agentes.

Antes de mudar:
1. Procure tudo o que depende do trecho: quem chama, quem lê o dado, os testes e o que outro módulo espera dele.
2. Ao remover ou reordenar um passo, descubra o que ele garantia além do motivo óbvio. Inclua o que depende do site, do navegador ou da ordem das ações.
3. Escreva o que pode quebrar e como isso seria percebido. Em ação real (gravar report, punir, alertar), a dúvida faz o robô parar sem gravar.

Depois de mudar:
4. Cubra cada risco com um teste que falha sem a proteção e rode a suíte inteira.
5. Na entrega, informe o que foi analisado, o que foi testado e o que não deu para testar.

A revisão do Cyber reprova mudança sem essa análise.

Caso que originou a lei: o 186184. Tirar `ir_para_pendentes` entre os reports parecia só ganho de velocidade, mas esse passo também mantinha o robô na página certa.
