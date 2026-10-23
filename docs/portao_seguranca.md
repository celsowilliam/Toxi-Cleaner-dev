# Portão de segurança (Aegis)

Regra do Celso: **nada vai para a `unificacao-shell`, para o GitHub ou para um release sem passar pelo portão.**

## Fluxo
1. O engenheiro termina a tarefa, roda a suíte (`python -m pytest -q`) e pede revisão ao Aegis: `maestri ask "Aegis" "review: <hashes/diff>"`.
2. O Aegis revisa o diff (segredos, `.env`, `.gitignore`, logs, arquivos novos de dados, dependências, chamadas de rede, variáveis de ambiente novas) e responde **APROVADO** ou lista os ajustes.
3. Só então o engenheiro commita/mescla; o Atlas só mescla/faz push com o "APROVADO" registrado na resposta do engenheiro.
4. Passam obrigatoriamente pelo Aegis: qualquer arquivo novo que guarde dado, variável nova de ambiente, mudança em `.env*`/`.gitignore`, dependência nova, chamada de rede nova, novo log ou novo download. `.env.example` nunca tem valores reais.

## Trava automática (pre-commit)
`tools/verificar_staged.py` roda em todo commit e **bloqueia** se achar, nas linhas adicionadas ou nos nomes de arquivo:
- arquivos de segredo/sessão/backup: `.env*` (menos `.env.example`), `credenciais.py`, `credentials*.json`, `*.key`, `*.pem`, `*.dpapi`, `*.claro.bak`, `segredos.dat`, `browser_profile*`, `PerfilGarga`, `docs/amostras`…;
- padrões de segredo no conteúdo (mesmos do `tools/verificar_exe.py`): chave Google `AIza…`, `GOCSPX-…`, `sb_secret_…`, JWT `service_role`, chave privada PEM, `FIREBASE_SECRET=…`, código da equipe `tg_…`, string de pareamento `TG1.…`;
- atribuição literal a nome de segredo (`senha = "…"`, `token = "…"`…) e valores reais em `.env.example`;
- arquivo NOVO de dados (`.db .sqlite .dat .csv .log .bak .pkl`) — liberado só com `AEGIS_APROVADO=1 git commit …` depois do "APROVADO".

Avisa (sem bloquear): mudança em `requirements.txt` ou `.gitignore`, variável de ambiente nova, chamada de rede nova. O relatório mostra arquivo, linha e tipo — **nunca o valor**. Se não conseguir verificar, o commit é bloqueado (falha fechada).
Linha de **teste com valor sintético** pode levar o comentário `# aegis:ok`; nunca use em código de produção.

## Instalar / desligar
```
python tools/instalar_hook.py            # core.hooksPath = tools/githooks (vale para todos os worktrees)
python tools/instalar_hook.py --remover
python tools/verificar_staged.py         # roda a verificação à mão
```
Depois de mesclar esta branch, cada pessoa roda `python tools/instalar_hook.py` uma vez no seu clone. O hook usa o Python do PATH (só biblioteca padrão).

## Complementos
- `tools/verificar_exe.py <pasta|exe>`: reprova o **build** com segredos, perfis, logs ou dados; rodar antes de distribuir.
- `.gitignore` cobre segredos, perfis de navegador, `docs/amostras/`, `*.claro.bak`, `*.dpapi`, `segredos.dat`, `*.pem`, `*.ed25519`, `update*.key`.
- Logs passam por `instalar_mascara()` (`toxigarga_core/seguranca/logmask.py`).
