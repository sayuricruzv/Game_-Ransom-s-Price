class TesoroBarco:
    def __init__(self):
        self.llave_pirata = False
        self.abierto = False
        self.llave_dorada = False
        self.mapa_familia = False

    def obtener_llave_pirata(self):
        self.llave_pirata = True

    def abrir(self):
        if not self.llave_pirata or self.abierto:
            return False

        self.abierto = True
        self.llave_dorada = True
        self.mapa_familia = True
        return True
