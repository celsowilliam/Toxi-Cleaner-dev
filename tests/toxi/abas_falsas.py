"""Abas do navegador falso (como o Selenium): a conferência antes do Salvar abre o report numa aba separada, fecha essa aba
e volta à original. Mixin para os drivers falsos dos testes do Clássico."""


class AbasFalsas:
    def _abas(self):
        return self.__dict__.setdefault("_estado_abas", {"atual": "original", "novas": 0, "fechadas": 0, "sem_aba": False})

    @property
    def current_window_handle(self):
        return self._abas()["atual"]

    @property
    def switch_to(self):
        return self

    def new_window(self, tipo):
        estado = self._abas()
        if estado["sem_aba"]:
            raise RuntimeError("não abriu aba nova")
        estado["novas"] += 1
        estado["atual"] = "nova"

    def window(self, handle):
        self._abas()["atual"] = handle

    def close(self):
        self._abas()["fechadas"] += 1
