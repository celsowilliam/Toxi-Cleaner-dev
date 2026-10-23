# Unificação ToxiCleaner + Garga Intel (estado da Fase 1)

Layout: `app/` (entrada), `modulos/toxi/` (ToxiCleaner), `modulos/garga/` (Garga Intel),
`toxigarga_core/` (núcleo compartilhado: events, config, cofre, history, updater),
`tests/garga` e `tests/core`, `docs/garga` e `docs/core` (README/pyproject/migrations de origem).

## Como rodar (por enquanto cada módulo usa o seu ambiente)
- ToxiCleaner: `Iniciar ToxiCleaner.bat` (venv do ToxiCleaner, Flet 0.28.3).
- Garga Intel: `Iniciar Garga Intel.bat` (`.venv-garga`, Flet 0.23.2):
  `python -m venv .venv-garga` e `.venv-garga\Scripts\pip install -r modulos\garga\requirements.txt`.
- Testes: `pytest` na raiz (pythonpath = raiz; `import toxigarga_core` funciona a partir dela).
  Precisam de pytest, cryptography e python-dotenv instalados.

## Conflitos conhecidos (a resolver na F2 — nada foi unificado ainda)
| Tema | ToxiCleaner | Garga Intel | Observação |
|---|---|---|---|
| Flet | 0.28.3 | 0.23.2 (pin estrito) | API incompatível (padding.symmetric/only, ElevatedButton, cores/ícones em snake_case, `ft.app` vs `ft.run`) |
| Automação de navegador | Selenium (Chrome) | Playwright (Edge, perfil persistente) | motores separados por decisão; dependências e drivers diferentes |
| Python | 3.13 | 3.13 | ok |
| Perfis/dados | raiz do projeto (`modulos/toxi/caminhos.py`) | `~/GargaIntelData` | decidir pasta de dados comum via `toxigarga_core.config` |
| `.env` / chaves | `credenciais.py` (ignorado) | `.env` (SUPABASE_URL/KEY) + credentials.json em `~/GargaIntelData` | segredos nunca no repo |
| Dependências | `requirements.txt` da raiz | `modulos/garga/requirements.txt` | não unificados |

## Histórico e segurança
- O histórico do Garga foi importado completo. Ele inclui o commit `5e703fe`, que versionou `PerfilGarga/`
  (perfil de navegador com sessão logada). Foi removido do índice depois (`bf20481`), mas os blobs continuam
  no histórico. A sessão deve ser tratada como exposta (logout/novo login). Antes de qualquer push
  para um remoto, o Celso decide se filtra esse caminho do histórico (filter-repo) — não foi feito aqui.
- Dados e credenciais do Garga ficam em `~/GargaIntelData` (fora do repositório); o `.env` é procurado na raiz do app
  e, como fallback, nessa pasta. Nenhum segredo está versionado.
