from math import ceil


class GameState:
    def __init__(self):
        self.vidas = 3
        self.muertes = 0
        self.enemigos_restantes = 0
        self.enemigos_derrotados = 0
        self.puntaje = 0
        self.tiempo = 0.0
        self.nivel_actual = 1

    def actualizar(
        self,
        jugador,
        nivel,
        tiempo,
        puntaje,
        enemigos,
        vida_golem=0,
        corazones_perdidos=0,
    ):
        corazones_por_vida = ceil(jugador.vida / jugador.vida_maxima * 3)
        self.vidas = min(
            corazones_por_vida,
            max(0, 3 - corazones_perdidos),
        )
        self.nivel_actual = nivel
        self.tiempo = tiempo
        self.puntaje = puntaje
        self.enemigos_restantes = sum(
            enemigo.vida > 0 for enemigo in enemigos
        ) + int(nivel == 1 and vida_golem > 0)
        self.enemigos_derrotados = sum(
            enemigo.vida <= 0 for enemigo in enemigos
        ) + int(nivel == 1 and vida_golem <= 0)
