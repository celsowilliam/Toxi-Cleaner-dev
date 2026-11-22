"""Re-export de `toxigarga_core.seguranca.login` (F3). O código mora em `toxigarga_core`, que sempre vai no executável;
este arquivo só mantém o caminho antigo `app_unico.login` funcionando. Importe de `toxigarga_core.seguranca.login`."""
from toxigarga_core.seguranca.login import (  # noqa: F401
    ESPERA_LOGIN_S, PASSO_LOGIN_S, LoginNaoFeito, esperar_login,
)
