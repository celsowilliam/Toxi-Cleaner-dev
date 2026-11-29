# Front do app único

React 18 + Vite 5 + TypeScript. O build vai para `app_unico/estatico/` e é servido pelo backend do Atlas
(`app_unico/servidor.py`) com CSP `'self'`. Fontes (Inter e JetBrains Mono, só latim) e ícones (Lucide) vão
empacotados: nada de CDN.

## Comandos (dentro de `web/app-unico/`)

- `npm install` (uma vez)
- `npm test`: Vitest (menu, Ctrl+K e cliente da API)
- `npm run build`: confere os tipos (`tsc`) e gera `app_unico/estatico/`

Nunca `npm run dev`: a página só funciona aberta pelo app (chave de uso único no `#k=`).

## O que tem

| Arquivo | O que faz |
|---|---|
| `src/secoes.ts` | O menu (ordem do uso), as telas e abas, os nomes antigos do Ctrl+K e os redirecionamentos (`ROTAS_ANTIGAS`). Tela que mudar de lugar entra lá |
| `src/App.tsx` | Casca: menu fixo, rota no fragmento (`#/secao/tela/aba`), abre no ToxiCleaner, Ctrl+K, estado da conexão |
| `src/Pagina.tsx` | Página de cada seção no padrão lista + detalhe |
| `src/Busca.tsx` | Ctrl+K: só abre telas, sem histórico, sem API e sem dado de jogador |
| `src/inicio/` | Início: três contagens; o que não foi lido aparece como "Não consegui ler", nunca zero |
| `src/reports/Escolha.tsx` | Botões de decisão (radios) com a cor da gravidade; desligado no Caso de smurf |
| `src/toxi/` | Limpar Toxi e Limpeza (só leitura de `toxicidade_dia`, resposta conferida por inteiro) e Devolver RP (formulário desligado, não usa a API) |
| `src/punir/TelaFila.tsx` | Fila: casos em revisão e o caso de smurf aberto, só com atalhos. Atalhos entre telas em `reports/pedidos.ts` (memória, nunca URL) |
| `src/api.ts` | Cliente no contrato do Atlas: `/api/sessao`, `POST /api/<secao>/<rota>`, `Authorization: Bearer` |
| `src/estilo/tokens.css` | Tokens da seção 7 da proposta (cores, tipografia, espaço, raio, movimento) |

## Regras que o front garante

- O token só vai para `/api/<secao>/<rota>` da própria origem. Ele nunca vai para URL absoluta, para `//host` nem para `..`.
- A chave do `#k=` sai da URL antes do pedido e é trocada uma vez só.
- O `localStorage` guarda só o token de sessão.
- O token de ação vai só no pedido que o usa e nunca é guardado.
- Ação real (501) vira `AcaoIndisponivel`. 
