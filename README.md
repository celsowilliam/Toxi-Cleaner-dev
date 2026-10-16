# toxigarga_core

Nucleo compartilhado do ToxiCleaner e do Garga Intel. Python puro: nao importa Flet.

| Modulo | Responsavel | Conteudo |
|---|---|---|
| `events/` | Garga | contrato de eventos do robo e adaptadores |
| `config/` | Garga | `Config` em camadas (defaults < arquivo < ambiente) |
| `secrets/` | Garga | cifra local (Fernet) com chave existente ou nova (DPAPI opcional) |
| `history/` | Garga | `HistoricoStore` local cifrado + fila de envio; migration SQL em `migrations/` |
| `updater/` | ToxiBot | atualizador (SHA-256) |

Regras: nenhum segredo no repo; o nucleo nao conhece Playwright, Selenium nem regras de negocio.

Instalar para desenvolver: `pip install -e .[dev]` e `pytest`.
