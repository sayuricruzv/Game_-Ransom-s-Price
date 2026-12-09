from collections import deque
import os
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from imagenes import quitar_fondo_blanco
from mapa import Mapa
from monedas import recoger_monedas
from player import Player


CARPETA_PROYECTO = Path(__file__).resolve().parents[1]
CARPETA_IMAGENES = CARPETA_PROYECTO / "assets" / "images"
CARPETA_MAPAS = CARPETA_PROYECTO / "assets" / "maps"
CARPETA_ARMA = CARPETA_PROYECTO / "assets" / "sprites" / "arma.jpg"


class Nivel3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))
        cls.mapa = Mapa(
            CARPETA_MAPAS / "mapa3.tmx",
            tiles_solidos=Mapa.TILES_SOLIDOS,
            tiles_plataformas={22},
        )
        cls.mapa4 = Mapa(
            CARPETA_MAPAS / "mapa4_barco.tmx",
            tiles_solidos=Mapa.TILES_SOLIDOS | set(range(111, 121)),
        )
        cls.mapa5 = Mapa(
            CARPETA_MAPAS / "mapa5.tmx",
            tiles_solidos=set(range(1, 39)) - {4, 21, 31},
        )

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_mapa3_tiene_suelo_plataformas_y_escaleras_funcionales(self):
        escalera = pygame.Rect(8 * 32 + 4, 12 * 32, 16, 20)
        suelo = pygame.Rect(100, 18 * 32, 24, 16)
        plataforma = pygame.Rect(24 * 32 + 4, 6 * 32 + 4, 20, 20)

        self.assertEqual((self.mapa.ancho, self.mapa.alto), (30, 20))
        self.assertTrue(self.mapa.toca_tiles(escalera, {41, 42}))
        self.assertFalse(self.mapa.colisiona(escalera))
        self.assertTrue(self.mapa.colisiona(suelo))
        self.assertFalse(self.mapa.colisiona(plataforma))
        self.assertEqual(
            self.mapa.altura_plataforma(
                pygame.Rect(24 * 32 + 4, 170, 20, 20),
                pygame.Rect(24 * 32 + 4, 190, 20, 20),
            ),
            6 * 32,
        )

    def test_plataformas_no_bloquean_el_salto_desde_abajo(self):
        debajo = pygame.Rect(24 * 32 + 4, 200, 20, 20)
        subiendo = debajo.move(0, -20)

        self.assertIsNone(self.mapa.altura_plataforma(debajo, subiendo))

    def test_hay_suelo_solido_debajo_del_punto_de_patrulla(self):
        suelo_y = self.mapa.alto_px - 2 * self.mapa.tile_alto
        hitbox_monstruo = pygame.Rect(0, 0, 26, 22)
        hitbox_monstruo.center = (480, suelo_y - hitbox_monstruo.height // 2)

        self.assertFalse(self.mapa.colisiona(hitbox_monstruo))
        self.assertTrue(self.mapa.colisiona(hitbox_monstruo.move(0, 1)))

    def test_mapa4_carga_tileset_local_y_tiene_cubierta_solida(self):
        cubierta = pygame.Rect(390, 352, 24, 16)
        jugador_en_cubierta = pygame.Rect(418, 334, 24, 18)

        self.assertEqual((self.mapa4.ancho, self.mapa4.alto), (30, 20))
        self.assertTrue(self.mapa4.tiles)
        self.assertTrue(self.mapa4.colisiona(cubierta))
        self.assertFalse(self.mapa4.colisiona(jugador_en_cubierta))
        self.assertTrue(self.mapa4.colisiona(jugador_en_cubierta.move(0, 1)))

    def test_jugador_no_atraviesa_cubierta_con_un_frame_retrasado(self):
        jugador = Player(
            430, 320, CARPETA_ARMA
        )

        jugador.movimiento_plataformas(0, 0.3, self.mapa4)

        self.assertTrue(self.mapa4.colisiona(jugador.hitbox.move(0, 1)))
        self.assertEqual(jugador.hitbox.bottom, 352)

    def test_mapa5_carga_sus_dos_capas_y_el_tileset_local(self):
        suelo = pygame.Rect(5 * 32, 8 * 32, 24, 18)
        pared = pygame.Rect(4 * 32, 4 * 32, 24, 18)

        self.assertEqual((self.mapa5.ancho, self.mapa5.alto), (30, 20))
        self.assertEqual(len(self.mapa5.capas), 2)
        self.assertTrue(self.mapa5.tiles)
        self.assertFalse(self.mapa5.colisiona(suelo))
        self.assertTrue(self.mapa5.colisiona(pared))

    def test_jugador_puede_recorrer_mapa5_y_llegar_a_casa(self):
        jugador = Player(
            160, 270, CARPETA_ARMA
        )
        tierra_sendero = pygame.Rect(9 * 32 + 4, 12 * 32 + 4, 24, 18)
        tierra_casa = pygame.Rect(20 * 32 + 4, 16 * 32 + 4, 24, 18)
        casa = pygame.Rect(24 * 32, 9 * 32, 64, 64)
        inicio = (
            jugador.hitbox.centerx // self.mapa5.tile_ancho,
            jugador.hitbox.centery // self.mapa5.tile_alto,
        )
        pendientes = deque([inicio])
        visitadas = {inicio}
        alcanzo_casa = False

        self.assertFalse(self.mapa5.colisiona(tierra_sendero))
        self.assertFalse(self.mapa5.colisiona(tierra_casa))
        while pendientes:
            x, y = pendientes.popleft()
            hitbox = jugador.hitbox.copy()
            hitbox.center = (
                x * self.mapa5.tile_ancho + self.mapa5.tile_ancho // 2,
                y * self.mapa5.tile_alto + self.mapa5.tile_alto // 2,
            )
            if hitbox.colliderect(casa):
                alcanzo_casa = True
            for siguiente in (
                (x + 1, y),
                (x - 1, y),
                (x, y + 1),
                (x, y - 1),
            ):
                if siguiente in visitadas:
                    continue
                candidato = jugador.hitbox.copy()
                candidato.center = (
                    siguiente[0] * self.mapa5.tile_ancho
                    + self.mapa5.tile_ancho // 2,
                    siguiente[1] * self.mapa5.tile_alto
                    + self.mapa5.tile_alto // 2,
                )
                if not self.mapa5.colisiona(candidato):
                    visitadas.add(siguiente)
                    pendientes.append(siguiente)

        self.assertTrue(alcanzo_casa)
        self.assertEqual(
            (
                min(x for x, _ in visitadas),
                min(y for _, y in visitadas),
                max(x for x, _ in visitadas),
                max(y for _, y in visitadas),
            ),
            (0, 0, self.mapa5.ancho - 1, self.mapa5.alto - 1),
        )

    def test_meta_del_nivel5_es_alcanzable_sin_atravesar_paredes(self):
        jugador = Player(
            160, 270, CARPETA_ARMA
        )
        meta = pygame.Rect(24 * 32, 9 * 32, 64, 64)
        inicio = (
            jugador.hitbox.centerx // self.mapa5.tile_ancho,
            jugador.hitbox.centery // self.mapa5.tile_alto,
        )
        pendientes = deque([inicio])
        visitadas = {inicio}
        alcanzable = False

        while pendientes:
            x, y = pendientes.popleft()
            hitbox = jugador.hitbox.copy()
            hitbox.center = (
                x * self.mapa5.tile_ancho + self.mapa5.tile_ancho // 2,
                y * self.mapa5.tile_alto + self.mapa5.tile_alto // 2,
            )
            if hitbox.colliderect(meta):
                alcanzable = True
                break
            for siguiente in (
                (x + 1, y),
                (x - 1, y),
                (x, y + 1),
                (x, y - 1),
            ):
                if siguiente in visitadas:
                    continue
                candidato = jugador.hitbox.copy()
                candidato.center = (
                    siguiente[0] * self.mapa5.tile_ancho
                    + self.mapa5.tile_ancho // 2,
                    siguiente[1] * self.mapa5.tile_alto
                    + self.mapa5.tile_alto // 2,
                )
                if not self.mapa5.colisiona(candidato):
                    visitadas.add(siguiente)
                    pendientes.append(siguiente)

        self.assertTrue(alcanzable)

    def test_personaje_puede_saltar_y_subir_por_escalera(self):
        jugador = Player(
            100, 544, CARPETA_ARMA
        )
        jugador.movimiento_plataformas(0, 1 / 60, self.mapa)
        self.assertTrue(jugador.en_suelo)
        posicion_suelo = jugador.hitbox.y

        jugador.movimiento_plataformas(
            0, 1 / 60, self.mapa, saltar=True
        )
        self.assertLess(jugador.hitbox.y, posicion_suelo)

        jugador_escalera = Player(
            7 * 32 + 16,
            544,
            CARPETA_ARMA,
        )
        jugador_escalera.movimiento_plataformas(0, 1 / 60, self.mapa)
        posicion_escalera = jugador_escalera.hitbox.y
        jugador_escalera.movimiento_plataformas(
            0, 1 / 60, self.mapa, escalada=1
        )
        self.assertTrue(jugador_escalera.en_escalera)
        self.assertLess(jugador_escalera.hitbox.y, posicion_escalera)

    def test_personaje_se_engancha_y_trepa_la_escalera_del_extremo(self):
        jugador = Player(
            656, 384, CARPETA_ARMA
        )
        dt = 1 / 60
        jugador.movimiento_plataformas(0, dt, self.mapa)

        for _ in range(15):
            jugador.movimiento_plataformas(4, dt, self.mapa, escalada=1)

        self.assertTrue(jugador.en_escalera)
        posicion_escalera = jugador.hitbox.y
        for _ in range(10):
            jugador.movimiento_plataformas(0, dt, self.mapa, escalada=1)

        self.assertLess(jugador.hitbox.y, posicion_escalera)
        self.assertEqual(jugador.velocidad_vertical, 0)

    def test_personaje_pisa_el_suelo_sin_quedar_suspendido(self):
        jugador = Player(
            100, 520, CARPETA_ARMA
        )

        for _ in range(120):
            jugador.movimiento_plataformas(0, 1 / 60, self.mapa)
            if jugador.en_suelo:
                break

        self.assertTrue(jugador.en_suelo)
        self.assertEqual(jugador.hitbox.bottom, 18 * self.mapa.tile_alto)

    def test_personaje_cae_al_salir_del_borde_de_una_plataforma(self):
        jugador = Player(
            320, 160, CARPETA_ARMA
        )
        dt = 1 / 60
        jugador.movimiento_plataformas(0, dt, self.mapa)

        self.assertTrue(jugador.en_suelo)
        self.assertEqual(jugador.hitbox.bottom, 6 * self.mapa.tile_alto)
        for _ in range(25):
            jugador.movimiento_plataformas(5, dt, self.mapa)

        self.assertFalse(jugador.en_suelo)
        self.assertGreater(jugador.velocidad_vertical, 0)
        self.assertGreater(jugador.hitbox.bottom, 6 * self.mapa.tile_alto)

    def test_escalera_conecta_el_suelo_con_el_arbol_final(self):
        jugador = Player(
            100, 544, CARPETA_ARMA
        )
        dt = 1 / 60
        for _ in range(28):
            jugador.movimiento_plataformas(5, dt, self.mapa)
        for _ in range(100):
            jugador.movimiento_plataformas(0, dt, self.mapa, escalada=1)
            if not jugador.en_escalera:
                break
        self.assertLess(jugador.hitbox.y, 224)
        for indice in range(12):
            jugador.movimiento_plataformas(
                5, dt, self.mapa, saltar=indice == 0
            )
        for _ in range(90):
            jugador.movimiento_plataformas(0, dt, self.mapa)
            if jugador.en_suelo:
                break
        self.assertTrue(jugador.en_suelo)
        for _ in range(30):
            if jugador.hitbox.centerx >= 405:
                break
            jugador.movimiento_plataformas(5, dt, self.mapa)
        for _ in range(90):
            jugador.movimiento_plataformas(0, dt, self.mapa)
            if jugador.en_suelo and jugador.hitbox.y > 500:
                break
        for _ in range(100):
            if jugador.hitbox.centerx >= 470:
                break
            jugador.movimiento_plataformas(5, dt, self.mapa)
        self.assertGreaterEqual(jugador.hitbox.centerx, 470)
        for indice in range(4):
            jugador.movimiento_plataformas(
                5, dt, self.mapa, saltar=indice == 0
            )
        for _ in range(90):
            jugador.movimiento_plataformas(0, dt, self.mapa)
            if jugador.en_suelo:
                break
        for pasos in (12, 12, 12, 10):
            for indice in range(pasos):
                jugador.movimiento_plataformas(
                    5, dt, self.mapa, saltar=indice == 0
                )
            for _ in range(90):
                jugador.movimiento_plataformas(0, dt, self.mapa)
                if jugador.en_suelo:
                    break
        for _ in range(100):
            jugador.movimiento_plataformas(0, dt, self.mapa, escalada=1)
            if not jugador.en_escalera:
                break
        for indice in range(10):
            jugador.movimiento_plataformas(
                5, dt, self.mapa, saltar=indice == 0
            )
        for _ in range(90):
            jugador.movimiento_plataformas(0, dt, self.mapa)
            if jugador.en_suelo:
                break
        for _ in range(100):
            if jugador.hitbox.centerx >= 820:
                break
            jugador.movimiento_plataformas(5, dt, self.mapa)
        self.assertGreaterEqual(jugador.hitbox.centerx, 820)

        meta = pygame.Rect(870, 120, 84, 84)
        alcanzo_meta = False
        for indice in range(35):
            jugador.movimiento_plataformas(
                5, dt, self.mapa, saltar=indice == 0
            )
            if jugador.hitbox.colliderect(meta):
                alcanzo_meta = True
                break

        self.assertTrue(alcanzo_meta)

    def test_armas_y_humo_quitan_el_fondo_blanco(self):
        archivos_imagen = (
            "espada_magica.jpg",
            "hacha.jpg",
            "humo.jpg",
            "monedas.jpg",
            "grifoagua.jpg",
            "rosaMonstruo.jpg",
            "puas.jpg",
        )
        rutas_imagen = tuple(
            CARPETA_IMAGENES / archivo for archivo in archivos_imagen
        ) + (CARPETA_ARMA,)
        for ruta in rutas_imagen:
            imagen = quitar_fondo_blanco(pygame.image.load(str(ruta)))
            esquinas = (
                (0, 0),
                (imagen.get_width() - 1, 0),
                (0, imagen.get_height() - 1),
                (imagen.get_width() - 1, imagen.get_height() - 1),
            )
            self.assertTrue(all(imagen.get_at(punto).a == 0 for punto in esquinas))

    def test_tocar_moneda_suma_cinco_una_sola_vez(self):
        jugador = pygame.Rect(10, 10, 20, 20)
        monedas = [pygame.Rect(15, 15, 12, 12), pygame.Rect(80, 80, 12, 12)]

        total = recoger_monedas(jugador, monedas, 7)

        self.assertEqual(total, 12)
        self.assertEqual(len(monedas), 1)
        self.assertEqual(recoger_monedas(jugador, monedas, total), 12)

    def test_cargador_limita_disparos_y_se_recarga_con_el_metodo(self):
        jugador = Player(
            100, 100, CARPETA_ARMA
        )

        self.assertEqual(jugador.municion, 30)
        for _ in range(30):
            self.assertTrue(jugador.disparar())
        self.assertEqual(jugador.municion, 0)
        self.assertFalse(jugador.disparar())

        jugador.recargar()

        self.assertEqual(jugador.municion, 30)
        self.assertTrue(jugador.disparar())
        self.assertEqual(jugador.municion, 29)

    def test_disparo_horizontal_alcanza_hitbox_baja_del_pirata(self):
        jugador = Player(
            430, 320, CARPETA_ARMA
        )
        jugador.apuntar("Derecha")
        proyectil = pygame.Rect(0, 0, 10, 10)
        proyectil.center = jugador.posicion_disparo()
        pirata = pygame.Rect(0, 0, 26, 22)
        pirata.center = (700, 340)

        impacto = False
        for _ in range(40):
            proyectil.x += 12
            if proyectil.colliderect(pirata):
                impacto = True
                break

        self.assertTrue(impacto)

    def test_espada_y_hacha_atacan_sin_disparar(self):
        for archivo in ("espada_magica.jpg", "hacha.jpg"):
            jugador = Player(
                100, 100, CARPETA_IMAGENES / archivo
            )

            jugador.atacar()

            self.assertTrue(jugador.atacando)
            self.assertFalse(jugador.disparar())
            self.assertEqual(jugador.municion, jugador.capacidad_municion)

    def test_sonido_del_hacha_se_detiene_al_terminar_el_ataque(self):
        jugador = Player(100, 100, CARPETA_IMAGENES / "hacha.jpg")

        jugador.atacar()
        self.assertEqual(jugador.sonido_hacha.get_num_channels(), 0)
        jugador.reproducir_sonido_ataque_hacha()
        self.assertGreater(jugador.sonido_hacha.get_num_channels(), 0)

        for _ in range(100):
            jugador.actualizar()
            if not jugador.atacando:
                break

        self.assertFalse(jugador.atacando)
        self.assertEqual(jugador.sonido_hacha.get_num_channels(), 0)

    def test_sonido_de_pasos_se_detiene_al_salir_del_nivel(self):
        jugador = Player(
            100, 100, CARPETA_ARMA
        )
        jugador.movimiento(5, 0)
        canal = jugador.canal_caminar

        self.assertIsNotNone(canal)
        self.assertTrue(canal.get_busy())

        jugador.detener_sonido_caminar()

        self.assertIsNone(jugador.canal_caminar)
        self.assertFalse(canal.get_busy())

    def test_dano_activa_el_destello_rojo_del_personaje(self):
        jugador = Player(
            100, 100, CARPETA_ARMA
        )

        jugador.recibir_dano(30)

        self.assertEqual(jugador.vida, 70)
        self.assertGreater(jugador.tiempo_danio, 0)
        jugador.actualizar(0.31)
        self.assertEqual(jugador.tiempo_danio, 0)


if __name__ == "__main__":
    unittest.main()
