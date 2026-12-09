import unittest
from pathlib import Path

import pygame

from patrullaje import (
    EstadoPatrulla,
    PatrullaBasica,
    PatrullaIA,
    PatrullaWaypoints,
    cargar_ruta_poligonal,
    cargar_waypoints,
)


class PatrullajeTests(unittest.TestCase):
    def test_carga_waypoints_desde_capa_tiled(self):
        ruta_mapa = (
            Path(__file__).resolve().parents[1]
            / "assets"
            / "maps"
            / "mapa_Puntual.tmx"
        )

        puntos = cargar_waypoints(ruta_mapa)

        self.assertEqual(len(puntos), 5)
        self.assertEqual(puntos[0], pygame.Vector2(766.667, 558.667))

    def test_carga_recorridos_poligonales_del_segundo_mapa(self):
        ruta_mapa = (
            Path(__file__).resolve().parents[1]
            / "assets"
            / "maps"
            / "mapa_Pun2.tmx"
        )

        recorrido_pequeno = cargar_ruta_poligonal(
            ruta_mapa, "recorrido_pequeno"
        )
        recorrido_grande = cargar_ruta_poligonal(
            ruta_mapa, "recorrido_grande"
        )

        self.assertEqual(len(recorrido_pequeno), 3)
        self.assertEqual(len(recorrido_grande), 13)
        self.assertEqual(recorrido_pequeno[0], pygame.Vector2(947.234, 275.696))
        self.assertEqual(recorrido_grande[0], pygame.Vector2(17.1639, 526.718))

    def test_patrulla_basica_invierte_direccion_en_los_extremos(self):
        patrulla = PatrullaBasica((100, 100), eje="horizontal", distancia=20)

        primera_posicion = patrulla.actualizar((100, 100), 10, 1)
        segunda_posicion = patrulla.actualizar(primera_posicion, 10, 1)

        self.assertEqual(primera_posicion, pygame.Vector2(110, 100))
        self.assertEqual(patrulla.direccion, -1)
        self.assertEqual(segunda_posicion, pygame.Vector2(100, 100))

    def test_patrulla_basica_rebota_sin_perder_movimiento_al_superar_el_extremo(self):
        patrulla = PatrullaBasica((100, 100), eje="horizontal", distancia=20)

        posicion = patrulla.actualizar((100, 100), 25, 1)

        self.assertEqual(posicion, pygame.Vector2(95, 100))
        self.assertEqual(patrulla.direccion, -1)

    def test_patrulla_basica_vertical_invierte_en_ambos_extremos(self):
        patrulla = PatrullaBasica((100, 100), eje="vertical", distancia=20)

        arriba = patrulla.actualizar((100, 100), 10, 1)
        abajo = patrulla.actualizar(arriba, 20, 1)

        self.assertEqual(arriba, pygame.Vector2(100, 110))
        self.assertEqual(abajo, pygame.Vector2(100, 90))
        self.assertEqual(patrulla.direccion, 1)

    def test_waypoints_usan_velocidad_configurada(self):
        ruta = [(10, 0), (10, 10), (0, 10)]
        patrulla = PatrullaWaypoints(ruta, velocidad=20, posicion_inicial=(0, 0))

        posicion = patrulla.actualizar((0, 0), 0.25)

        self.assertEqual(posicion, pygame.Vector2(5, 0))

    def test_ia_aplica_histeresis_entre_deteccion_y_perdida(self):
        ruta = [(0, 0), (100, 0), (100, 100)]
        ia = PatrullaIA(ruta, radio_deteccion=150, radio_perdida=230)

        self.assertEqual(
            ia.actualizar_estado((0, 0), (151, 0)),
            EstadoPatrulla.PATROL,
        )
        self.assertEqual(
            ia.actualizar_estado((0, 0), (150, 0)),
            EstadoPatrulla.CHASE,
        )
        self.assertEqual(
            ia.actualizar_estado((0, 0), (200, 0)),
            EstadoPatrulla.CHASE,
        )
        self.assertEqual(
            ia.actualizar_estado((0, 0), (230, 0)),
            EstadoPatrulla.CHASE,
        )
        self.assertEqual(
            ia.actualizar_estado((0, 0), (231, 0)),
            EstadoPatrulla.RETURN,
        )

    def test_ia_reanuda_patrol_al_regresar_a_la_ruta(self):
        ruta = [(0, 0), (100, 0), (100, 100)]
        ia = PatrullaIA(
            ruta,
            velocidad=20,
            radio_deteccion=15,
            radio_perdida=30,
            posicion_inicial=(10, 0),
        )
        self.assertEqual(
            ia.actualizar_estado((10, 0), (0, 0)),
            EstadoPatrulla.CHASE,
        )
        self.assertEqual(
            ia.actualizar_estado((10, 0), (41, 0)),
            EstadoPatrulla.RETURN,
        )

        posicion = ia.ruta.actualizar(
            (10, 0), 1, avanzar_al_llegar=False
        )

        self.assertEqual(posicion, pygame.Vector2(0, 0))
        self.assertEqual(
            ia.actualizar_estado((10, 0), (41, 0)),
            EstadoPatrulla.PATROL,
        )


if __name__ == "__main__":
    unittest.main()
