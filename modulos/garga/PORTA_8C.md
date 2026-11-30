# Passo 8c: a `porta` do `GargaEnforcer` (usada pelo app novo em `toxi.punir`)

`GargaEnforcer(..., porta=None)`. Sem porta, o comportamento é o de antes. Com porta, só os modos Toxicidade, Alerta e
Resultado do report (os outros: `ValueError` na criação).

```python
porta.conta(alvo_id, ler_id_da_pagina, clicar, assentar)   # uma vez por conta
porta.report(ler_numero_do_report, clicar, assentar)       # uma vez, no fim
```

- `alvo_id`: ID **da GC** (str), já traduzido se a tela mandou Steam64.
- `ler_id_da_pagina()`: ID na URL aberta agora (`/player/<id>` ou `/admins/membros/view/<id>`, só host da GC) ou `None`.
  A prova é a URL, não o conteúdo da página.
- `ler_numero_do_report()`: número do "ANALISANDO REPORT ID" ao vivo (espera até 8 s) ou `None`.
- A porta confere, chama `clicar()`, chama `assentar()` e confere de novo; cada um uma vez, nessa ordem, de forma
  síncrona e **na mesma thread** (Playwright). Quem executa chama `motor.run()` direto.
- `clicar` relê a página antes do primeiro clique, mesmo que a porta não confira.
- `assentar`: conta volta a `/admins/membros/view/<id>` (cartão) ou `/player/<id>` (ban, alerta). Report: reabre a URL e
  confere o resultado e o comentário gravados; sem confirmação, levanta erro.

## Cliques que gravam

| Ação | Dentro de `clicar` |
|---|---|
| Cartão | botão de adicionar punição |
| Ban | submit do `formBanir` |
| Alerta | **dois**: enviar a mensagem e, depois do print no Drive, adicionar a observação |
| Resultado | Salvar |

O Alerta fica numa passagem só porque a `Guarda` aceita uma gravação por letra. Antes do segundo clique o motor relê o ID
da página; se falhar entre os dois, a mensagem já foi e a ação fica incerta.

Com porta, o clique que grava dispara uma vez: um ensaio (`trial`) escolhe entre o clique normal e o clique por JS; se o
clique normal falhar, não há segunda tentativa. Abrir formulário, aba ou envelope continua fora da porta (não grava).

## Trava "report já resolvido"

Em ação ligada a report (Toxicidade, Alerta, Resultado), o motor relê o report numa aba separada
(`toxigarga_core/acoes/resolvido.py`) antes de cada clique que grava, **antes de chamar a porta**; só a observação do
Alerta é conferida dentro dela. Sem número, sem URL de `cx.gamersclub.com.br`, resolvido ou dúvida: o motor para
(`("erro", ...)`). Alvo ainda sem clique emite `("intocada", id)`; já tocado emite `interrompido`.

## Falhas

Recusa ou erro na porta, em `clicar` ou em `assentar` (inclusive sessão expirada e navegador fechado), erro engolido pela
porta ou chamada fora de ordem: `PortaParou`. O motor não clica mais, não refaz o passo, não segue para os próximos alvos;
`run()` emite `("erro", "Gravação parada (...)")` e não emite `fim_ban`. Placar e histórico só contam passagens concluídas.

Falha **antes** da porta (campo ausente, já banida) segue como antes: o motor vai ao próximo alvo sem chamar a porta
naquela conta. Com falha, o Resultado é pulado; com "Já banida", ele é pedido e a `Guarda` recusa.

## Para o adaptador (`acoes_fluxo.py`)

- `conta`: traduzir `alvo_id` em letra, comparar `ler_id_da_pagina()` com ele (via `Caminho.ler_conta`) e chamar
  `guarda.gravar(letra, clicar, assentar)`. `report`: `guarda.gravar_report(clicar, assentar)`.
- `run()` não levanta: o executor decide pelo `guarda.completa` e pelo evento `erro` da fila.
- Alerta ao reportante é um alvo sem letra, e cada tipo de alerta é uma execução com parte das contas: a `Guarda` atual
  recusa o primeiro e dá o segundo como incompleto. Decidir antes de ligar.

## Não testado

Nada na GC real. Seletores, o botão que abre o ban não ser o próprio submit, a URL depois de salvar e o `trial` no site
real só foram simulados (`tests/garga/test_porta_8c.py`).
