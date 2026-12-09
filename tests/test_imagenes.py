import unittest

import pygame

from imagenes import ajustar_a_pantalla_completa


class ImagenesTests(unittest.TestCase):
    def test_ajustar_a_pantalla_completa_recorta_sin_dejar_margenes(self):
        imagen = pygame.Surface((4, 2))
        imagen.fill((255, 0, 0))
        imagen.fill((0, 255, 0), (1, 0, 1, 2))
        imagen.fill((0, 0, 255), (2, 0, 1, 2))
        imagen.fill((255, 255, 0), (3, 0, 1, 2))

        ajustada = ajustar_a_pantalla_completa(imagen, (2, 2))

        self.assertEqual(ajustada.get_size(), (2, 2))
        self.assertEqual(ajustada.get_at((0, 0))[:3], (0, 255, 0))
        self.assertEqual(ajustada.get_at((1, 0))[:3], (0, 0, 255))


if __name__ == "__main__":
    unittest.main()
