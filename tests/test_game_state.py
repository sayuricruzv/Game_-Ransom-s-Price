import unittest
from types import SimpleNamespace

from game_state import GameState


class GameStateTests(unittest.TestCase):
    def test_actualiza_hud_y_tablero_con_vida_y_enemigos_actuales(self):
        estado = GameState()
        jugador = SimpleNamespace(vida=65, vida_maxima=100)
        enemigos = [
            SimpleNamespace(vida=20),
            SimpleNamespace(vida=0),
        ]

        estado.actualizar(jugador, 1, 42.5, 120, enemigos, vida_golem=10)

        self.assertEqual(estado.vidas, 2)
        self.assertEqual(estado.enemigos_restantes, 2)
        self.assertEqual(estado.enemigos_derrotados, 1)
        self.assertEqual(estado.nivel_actual, 1)
        self.assertEqual(estado.tiempo, 42.5)
        self.assertEqual(estado.puntaje, 120)

    def test_derrotar_al_golem_cuenta_un_enemigo(self):
        estado = GameState()
        jugador = SimpleNamespace(vida=100, vida_maxima=100)

        estado.actualizar(jugador, 1, 12, 20, [], vida_golem=0)

        self.assertEqual(estado.enemigos_restantes, 0)
        self.assertEqual(estado.enemigos_derrotados, 1)

    def test_sin_vida_no_muestra_corazones(self):
        estado = GameState()
        jugador = SimpleNamespace(vida=0, vida_maxima=100)

        estado.actualizar(jugador, 4, 90, 50, [], vida_golem=0)

        self.assertEqual(estado.vidas, 0)
        self.assertEqual(estado.enemigos_restantes, 0)
        self.assertEqual(estado.nivel_actual, 4)

    def test_puas_pueden_quitar_dos_corazones_aunque_quede_70_por_ciento_de_vida(self):
        estado = GameState()
        jugador = SimpleNamespace(vida=70, vida_maxima=100)

        estado.actualizar(
            jugador,
            3,
            12,
            0,
            [],
            corazones_perdidos=2,
        )

        self.assertEqual(estado.vidas, 1)


if __name__ == "__main__":
    unittest.main()
