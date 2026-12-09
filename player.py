import array
import pygame
from pathlib import Path
import constantes as const
from imagenes import ajustar_a_marco, quitar_fondo_blanco

#definir la clase Player
class Player:
    def __init__(self, x, y, ruta_arma=None):
        carpeta_proyecto = Path(__file__).parent
        carpeta_audio = carpeta_proyecto / "assets" / "audio"
        carpeta_sprites = Path(__file__).parent / "assets" / "sprites"
        self.sonido_ataque_3 = pygame.mixer.Sound(
            str(carpeta_audio / "laser5.wav")
        )
        self.sonido_ataque_2 = pygame.mixer.Sound(
            str(carpeta_audio / "knifesharpener1.flac")
        )
        self.sonido_ataque_4 = pygame.mixer.Sound(
            str(carpeta_audio / "gunfire_sfx.wav")
        )
        self.sonido_espada = pygame.mixer.Sound(
            str(carpeta_audio / "sonidoEspada.mp3")
        )
        self.sonido_hacha = pygame.mixer.Sound(
            str(carpeta_audio / "sonidoHacha.mp3")
        )
        self.canal_sonido_hacha = None
        sonido_caminar_original = pygame.mixer.Sound(
            str(carpeta_audio / "Corsica_S-Walking_on_snow_covered_gravel_02.flac")
        )
        formato_mezclador = pygame.mixer.get_init()
        if formato_mezclador is not None and formato_mezclador[1] == -16:
            muestras = array.array("h")
            muestras.frombytes(sonido_caminar_original.get_raw())
            muestras = array.array(
                "h",
                (
                    max(-32768, min(32767, muestra * 4))
                    for muestra in muestras
                ),
            )
            self.sonido_caminar = pygame.mixer.Sound(buffer=muestras.tobytes())
        else:
            self.sonido_caminar = sonido_caminar_original
        self.sonido_caminar.set_volume(1.0)
        self.canal_caminar = None
        self.sonido_curacion = pygame.mixer.Sound(
            str(carpeta_audio / "beber.mp3")
        )
        self.sprite_sheet = pygame.image.load(str(carpeta_sprites / "Walking_KG_1.png")).convert_alpha()
        self.attack_sheets = [
            pygame.image.load(str(carpeta_sprites / "Attack_KG_2.png")).convert_alpha(),
            pygame.image.load(str(carpeta_sprites / "Attack_KG_3.png")).convert_alpha(),
            pygame.image.load(str(carpeta_sprites / "Attack_KG_4.png")).convert_alpha(),
        ]
        self.drinking_sheet = pygame.image.load(str(carpeta_sprites / "Drinking_KG_1.png")).convert_alpha()
        self.dying_sheet = pygame.image.load(str(carpeta_sprites / "Dying_KG_1.png")).convert_alpha()
        self.shield_sheet = pygame.image.load(str(carpeta_sprites / "Shield_Up_KG_1.png")).convert_alpha()
        if ruta_arma is None:
            ruta_arma = carpeta_sprites / "arma.png"
            if not ruta_arma.exists():
                ruta_arma = carpeta_sprites / "arma.jpg"
        self.equipar_arma(ruta_arma)
        self.frames = self.cargar_frames(self.sprite_sheet, 100, 64, 7)
        self.attack_frames = [self.cargar_frames(sheet, 100, 64, sheet.get_width() // 100)
                              for sheet in self.attack_sheets]
        self.drinking_frames = self.cargar_frames(self.drinking_sheet, 100, 64, 7)
        self.dying_frames = self.cargar_frames(self.dying_sheet, 100, 64, 5)
        self.shield_frames = self.cargar_frames(self.shield_sheet, 100, 64, 7)
        self.frame_index = 0
        self.image = self.frames[self.frame_index]
        self.rect = self.image.get_rect(center=(x, y))
        self.hitbox = pygame.Rect(0, 0, 24, 18)
        self.hitbox.midbottom = self.rect.midbottom
        self.moviendo = False
        self.velocidad = const.VELOCIDAD
        self.direccion = "Derecha"
        self.direccion_disparo = "Derecha"
        self.estado = "normal"
        self.atacando = False
        self.tipo_ataque = 0
        self.velocidad_ataque = 0.3
        self.vida_maxima = 100
        self.vida = self.vida_maxima
        self.tiempo_danio = 0.0
        self.capacidad_municion = 30
        self.municion = self.capacidad_municion
        self.velocidad_estado = 0.2
        self.velocidad_vertical = 0.0
        self.en_suelo = False
        self.en_escalera = False
        self.tiempo_coyote = 0.0

    def equipar_arma(self, ruta_arma):
        nombre_archivo = Path(ruta_arma).stem
        self.arma_id = "arma_base" if nombre_archivo == "arma" else nombre_archivo
        self.arma_imagen = ajustar_a_marco(
            quitar_fondo_blanco(pygame.image.load(str(ruta_arma))),
            (54, 34),
        )

    def reproducir_sonido_impacto_arma(self):
        if self.arma_id == "espada_magica":
            self.sonido_espada.play()

    def reproducir_sonido_ataque_hacha(self):
        self.detener_sonido_ataque_hacha()
        self.canal_sonido_hacha = self.sonido_hacha.play()

    def detener_sonido_ataque_hacha(self):
        if self.canal_sonido_hacha is not None:
            self.canal_sonido_hacha.stop()
            self.canal_sonido_hacha = None

    def cargar_frames(self, sprite_sheet, ancho, alto, cantidad):
        frames = []
        for i in range(cantidad):
            frame = pygame.Surface((ancho, alto), pygame.SRCALPHA)
            frame.blit(sprite_sheet, (0, 0), (i * ancho, 0, ancho, alto))
            frames.append(frame)
        return frames

    def atacar(self, tipo=0):
        if self.estado == "normal":
            self.atacando = True
            self.tipo_ataque = max(0, min(tipo, len(self.attack_frames) - 1))
            self.frame_index = 0
            if self.arma_id not in ("espada_magica", "hacha"):
                if self.tipo_ataque == 0:
                    self.sonido_ataque_2.play()
                elif self.tipo_ataque == 2:
                    self.sonido_ataque_4.play()
                elif self.tipo_ataque == 1:
                    self.sonido_ataque_3.play()

    def disparar(self):
        if (
            self.arma_id != "arma_base"
            or self.estado in ("muriendo", "muerto")
            or self.municion <= 0
        ):
            return False
        self.municion -= 1
        return True

    def recargar(self):
        if (
            self.arma_id == "arma_base"
            and self.estado not in ("muriendo", "muerto")
        ):
            self.municion = self.capacidad_municion

    def apuntar(self, direccion):
        if direccion in ("Derecha", "Izquierda", "Arriba", "Abajo"):
            self.direccion_disparo = direccion

    def posicion_disparo(self):
        desplazamientos = {
            "Derecha": (36, 0),
            "Izquierda": (-36, 0),
            "Abajo": (0, 28),
            "Arriba": (0, -28),
        }
        desplazamiento_x, desplazamiento_y = desplazamientos[
            self.direccion_disparo
        ]
        return (
            self.hitbox.centerx + desplazamiento_x,
            self.hitbox.centery + desplazamiento_y,
        )

    def curar(self):
        if self.estado == "normal" and self.vida < self.vida_maxima:
            self.vida = min(self.vida + 25, self.vida_maxima)
            self.estado = "curando"
            self.frame_index = 0
            self.sonido_curacion.play()

    def recibir_dano(self, cantidad):
        if self.estado in ("muriendo", "muerto", "escudo"):
            return
        self.vida = max(0, self.vida - cantidad)
        self.tiempo_danio = 0.3
        if self.vida == 0:
            self.estado = "muriendo"
            self.frame_index = 0

    def activar_escudo(self):
        if self.estado == "normal":
            self.estado = "escudo"
            self.frame_index = 0

    def desactivar_escudo(self):
        if self.estado == "escudo":
            self.estado = "normal"
            self.frame_index = 0
            self.image = self._orientar(self.frames[0])

    def actualizar(self, dt=1/60):
        if self.estado != "normal":
            self.detener_sonido_ataque_hacha()
        self.tiempo_danio = max(0.0, self.tiempo_danio - dt)
        if self.estado == "muriendo":
            self.frame_index += self.velocidad_estado
            if self.frame_index >= len(self.dying_frames):
                self.frame_index = len(self.dying_frames) - 1
                self.estado = "muerto"
            self.image = self._orientar(self.dying_frames[int(self.frame_index)])
            return

        if self.estado == "muerto":
            self.image = self._orientar(self.dying_frames[-1])
            return

        if self.estado == "curando":
            self.frame_index += self.velocidad_estado
            if self.frame_index >= len(self.drinking_frames):
                self.estado = "normal"
                self.frame_index = 0
                self.image = self.frames[0]
                return
            self.image = self._orientar(self.drinking_frames[int(self.frame_index)])
            return

        if self.estado == "escudo":
            self.frame_index = min(
                self.frame_index + self.velocidad_estado,
                len(self.shield_frames) - 1,
            )
            self.image = self._orientar(self.shield_frames[int(self.frame_index)])
            return

        if self.atacando:
            self.frame_index += self.velocidad_ataque
            frames = self.attack_frames[self.tipo_ataque]
            if self.frame_index >= len(frames):
                self.atacando = False
                self.frame_index = 0
                self.image = self.frames[0]
                self.detener_sonido_ataque_hacha()
                return

            self.image = self._orientar(frames[int(self.frame_index)])
            return

        if self.moviendo:
            frame_actual = self.frames[int(self.frame_index)]
        else:
            self.frame_index = 0
            frame_actual = self.frames[0]
        self.image = self._orientar(frame_actual)

    def _orientar(self, frame):
        if self.direccion == "Izquierda":
            return pygame.transform.flip(frame, True, False)
        return frame

    def detener_sonido_caminar(self):
        if self.canal_caminar is not None:
            self.canal_caminar.stop()
            self.canal_caminar = None

    def movimiento(self, delta_x, delta_y, mapa=None):
        self.moviendo = False
        if self.estado in ("muriendo", "muerto"):
            self.detener_sonido_caminar()
            return

        if abs(delta_x) >= abs(delta_y) and delta_x:
            self.direccion_disparo = "Derecha" if delta_x > 0 else "Izquierda"
        elif delta_y:
            self.direccion_disparo = "Abajo" if delta_y > 0 else "Arriba"
        if delta_x and abs(delta_x) >= abs(delta_y):
            self.direccion = "Izquierda" if delta_x < 0 else "Derecha"
        for eje, delta in (("x", delta_x), ("y", delta_y)):
            desplazamiento = round(delta)
            if not desplazamiento:
                continue
            candidato = self.hitbox.copy()
            if eje == "x":
                candidato.x += desplazamiento
            else:
                candidato.y += desplazamiento
            if mapa is None or not mapa.colisiona(candidato):
                self.hitbox = candidato
                self.rect.midbottom = self.hitbox.midbottom
                self.moviendo = True

        if self.moviendo:
            if self.canal_caminar is None or not self.canal_caminar.get_busy():
                self.canal_caminar = self.sonido_caminar.play(loops=-1)
        else:
            self.detener_sonido_caminar()

        if self.moviendo and self.estado == "normal" and not self.atacando:
            self.frame_index = (self.frame_index + 0.2) % len(self.frames)

    def movimiento_plataformas(
        self, delta_x, dt, mapa, saltar=False, escalada=0
    ):
        # Evita atravesar tiles sólidos cuando un frame se retrasa.
        dt = min(dt, 1 / 30)
        estaba_en_escalera = self.en_escalera
        self.movimiento(delta_x, 0, mapa)
        self.en_escalera = mapa.toca_tiles(
            self.hitbox.inflate(24, 8), {41, 42}
        )

        if self.en_escalera and not saltar:
            self.velocidad_vertical = 0.0
            if escalada:
                desplazamiento_y = round(-escalada * self.velocidad * 1.5)
                candidato = self.hitbox.move(0, desplazamiento_y)
                if desplazamiento_y and not mapa.colisiona(candidato):
                    self.hitbox = candidato
                    self.rect.midbottom = self.hitbox.midbottom
                    self.moviendo = True
            self.en_suelo = self._hay_suelo(mapa)
            return

        if self.en_suelo or self.en_escalera or estaba_en_escalera:
            self.tiempo_coyote = 0.1
        else:
            self.tiempo_coyote = max(0.0, self.tiempo_coyote - dt)

        if saltar and (
            self.en_suelo
            or self.en_escalera
            or estaba_en_escalera
            or self.tiempo_coyote > 0
        ):
            self.velocidad_vertical = -360.0
            self.en_suelo = False
            self.en_escalera = False
            self.tiempo_coyote = 0.0

        self.velocidad_vertical = min(
            self.velocidad_vertical + 760.0 * dt, 430.0
        )
        desplazamiento_y = round(self.velocidad_vertical * dt)
        candidato = self.hitbox.move(0, desplazamiento_y)
        plataforma_y = (
            mapa.altura_plataforma(self.hitbox, candidato)
            if desplazamiento_y > 0
            else None
        )
        if desplazamiento_y and mapa.colisiona(candidato):
            if self.velocidad_vertical > 0:
                while not mapa.colisiona(self.hitbox.move(0, 1)):
                    self.hitbox.y += 1
                self.rect.midbottom = self.hitbox.midbottom
                self.en_suelo = True
            self.velocidad_vertical = 0.0
        elif plataforma_y is not None:
            self.hitbox.bottom = plataforma_y
            self.rect.midbottom = self.hitbox.midbottom
            self.en_suelo = True
            self.velocidad_vertical = 0.0
        else:
            self.hitbox = candidato
            self.rect.midbottom = self.hitbox.midbottom
            self.en_suelo = self._hay_suelo(mapa)
            if self.en_suelo and self.velocidad_vertical > 0:
                self.velocidad_vertical = 0.0

    def _hay_suelo(self, mapa):
        debajo = self.hitbox.move(0, 1)
        return mapa.colisiona(debajo) or (
            mapa.altura_plataforma(self.hitbox, debajo) is not None
        )

    def dibujar(self, interfaz):
        imagen = self.image
        if self.tiempo_danio > 0:
            imagen = self.image.copy()
            imagen.fill(
                (255, 75, 75),
                special_flags=pygame.BLEND_RGB_MULT,
            )
        interfaz.blit(imagen, self.rect)
        direccion = self.direccion_disparo
        if self.atacando and self.arma_id in ("espada_magica", "hacha"):
            frames = self.attack_frames[self.tipo_ataque]
            progreso = min(self.frame_index / max(1, len(frames) - 1), 1.0)
            giro_base = {
                "Derecha": 0,
                "Izquierda": 180,
                "Arriba": 90,
                "Abajo": -90,
            }[direccion]
            giro = giro_base - 70 + 140 * progreso
            desplazamiento = pygame.Vector2(34, 0).rotate(-giro)
            centro_arma = (
                round(self.rect.centerx + desplazamiento.x),
                round(self.rect.centery + desplazamiento.y),
            )
            arma = pygame.transform.rotate(self.arma_imagen, giro)
            interfaz.blit(arma, arma.get_rect(center=centro_arma))
            return
        if direccion == "Derecha":
            arma = self.arma_imagen
            arma_rect = arma.get_rect(center=(self.rect.centerx + 29, self.rect.centery + 3))
        elif direccion == "Izquierda":
            arma = pygame.transform.flip(self.arma_imagen, True, False)
            arma_rect = arma.get_rect(center=(self.rect.centerx - 29, self.rect.centery + 3))
        elif direccion == "Arriba":
            arma = pygame.transform.rotate(self.arma_imagen, 90)
            arma_rect = arma.get_rect(center=(self.rect.centerx, self.rect.centery - 25))
        else:
            arma = pygame.transform.rotate(self.arma_imagen, -90)
            arma_rect = arma.get_rect(center=(self.rect.centerx, self.rect.centery + 25))
        interfaz.blit(arma, arma_rect)
            
