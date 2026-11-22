"""Re-export de `toxigarga_core.seguranca.perfil_lock` (F4). O código mora em `toxigarga_core`, que sempre vai no executável;
este arquivo só mantém o caminho antigo `app_unico.perfil_lock` funcionando. Importe de `toxigarga_core.seguranca.perfil_lock`."""
from toxigarga_core.seguranca.perfil_lock import (  # noqa: F401
    ESPERA_PADRAO_S, PerfilOcupado, ReservaPerfil, nome_do_mutex, usar_perfil,
)
