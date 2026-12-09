import unittest

from tesoro import TesoroBarco


class TesoroBarcoTests(unittest.TestCase):
    def test_solo_la_llave_del_pirata_abre_el_cofre_y_otorga_recompensas(self):
        tesoro = TesoroBarco()

        self.assertFalse(tesoro.abrir())
        self.assertFalse(tesoro.abierto)

        tesoro.obtener_llave_pirata()

        self.assertTrue(tesoro.abrir())
        self.assertTrue(tesoro.abierto)
        self.assertTrue(tesoro.llave_dorada)
        self.assertTrue(tesoro.mapa_familia)

    def test_cofre_no_entrega_la_recompensa_dos_veces(self):
        tesoro = TesoroBarco()
        tesoro.obtener_llave_pirata()

        self.assertTrue(tesoro.abrir())
        self.assertFalse(tesoro.abrir())


if __name__ == "__main__":
    unittest.main()
