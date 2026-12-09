from pathlib import Path
from collections import deque
from math import sin
import random

import pygame

from mapa import Mapa
from player import Player
from imagenes import (
    ajustar_a_marco,
    ajustar_a_pantalla_completa,
    quitar_fondo_blanco,
)
from monedas import recoger_monedas
from game_state import GameState
from tesoro import TesoroBarco
from patrullaje import (
    EstadoPatrulla,
    PatrullaBasica,
    PatrullaIA,
    PatrullaWaypoints,
    TOLERANCIA_WAYPOINT,
    cargar_ruta_poligonal,
    cargar_waypoints,
)
import constantes as const


class Bala:
    def __init__(self, x, y, direccion, danio=20):
        self.rect = pygame.Rect(0, 0, 10, 10)
        self.rect.center = (x, y)
        self.direccion = direccion
        self.posicion = pygame.Vector2(x, y)
        self.velocidad = 12
        self.danio = danio
        self.color = (255, 190, 35)
        self.borde = (255, 235, 130)

    def actualizar(self):
        if self.direccion == "Derecha":
            self.posicion.x += self.velocidad
        elif self.direccion == "Izquierda":
            self.posicion.x -= self.velocidad
        elif self.direccion == "Abajo":
            self.posicion.y += self.velocidad
        else:
            self.posicion.y -= self.velocidad
        self.rect.center = round(self.posicion.x), round(self.posicion.y)

    def dibujar(self, superficie):
        pygame.draw.rect(superficie, self.color, self.rect)
        pygame.draw.rect(superficie, self.borde, self.rect, 2)


class HumoGolpe:
    def __init__(self, origen, destino):
        self.origen = pygame.Vector2(origen)
        self.destino = pygame.Vector2(destino)
        self.tiempo = 0.0
        self.duracion = 0.38

    def actualizar(self, dt):
        self.tiempo += dt

    def dibujar(self, superficie):
        progreso = min(self.tiempo / self.duracion, 1.0)
        desplazamiento = self.destino - self.origen
        for indice in range(6):
            fraccion = (indice + 1) / 7
            centro = self.origen + desplazamiento * fraccion
            centro.y -= progreso * 13
            radio = 4 + round(progreso * 5) + indice % 2
            alpha = max(0, round(190 * (1 - progreso)))
            nube = pygame.Surface((radio * 2 + 2, radio * 2 + 2), pygame.SRCALPHA)
            pygame.draw.circle(
                nube,
                (155, 160, 168, alpha),
                (radio + 1, radio + 1),
                radio,
            )
            pygame.draw.circle(
                nube,
                (210, 212, 216, alpha // 2),
                (radio, radio),
                max(1, radio // 2),
            )
            superficie.blit(nube, nube.get_rect(center=(round(centro.x), round(centro.y))))


class ProyectilGolem:
    def __init__(self, origen, objetivo, danio=12):
        self.posicion = pygame.Vector2(origen)
        self.direccion = pygame.Vector2(objetivo) - self.posicion
        if self.direccion.length_squared():
            self.direccion.normalize_ip()
        self.velocidad = 230
        self.danio = danio
        self.radio = 9
        self.rect = pygame.Rect(0, 0, self.radio * 2, self.radio * 2)
        self.rect.center = round(self.posicion.x), round(self.posicion.y)

    def actualizar(self, dt):
        self.posicion += self.direccion * self.velocidad * dt
        self.rect.center = round(self.posicion.x), round(self.posicion.y)

    def dibujar(self, superficie):
        pygame.draw.circle(superficie, (95, 35, 145), self.rect.center, self.radio + 4)
        pygame.draw.circle(superficie, (180, 75, 230), self.rect.center, self.radio)
        pygame.draw.circle(
            superficie,
            (245, 205, 255),
            (self.rect.centerx - 3, self.rect.centery - 3),
            3,
        )


def animar_imagen_enemigo(imagen, estado, tiempo, direccion_x):
    animada = pygame.transform.flip(imagen, direccion_x < 0, False)
    desplazamiento_x = 0
    desplazamiento_y = 0
    if estado == "quieto":
        desplazamiento_y = round(sin(tiempo * 4) * 2)
    elif estado == "caminar":
        desplazamiento_y = round(abs(sin(tiempo * 14)) * 3)
        factor = 1 + sin(tiempo * 14) * 0.045
        animada = pygame.transform.smoothscale(
            animada,
            (max(1, round(animada.get_width() * factor)), animada.get_height()),
        )
    elif estado == "saltar":
        desplazamiento_y = -7
        animada = pygame.transform.rotate(animada, -direccion_x * 8)
    elif estado == "atacar":
        desplazamiento_x = direccion_x * 8
        animada = pygame.transform.rotate(animada, -direccion_x * 6)
    elif estado == "recibir_danio":
        animada = animada.copy()
        animada.fill((115, 0, 0, 0), special_flags=pygame.BLEND_RGBA_ADD)
    elif estado == "morir":
        animada = pygame.transform.rotate(animada, direccion_x * 18)
        animada.set_alpha(max(0, round(255 * (1 - tiempo / 0.8))))
    return animada, desplazamiento_x, desplazamiento_y


class Enemigo:
    def __init__(
        self,
        nombre,
        imagen,
        posicion,
        vida,
        danio,
        velocidad,
        patrulla,
        desplazamiento_sprite_y=0,
        radio_persecucion=None,
        puede_saltar=False,
        persecucion_2d=False,
        ataque_cercano=True,
    ):
        self.nombre = nombre
        self.imagen = imagen
        self.desplazamiento_sprite_y = desplazamiento_sprite_y
        self.rect = imagen.get_rect(center=posicion)
        self.hitbox = pygame.Rect(0, 0, 26, 22)
        self.hitbox.center = posicion
        self.vida = vida
        self.vida_maxima = vida
        self.danio = danio
        self.velocidad = velocidad
        self.ataque_restante = 0.0
        self.ruta_restante = 0.0
        self.camino = []
        self.objetivo_celda = None
        self.patrulla = patrulla
        self.radio_persecucion = radio_persecucion
        self.puede_saltar = puede_saltar
        self.persecucion_2d = persecucion_2d
        self.ataque_cercano = ataque_cercano
        self.velocidad_vertical = 0.0
        self.direccion_x = 1
        self.direccion_y = 1
        self.objetivo_ruta = None
        self.estado_patrulla = None
        self.estado_animacion = "quieto"
        self.tiempo_animacion = 0.0
        self.tiempo_danio = 0.0
        self.tiempo_ataque_animacion = 0.0
        self.tiempo_muerte = 0.0

    def actualizar(self, dt, mapa, jugador):
        self.tiempo_animacion += dt
        if self.vida <= 0:
            self.tiempo_muerte += dt
            return

        self.ataque_restante = max(0.0, self.ataque_restante - dt)
        self.tiempo_danio = max(0.0, self.tiempo_danio - dt)
        self.tiempo_ataque_animacion = max(
            0.0, self.tiempo_ataque_animacion - dt
        )
        posicion_anterior = self.hitbox.center
        distancia_jugador = pygame.Vector2(
            jugador.hitbox.centerx - self.hitbox.centerx,
            jugador.hitbox.centery - self.hitbox.centery,
        ).length()
        if (
            self.radio_persecucion is not None
            and distancia_jugador <= self.radio_persecucion
        ):
            if self.puede_saltar:
                self._perseguir_saltando(dt, mapa, jugador)
            elif self.persecucion_2d:
                self._perseguir(
                    dt, mapa, jugador, velocidad_persecucion=self.velocidad
                )
            else:
                self._perseguir_directo(dt, mapa, jugador)
        elif self.patrulla is None:
            if self.radio_persecucion is None:
                self._perseguir_directo(dt, mapa, jugador)
        elif isinstance(self.patrulla, PatrullaIA):
            estado = self.patrulla.actualizar_estado(
                self.hitbox.center, jugador.hitbox.center
            )
            if estado != self.estado_patrulla:
                self.camino = []
                self.ruta_restante = 0.0
                self.objetivo_ruta = None
                self.estado_patrulla = estado
            if estado == EstadoPatrulla.CHASE:
                self._perseguir(dt, mapa, jugador)
            else:
                self._seguir_waypoint(
                    dt,
                    mapa,
                    self.patrulla.ruta,
                    avanzar=estado == EstadoPatrulla.PATROL,
                    velocidad=self.velocidad,
                )
        elif isinstance(self.patrulla, PatrullaWaypoints):
            self._seguir_waypoint(
                dt,
                mapa,
                self.patrulla,
                avanzar=True,
                velocidad=self.velocidad,
            )
        else:
            siguiente = self.patrulla.actualizar(
                self.hitbox.center, self.velocidad, dt
            )
            if self.patrulla.eje == "horizontal":
                desplazamiento_x = round(
                    siguiente.x - self.hitbox.centerx
                )
                candidato = self.hitbox.move(desplazamiento_x, 0)
                self.direccion_x = self.patrulla.direccion
                if desplazamiento_x and mapa.colisiona(candidato):
                    self.patrulla.direccion *= -1
                    self.direccion_x = self.patrulla.direccion
                else:
                    self.hitbox = candidato
                    self.rect.center = self.hitbox.center
            else:
                self.direccion_y = self.patrulla.direccion
                self._mover_directo(siguiente, mapa)

        if (
            self.ataque_cercano
            and distancia_jugador <= 34
            and self.ataque_restante == 0
        ):
            jugador.recibir_dano(self.danio)
            self.ataque_restante = 1.2
            self.tiempo_ataque_animacion = 0.36

        desplazamiento = pygame.Vector2(self.hitbox.center) - posicion_anterior
        if self.tiempo_danio > 0:
            self.estado_animacion = "recibir_danio"
        elif self.tiempo_ataque_animacion > 0:
            self.estado_animacion = "atacar"
        elif abs(desplazamiento.y) > 1:
            self.estado_animacion = "saltar"
        elif desplazamiento.length_squared():
            self.estado_animacion = "caminar"
        else:
            self.estado_animacion = "quieto"

    def _perseguir_directo(self, dt, mapa, jugador):
        desplazamiento = pygame.Vector2(jugador.hitbox.center) - self.hitbox.center
        desplazamiento.y = 0
        if not desplazamiento.length_squared():
            return
        self.direccion_x = 1 if desplazamiento.x >= 0 else -1
        desplazamiento.scale_to_length(
            min(self.velocidad * dt, desplazamiento.length())
        )
        candidato = self.hitbox.move(round(desplazamiento.x), round(desplazamiento.y))
        if not mapa.colisiona(candidato):
            self.hitbox = candidato
            self.rect.center = self.hitbox.center

    def _direccion_hacia_caida(self, mapa):
        direcciones_bloqueadas = set()
        for distancia in range(4, mapa.ancho_px, 4):
            for direccion in (-1, 1):
                if direccion in direcciones_bloqueadas:
                    continue
                candidato = self.hitbox.move(direccion * distancia, 0)
                if mapa.colisiona(candidato):
                    direcciones_bloqueadas.add(direccion)
                    continue
                debajo = candidato.move(0, 1)
                if (
                    not mapa.colisiona(debajo)
                    and mapa.altura_plataforma(candidato, debajo) is None
                ):
                    return direccion
            if len(direcciones_bloqueadas) == 2:
                break
        return None

    def _perseguir_saltando(self, dt, mapa, jugador):
        diferencia_x = jugador.hitbox.centerx - self.hitbox.centerx
        desplazamiento_x = round(
            max(-self.velocidad * dt, min(self.velocidad * dt, diferencia_x))
        )
        candidato_x = self.hitbox.move(desplazamiento_x, 0)
        bloqueado = desplazamiento_x != 0 and mapa.colisiona(candidato_x)
        debajo = self.hitbox.move(0, 1)
        en_suelo = mapa.colisiona(debajo) or (
            mapa.altura_plataforma(self.hitbox, debajo) is not None
        )
        objetivo_mas_bajo = (
            jugador.hitbox.top > self.hitbox.bottom + 12
        )
        if en_suelo and objetivo_mas_bajo:
            direccion_caida = self._direccion_hacia_caida(mapa)
            if direccion_caida is not None:
                desplazamiento_x = direccion_caida * max(
                    1, round(self.velocidad * dt)
                )
                candidato_x = self.hitbox.move(desplazamiento_x, 0)
                bloqueado = mapa.colisiona(candidato_x)
        objetivo_elevado = (
            jugador.hitbox.bottom < self.hitbox.bottom - 20
        )

        if en_suelo and (objetivo_elevado or bloqueado):
            self.velocidad_vertical = -560.0
        if desplazamiento_x and not bloqueado:
            self.hitbox = candidato_x

        self.velocidad_vertical = min(
            self.velocidad_vertical + 760.0 * dt, 430.0
        )
        desplazamiento_y = round(self.velocidad_vertical * dt)
        candidato_y = self.hitbox.move(0, desplazamiento_y)
        plataforma_y = (
            mapa.altura_plataforma(self.hitbox, candidato_y)
            if desplazamiento_y > 0
            else None
        )
        if desplazamiento_y and mapa.colisiona(candidato_y):
            if self.velocidad_vertical > 0:
                while not mapa.colisiona(self.hitbox.move(0, 1)):
                    self.hitbox.y += 1
            self.velocidad_vertical = 0.0
        elif plataforma_y is not None:
            self.hitbox.bottom = plataforma_y
            self.velocidad_vertical = 0.0
        else:
            self.hitbox = candidato_y

        self.rect.center = self.hitbox.center

    def _perseguir(self, dt, mapa, jugador, velocidad_persecucion=None):
        self.ruta_restante = max(0.0, self.ruta_restante - dt)
        celda_objetivo = (
            jugador.hitbox.centerx // mapa.tile_ancho,
            jugador.hitbox.centery // mapa.tile_alto,
        )
        if self.ruta_restante == 0 and (
            not self.camino or celda_objetivo != self.objetivo_celda
        ):
            self.camino = encontrar_camino(
                mapa,
                self.hitbox,
                jugador.hitbox,
                distancia_objetivo=TOLERANCIA_WAYPOINT,
            )
            self.objetivo_celda = celda_objetivo
            self.ruta_restante = 0.25

        velocidad = (
            self.patrulla.velocidad_persecucion
            if velocidad_persecucion is None
            else velocidad_persecucion
        )
        self._mover_por_camino(dt, mapa, velocidad)

    def _seguir_waypoint(self, dt, mapa, ruta, avanzar, velocidad):
        if avanzar and ruta.avanzar_si_llego(self.hitbox.center):
            self.camino = []
            self.ruta_restante = 0.0
        if self.objetivo_ruta != ruta.indice:
            self.camino = []
            self.ruta_restante = 0.0
            self.objetivo_ruta = ruta.indice

        self.ruta_restante = max(0.0, self.ruta_restante - dt)
        if self.ruta_restante == 0 and not self.camino:
            objetivo = pygame.Rect(0, 0, 2, 2)
            objetivo.center = round(ruta.objetivo.x), round(ruta.objetivo.y)
            self.camino = encontrar_camino(
                mapa,
                self.hitbox,
                objetivo,
                distancia_objetivo=TOLERANCIA_WAYPOINT,
            )
            self.ruta_restante = 0.25
        self._mover_por_camino(dt, mapa, velocidad)

    def _mover_por_camino(self, dt, mapa, velocidad):
        if self.camino:
            siguiente_punto = pygame.Vector2(self.camino[0])
            desplazamiento = siguiente_punto - self.hitbox.center
            distancia = desplazamiento.length()
            paso = velocidad * dt
            if distancia <= paso:
                if desplazamiento.x:
                    self.direccion_x = 1 if desplazamiento.x > 0 else -1
                self.hitbox.center = siguiente_punto
                self.camino.pop(0)
            elif distancia:
                if abs(desplazamiento.x) >= abs(desplazamiento.y):
                    movimiento_x = round(
                        max(-paso, min(paso, desplazamiento.x))
                    )
                    movimiento_y = 0
                else:
                    movimiento_x = 0
                    movimiento_y = round(
                        max(-paso, min(paso, desplazamiento.y))
                    )
                if movimiento_x:
                    self.direccion_x = 1 if movimiento_x > 0 else -1
                candidato = self.hitbox.move(movimiento_x, movimiento_y)
                if not mapa.colisiona(candidato):
                    self.hitbox = candidato
            self.rect.center = self.hitbox.center

    def _mover_directo(self, destino, mapa):
        desplazamiento = pygame.Vector2(destino) - self.hitbox.center
        if desplazamiento.x:
            self.direccion_x = 1 if desplazamiento.x > 0 else -1
            movimiento_x = round(desplazamiento.x)
            candidato = self.hitbox.move(movimiento_x, 0)
            if not mapa.colisiona(candidato):
                self.hitbox = candidato
        if desplazamiento.y:
            movimiento_y = round(desplazamiento.y)
            candidato = self.hitbox.move(0, movimiento_y)
            if not mapa.colisiona(candidato):
                self.hitbox = candidato
        self.rect.center = self.hitbox.center

    def recibir_dano(self, cantidad):
        if self.vida <= 0:
            return
        self.vida = max(0, self.vida - cantidad)
        self.tiempo_danio = 0.3
        if self.vida == 0:
            self.tiempo_muerte = 0.0

    def dibujar(self, superficie, fuente):
        if self.vida <= 0 and self.tiempo_muerte >= 0.8:
            return
        estado = "morir" if self.vida <= 0 else self.estado_animacion
        tiempo = self.tiempo_muerte if self.vida <= 0 else self.tiempo_animacion
        imagen, desplazamiento_x, desplazamiento_y = animar_imagen_enemigo(
            self.imagen, estado, tiempo, self.direccion_x
        )
        rectangulo_imagen = imagen.get_rect(
            center=(
                self.rect.centerx + desplazamiento_x,
                self.rect.centery
                + self.desplazamiento_sprite_y
                + desplazamiento_y,
            )
        )
        superficie.blit(imagen, rectangulo_imagen)
        if estado == "atacar":
            inicio = (
                self.rect.centerx + self.direccion_x * 16,
                self.rect.centery - 2,
            )
            fin = (
                self.rect.centerx + self.direccion_x * 35,
                self.rect.centery - 10,
            )
            pygame.draw.line(superficie, (255, 225, 125), inicio, fin, 4)
        barra_ancho = 64
        barra_x = self.rect.centerx - barra_ancho // 2
        barra_y = rectangulo_imagen.top - 20
        pygame.draw.rect(superficie, (45, 30, 28), (barra_x, barra_y, barra_ancho, 8))
        pygame.draw.rect(
            superficie,
            (190, 62, 48),
            (
                barra_x,
                barra_y,
                round(barra_ancho * max(0, self.vida) / self.vida_maxima),
                8,
            ),
        )
        texto_vida = fuente.render(
            f"{self.vida}/{self.vida_maxima}", True, (245, 242, 226)
        )
        superficie.blit(
            texto_vida,
            texto_vida.get_rect(center=(self.rect.centerx, barra_y - 7)),
        )


def encontrar_camino(mapa, hitbox, objetivo, distancia_objetivo=52):
    columnas = mapa.ancho
    filas = mapa.alto
    tile_ancho = mapa.tile_ancho
    tile_alto = mapa.tile_alto
    inicio = (
        min(hitbox.centerx // tile_ancho, columnas - 1),
        min(hitbox.centery // tile_alto, filas - 1),
    )
    objetivo_celda = (
        min(max(objetivo.centerx // tile_ancho, 0), columnas - 1),
        min(max(objetivo.centery // tile_alto, 0), filas - 1),
    )

    def celda_transitable(celda):
        x, y = celda
        candidato = hitbox.copy()
        candidato.center = (
            x * tile_ancho + tile_ancho // 2,
            y * tile_alto + tile_alto // 2,
        )
        return not mapa.colisiona(candidato)

    pendientes = deque([inicio])
    anteriores = {inicio: None}
    destino = None
    while pendientes:
        actual = pendientes.popleft()
        centro = pygame.Vector2(
            actual[0] * tile_ancho + tile_ancho // 2,
            actual[1] * tile_alto + tile_alto // 2,
        )
        if centro.distance_to(objetivo.center) <= distancia_objetivo:
            destino = actual
            break

        for siguiente in (
            (actual[0] - 1, actual[1]),
            (actual[0] + 1, actual[1]),
            (actual[0], actual[1] - 1),
            (actual[0], actual[1] + 1),
        ):
            if (
                0 <= siguiente[0] < columnas
                and 0 <= siguiente[1] < filas
                and siguiente not in anteriores
                and celda_transitable(siguiente)
            ):
                anteriores[siguiente] = actual
                pendientes.append(siguiente)

    if destino is None:
        return []

    camino = []
    while destino != inicio:
        camino.append(
            (
                destino[0] * tile_ancho + tile_ancho // 2,
                destino[1] * tile_alto + tile_alto // 2,
            )
        )
        destino = anteriores[destino]
    camino.reverse()
    centro_inicio = (
        inicio[0] * tile_ancho + tile_ancho // 2,
        inicio[1] * tile_alto + tile_alto // 2,
    )
    if hitbox.center != centro_inicio:
        camino.insert(0, centro_inicio)
    return camino


def crear_enemigos(carpeta_proyecto, waypoints, rutas_personalizadas=None):
    carpeta_sprites = carpeta_proyecto / "assets" / "sprites"
    rutas_personalizadas = rutas_personalizadas or {}
    configuracion = (
        (
            "Enemigo 2", "enemigo2.jpg", (700, 240), 600, 10, 75,
            (60, 62), "basica", "horizontal", 220,
        ),
        (
            "Enemigo 3", "enemigo3.jpg", None, 300, 12, 85,
            (58, 58), "waypoints", None, None,
        ),
        (
            "Enemigo 4", "enemigo4.jpg", None, 200, 15, 95,
            (58, 62), "ia", None, None,
        ),
    )
    enemigos = []
    for (
        nombre,
        archivo,
        posicion,
        vida,
        danio,
        velocidad,
        tamano,
        tipo_patrulla,
        eje,
        distancia,
    ) in configuracion:
        if posicion is None:
            if archivo in rutas_personalizadas:
                posicion = tuple(rutas_personalizadas[archivo][0])
            else:
                indice_inicio = 0 if tipo_patrulla == "waypoints" else 2
                posicion = tuple(waypoints[indice_inicio])
        imagen = quitar_fondo_blanco(
            pygame.image.load(str(carpeta_sprites / archivo))
        )
        imagen = pygame.transform.smoothscale(imagen, tamano)
        if archivo in rutas_personalizadas:
            patrulla = PatrullaWaypoints(
                rutas_personalizadas[archivo], velocidad, posicion
            )
        elif tipo_patrulla == "basica":
            patrulla = PatrullaBasica(
                posicion, eje=eje, distancia=distancia
            )
        elif tipo_patrulla == "waypoints":
            patrulla = PatrullaWaypoints(waypoints, velocidad, posicion)
        else:
            patrulla = PatrullaIA(
                waypoints,
                velocidad=velocidad,
                multiplicador_persecucion=1.6,
                radio_deteccion=150,
                radio_perdida=230,
                posicion_inicial=posicion,
            )
        enemigos.append(
            Enemigo(
                nombre,
                imagen,
                posicion,
                vida,
                danio,
                velocidad,
                patrulla,
                radio_persecucion=180,
            )
        )
    return enemigos


def crear_enemigos_nivel5(carpeta_proyecto):
    imagen_final = pygame.transform.smoothscale(
        quitar_fondo_blanco(
            pygame.image.load(
                str(
                    carpeta_proyecto
                    / "assets"
                    / "images"
                    / "enemigosfinales.jpg"
                )
            )
        ),
        (58, 60),
    )
    posiciones = (
        (320, 240),
        (480, 240),
        (624, 240),
        (672, 448),
        (800, 360),
    )
    enemigos_nivel5 = []
    for indice, posicion in enumerate(posiciones, start=1):
        enemigos_nivel5.append(
            Enemigo(
                f"Enemigo final {indice}",
                imagen_final,
                posicion,
                vida=60,
                danio=12,
                velocidad=65,
                patrulla=None,
                radio_persecucion=1200,
                persecucion_2d=True,
            )
        )
    return enemigos_nivel5


def crear_zona_ataque(jugador):
    zona_ataque = pygame.Rect(0, 0, 56, 58)
    if jugador.direccion_disparo == "Derecha":
        zona_ataque.midleft = jugador.hitbox.midright
    elif jugador.direccion_disparo == "Izquierda":
        zona_ataque.midright = jugador.hitbox.midleft
    elif jugador.direccion_disparo == "Arriba":
        zona_ataque.midbottom = jugador.hitbox.midtop
    else:
        zona_ataque.midtop = jugador.hitbox.midbottom
    return zona_ataque


def registrar_numero_por_derrota(enemigo):
    global numero_modal_activo, numero_modal_valor
    global numero_mapa_rect, numero_mapa_valor
    if (
        nivel == 2
        and enemigo.nombre == "Enemigo 2"
        and codigo_numeros[1] is None
    ):
        codigo_numeros[1] = 6
        numero_mapa_rect = None
        numero_mapa_valor = None
        numero_modal_activo = True
        numero_modal_valor = 6
    elif (
        nivel == 3
        and enemigo.nombre == "Monstruo rosa"
        and codigo_numeros[2] is None
    ):
        codigo_numeros[2] = 1
        numero_mapa_rect = None
        numero_mapa_valor = None
        numero_modal_activo = True
        numero_modal_valor = 1
    elif (
        nivel == 4
        and enemigo.nombre == "Pirata"
        and codigo_numeros[3] is None
    ):
        codigo_numeros[3] = 8
        numero_mapa_rect = None
        numero_mapa_valor = None
        numero_modal_activo = True
        numero_modal_valor = 8


def registrar_llave_pirata_por_derrota(enemigo):
    global mensaje_tesoro, tiempo_mensaje_tesoro
    if (
        nivel == 4
        and enemigo.nombre == "Pirata"
        and not tesoro_barco.llave_pirata
    ):
        tesoro_barco.obtener_llave_pirata()
        mensaje_tesoro = "¡Obtuviste la llave del pirata! Busca el cofre."
        tiempo_mensaje_tesoro = 4.0


def registrar_derrota_enemigo(enemigo):
    global enemigos_derrotados_total
    enemigos_derrotados_total += 1
    registrar_numero_por_derrota(enemigo)
    registrar_llave_pirata_por_derrota(enemigo)


def aplicar_ataque_jugador(tipo_ataque, es_tecla_a=False):
    global vida_golem, puntaje, victoria_pendiente, golem_tiempo_muerte
    global enemigos_derrotados_total
    global golem_tiempo_danio, canal_victoria
    if player.estado != "normal" or player.atacando:
        return

    player.atacar(tipo_ataque)
    if es_tecla_a and player.arma_id == "hacha":
        player.reproducir_sonido_ataque_hacha()
    zona_ataque = crear_zona_ataque(player)
    if nivel == 1 and vida_golem > 0:
        if zona_ataque.colliderect(golem_hitbox):
            player.reproducir_sonido_impacto_arma()
            vida_golem = max(0, vida_golem - 25)
            golem_tiempo_danio = 0.3
            if vida_golem == 0:
                puntaje += 20
                enemigos_derrotados_total += 1
                victoria_pendiente = True
                golem_tiempo_muerte = 0.0
                sonido_golem_caminar.stop()
                pygame.mixer.music.stop()
                canal_victoria = sonido_victoria.play()
    elif nivel in (2, 3, 4, 5):
        for enemigo in enemigos:
            if enemigo.vida > 0 and zona_ataque.colliderect(enemigo.hitbox):
                player.reproducir_sonido_impacto_arma()
                enemigo.recibir_dano(25)
                if enemigo.vida == 0:
                    if enemigo is jefe_final_nivel5:
                        sonido_risa_jefe_final.stop()
                    puntaje += 30 if nivel == 4 else 10
                    registrar_derrota_enemigo(enemigo)
                break


def dibujar_corazon(superficie, centro, tamano, lleno):
    """Dibuja un corazón lleno o vacío para que la vida sea legible sin color."""
    x, y = centro
    radio = max(3, tamano // 4)
    color = (226, 65, 75) if lleno else (105, 110, 125)
    pygame.draw.circle(superficie, color, (x - radio, y - radio // 2), radio)
    pygame.draw.circle(superficie, color, (x + radio, y - radio // 2), radio)
    pygame.draw.polygon(
        superficie,
        color,
        [(x - tamano // 2, y - radio // 2), (x + tamano // 2, y - radio // 2), (x, y + tamano // 2)],
    )
    if not lleno:
        pygame.draw.line(superficie, (30, 34, 45), (x - radio, y - radio // 2), (x + radio, y + radio), 2)
        pygame.draw.line(superficie, (30, 34, 45), (x + radio, y - radio // 2), (x - radio, y + radio), 2)


def dibujar_barra_estado(superficie, rectangulo, valor, color, etiqueta):
    pygame.draw.rect(superficie, (38, 42, 55), rectangulo, border_radius=5)
    relleno = rectangulo.copy()
    relleno.width = round(rectangulo.width * max(0, min(valor, 100)) / 100)
    pygame.draw.rect(superficie, color, relleno, border_radius=5)
    texto = fuente_pequena.render(f"{etiqueta} {round(valor)}%", True, (245, 242, 226))
    superficie.blit(texto, (rectangulo.x, rectangulo.y - 17))


COLORES_CODIGO = (
    (232, 75, 120),
    (244, 184, 55),
    (69, 124, 238),
    (137, 75, 48),
)
INDICES_CODIGO_POR_COLOR = (3, 1, 0, 2)
CODIGO_CORRECTO = (8, 6, 2, 1)


def codigo_en_orden_de_color(codigo):
    return tuple(codigo[indice] for indice in INDICES_CODIGO_POR_COLOR)


def dibujar_hud(
    superficie,
    jugador,
    estado,
    agua,
    energia,
    monedas=0,
    corazones_perdidos=0,
    codigo=None,
):
    panel = pygame.Surface((const.WIDTH_WINDOW, 104), pygame.SRCALPHA)
    panel.fill((12, 16, 28, 215))
    superficie.blit(panel, (0, 0))
    pygame.draw.line(superficie, (105, 125, 165), (0, 103), (const.WIDTH_WINDOW, 103), 2)

    for indice in range(3):
        dibujar_corazon(
            superficie,
            (31 + indice * 31, 29),
            22,
            min(estado.vidas, max(0, 3 - corazones_perdidos)) > indice,
        )
    texto_vidas = fuente_pequena.render("VIDAS", True, (245, 242, 226))
    superficie.blit(texto_vidas, (15, 54))
    dibujar_barra_estado(superficie, pygame.Rect(88, 52, 126, 14), jugador.vida, (68, 190, 105), "Vida")
    dibujar_barra_estado(superficie, pygame.Rect(225, 52, 62, 14), agua, (45, 170, 205), "Agua")
    dibujar_barra_estado(superficie, pygame.Rect(299, 52, 62, 14), energia, (220, 170, 55), "Energía")

    segundos = max(0, round(estado.tiempo))
    texto_tiempo = fuente.render(f"{segundos // 60:02d}:{segundos % 60:02d}", True, (255, 245, 220))
    tiempo_rect = texto_tiempo.get_rect(center=(const.WIDTH_WINDOW // 2, 31))
    superficie.blit(texto_tiempo, tiempo_rect)
    etiqueta_tiempo = fuente_pequena.render("TIEMPO", True, (245, 242, 226))
    superficie.blit(etiqueta_tiempo, etiqueta_tiempo.get_rect(center=(const.WIDTH_WINDOW // 2, 61)))

    texto_puntaje = fuente.render(
        f"PUNTAJE {estado.puntaje}  |  MONEDAS {monedas}",
        True,
        (255, 220, 100),
    )
    superficie.blit(texto_puntaje, texto_puntaje.get_rect(topright=(const.WIDTH_WINDOW - 18, 15)))
    nivel_texto = fuente_pequena.render(
        f"Nivel {estado.nivel_actual}  |  Enemigos: {estado.enemigos_restantes}",
        True,
        (210, 215, 225),
    )
    superficie.blit(nivel_texto, nivel_texto.get_rect(topright=(const.WIDTH_WINDOW - 18, 49)))

    cifras = codigo if codigo is not None else (None, None, None, None)
    partes_codigo = [("Código:", (201, 181, 224)), (" ", (201, 181, 224))]
    for indice, cifra in enumerate(codigo_en_orden_de_color(cifras)):
        partes_codigo.append(
            (str(cifra) if cifra is not None else "_", COLORES_CODIGO[indice])
        )
        if indice < len(COLORES_CODIGO) - 1:
            partes_codigo.append((" ", (201, 181, 224)))
    ancho_codigo = sum(
        fuente_pequena.size(texto)[0] for texto, _ in partes_codigo
    )
    posicion_x = (const.WIDTH_WINDOW - ancho_codigo) // 2
    for texto, color in partes_codigo:
        renderizado = fuente_pequena.render(texto, True, color)
        superficie.blit(renderizado, (posicion_x, 82))
        posicion_x += renderizado.get_width()


def dibujar_pantalla_final(superficie, titulo, color, estado, instruccion):
    velo = pygame.Surface(superficie.get_size(), pygame.SRCALPHA)
    velo.fill((5, 8, 16, 190))
    superficie.blit(velo, (0, 0))
    panel = pygame.Rect(190, 145, const.WIDTH_WINDOW - 380, 390)
    pygame.draw.rect(superficie, (20, 25, 40), panel, border_radius=16)
    pygame.draw.rect(superficie, color, panel, 3, border_radius=16)
    titulo_render = pygame.font.Font(None, 52).render(titulo, True, color)
    superficie.blit(titulo_render, titulo_render.get_rect(center=(const.WIDTH_WINDOW // 2, 210)))
    estadisticas = [
        f"Puntaje total: {estado.puntaje}",
        f"Enemigos restantes: {estado.enemigos_restantes}",
        f"Enemigos derrotados: {estado.enemigos_derrotados}",
        f"Muertes: {estado.muertes}  |  Vidas: {estado.vidas}",
        f"Tiempo: {max(0, round(estado.tiempo))} s  |  Nivel: {estado.nivel_actual}",
    ]
    for indice, linea in enumerate(estadisticas):
        texto = fuente.render(linea, True, (245, 242, 226))
        superficie.blit(texto, texto.get_rect(center=(const.WIDTH_WINDOW // 2, 280 + indice * 34)))
    texto_instruccion = fuente_pequena.render(instruccion, True, (220, 220, 205))
    superficie.blit(texto_instruccion, texto_instruccion.get_rect(center=(const.WIDTH_WINDOW // 2, 510)))


def rectangulo_prompt_casa(meta):
    cuadro = pygame.Rect(0, 0, 280, 40)
    cuadro.midbottom = (meta.centerx, meta.top - 8)
    return cuadro


def dibujar_prompt_casa(superficie, meta, texto, habilitado):
    cuadro = rectangulo_prompt_casa(meta)
    color_borde = (244, 184, 55) if habilitado else (150, 105, 78)
    pygame.draw.rect(superficie, (25, 20, 32), cuadro, border_radius=8)
    pygame.draw.rect(superficie, color_borde, cuadro, 2, border_radius=8)
    etiqueta = fuente_pequena.render(texto, True, (255, 242, 215))
    superficie.blit(etiqueta, etiqueta.get_rect(center=cuadro.center))


def todos_los_villanos_derrotados():
    if nivel == 5:
        return (
            jefe_final_nivel5 is not None
            and jefe_final_nivel5 in enemigos
            and jefe_final_nivel5.vida <= 0
            and all(enemigo.vida <= 0 for enemigo in enemigos)
        )
    return bool(enemigos) and all(enemigo.vida <= 0 for enemigo in enemigos)


def jugador_cerca_de_casa():
    return (
        nivel == 5
        and meta_nivel5 is not None
        and player.hitbox.inflate(72, 72).colliderect(meta_nivel5)
    )


def jugador_dentro_de_meta_nivel3():
    if nivel != 3 or meta_nivel3 is None:
        return False
    centro_x, centro_y = meta_nivel3.center
    punto_x = max(player.hitbox.left, min(centro_x, player.hitbox.right))
    punto_y = max(player.hitbox.top, min(centro_y, player.hitbox.bottom))
    radio = min(meta_nivel3.width, meta_nivel3.height) / 2
    return (punto_x - centro_x) ** 2 + (punto_y - centro_y) ** 2 <= radio**2


def abrir_pantalla_codigo():
    global pantalla_codigo_visible, codigo_ingresado, orden_colores_entrada
    global indice_casilla_codigo, mensaje_codigo
    if not jugador_cerca_de_casa() or not todos_los_villanos_derrotados():
        return False
    pantalla_codigo_visible = True
    codigo_ingresado = [None, None, None, None]
    orden_colores_entrada = list(range(len(COLORES_CODIGO)))
    random.shuffle(orden_colores_entrada)
    if orden_colores_entrada == list(range(len(COLORES_CODIGO))):
        orden_colores_entrada[0], orden_colores_entrada[1] = (
            orden_colores_entrada[1],
            orden_colores_entrada[0],
        )
    indice_casilla_codigo = 0
    mensaje_codigo = ""
    player.detener_sonido_caminar()
    return True


def confirmar_codigo():
    global pantalla_codigo_visible, secuencia_final_indice, mensaje_codigo
    if any(cifra is None for cifra in codigo_ingresado):
        mensaje_codigo = "Código incorrecto: completa las cuatro casillas."
        return False
    numeros_por_color = [None] * len(COLORES_CODIGO)
    for indice, indice_color in enumerate(orden_colores_entrada):
        numeros_por_color[indice_color] = codigo_ingresado[indice]
    if tuple(numeros_por_color) != codigo_en_orden_de_color(CODIGO_CORRECTO):
        mensaje_codigo = "Código incorrecto. Revisa los colores."
        return False
    pantalla_codigo_visible = False
    secuencia_final_indice = 0
    mensaje_codigo = ""
    pygame.mixer.music.stop()
    sonido_victoria.play()
    return True


def dibujar_pantalla_codigo(
    superficie, codigo_ingresado, indice_activo, codigo, mensaje
):
    velo = pygame.Surface(superficie.get_size(), pygame.SRCALPHA)
    velo.fill((8, 8, 18, 230))
    superficie.blit(velo, (0, 0))
    panel = pygame.Rect(
        26, 34, const.WIDTH_WINDOW - 52, const.HEIGHT_WINDOW - 68
    )
    pygame.draw.rect(superficie, (39, 31, 54), panel, border_radius=18)
    pygame.draw.rect(superficie, (201, 181, 224), panel, 3, border_radius=18)
    titulo = pygame.font.Font(None, 46).render(
        "INGRESAR CÓDIGO", True, (239, 232, 221)
    )
    superficie.blit(
        titulo, titulo.get_rect(center=(panel.centerx, panel.y + 44))
    )

    marco_mapa = pygame.Rect(panel.x + 26, panel.y + 92, 360, 240)
    pygame.draw.rect(superficie, (20, 18, 30), marco_mapa, border_radius=8)
    pygame.draw.rect(
        superficie, (201, 181, 224), marco_mapa, 2, border_radius=8
    )
    superficie.blit(imagen_mapa_codigo, marco_mapa)
    etiqueta_mapa = fuente_pequena.render(
        "MAPA DE UBICACIÓN", True, (239, 232, 221)
    )
    superficie.blit(
        etiqueta_mapa,
        etiqueta_mapa.get_rect(
            center=(marco_mapa.centerx, marco_mapa.bottom + 24)
        ),
    )

    x_inicio = panel.x + 422
    etiqueta_orden = fuente_pequena.render(
        "Números encontrados por color", True, (239, 232, 221)
    )
    superficie.blit(etiqueta_orden, (x_inicio, panel.y + 94))
    valores_por_color = codigo_en_orden_de_color(codigo)
    for indice, color in enumerate(COLORES_CODIGO):
        tarjeta = pygame.Rect(
            x_inicio + indice * 104, panel.y + 128, 92, 82
        )
        pygame.draw.rect(superficie, (24, 22, 34), tarjeta, border_radius=9)
        pygame.draw.rect(superficie, color, tarjeta, 3, border_radius=9)
        numero = valores_por_color[indice]
        texto_numero = fuente.render(
            str(numero) if numero is not None else "—", True, color
        )
        superficie.blit(
            texto_numero, texto_numero.get_rect(center=tarjeta.center)
        )

    etiqueta_casillas = fuente_pequena.render(
        "Escribe el número de cada color en ese orden:",
        True,
        (239, 232, 221),
    )
    superficie.blit(etiqueta_casillas, (x_inicio, panel.y + 238))
    ancho_casilla = 64
    espacio = 13
    ancho_fila = len(COLORES_CODIGO) * ancho_casilla + 3 * espacio
    inicio_casillas = panel.centerx + 80 - ancho_fila // 2
    casillas = []
    for indice, indice_color in enumerate(orden_colores_entrada):
        color = COLORES_CODIGO[indice_color]
        casilla = pygame.Rect(
            inicio_casillas + indice * (ancho_casilla + espacio),
            panel.y + 280,
            ancho_casilla,
            64,
        )
        casillas.append(casilla)
        pygame.draw.rect(superficie, (22, 20, 32), casilla, border_radius=8)
        pygame.draw.rect(
            superficie,
            color,
            casilla,
            4 if indice == indice_activo else 2,
            border_radius=8,
        )
        valor = codigo_ingresado[indice]
        texto_valor = fuente.render(
            str(valor) if valor is not None else "_", True, color
        )
        superficie.blit(
            texto_valor, texto_valor.get_rect(center=casilla.center)
        )

    boton_confirmar = pygame.Rect(0, 0, 220, 48)
    boton_confirmar.center = (panel.centerx + 205, panel.y + 410)
    pygame.draw.rect(
        superficie, (84, 33, 119), boton_confirmar, border_radius=10
    )
    pygame.draw.rect(
        superficie, (201, 181, 224), boton_confirmar, 2, border_radius=10
    )
    texto_confirmar = fuente_pequena.render(
        "CONFIRMAR  [ENTER]", True, (239, 232, 221)
    )
    superficie.blit(
        texto_confirmar,
        texto_confirmar.get_rect(center=boton_confirmar.center),
    )
    texto_instrucciones = fuente_pequena.render(
        "Usa 0-9; clic en una casilla para corregir. Retroceso borra.",
        True,
        (201, 181, 224),
    )
    superficie.blit(
        texto_instrucciones,
        texto_instrucciones.get_rect(
            center=(boton_confirmar.centerx, panel.y + 475)
        ),
    )
    if mensaje:
        color_mensaje = (
            (255, 106, 125)
            if mensaje.startswith("Código incorrecto")
            else (148, 230, 160)
        )
        texto_mensaje = fuente_pequena.render(
            mensaje, True, color_mensaje
        )
        superficie.blit(
            texto_mensaje,
            texto_mensaje.get_rect(
                center=(boton_confirmar.centerx, panel.y + 525)
            ),
        )
    return casillas, boton_confirmar


def dibujar_secuencia_final(superficie, indice, imagenes):
    superficie.fill((19, 14, 33))
    mensajes = (
        "Código correcto",
        "La puerta se abrió.",
        "Ailani encontró a su familia.",
        "¡La familia está reunida!",
    )
    if indice == 0:
        texto = pygame.font.Font(None, 64).render(
            mensajes[indice], True, (148, 230, 160)
        )
        superficie.blit(
            texto,
            texto.get_rect(center=(const.WIDTH_WINDOW // 2, 300)),
        )
    else:
        imagen = imagenes[indice - 1]
        superficie.blit(
            imagen,
            imagen.get_rect(center=(const.WIDTH_WINDOW // 2, 300)),
        )
        banda = pygame.Rect(
            0, const.HEIGHT_WINDOW - 90, const.WIDTH_WINDOW, 90
        )
        pygame.draw.rect(superficie, (12, 10, 22), banda)
        texto = fuente.render(mensajes[indice], True, (239, 232, 221))
        superficie.blit(
            texto,
            texto.get_rect(center=(const.WIDTH_WINDOW // 2, banda.y + 30)),
        )
    instruccion = fuente_pequena.render(
        "Pulsa ENTER o haz clic para continuar", True, (201, 181, 224)
    )
    superficie.blit(
        instruccion,
        instruccion.get_rect(
            center=(const.WIDTH_WINDOW // 2, const.HEIGHT_WINDOW - 25)
        ),
    )


def dibujar_pantalla_juego_terminado(
    superficie, tiempo_total, enemigos_derrotados, monedas
):
    superficie.fill((23, 16, 40))
    panel = pygame.Rect(165, 72, const.WIDTH_WINDOW - 330, 556)
    pygame.draw.rect(superficie, (72, 43, 26), panel, border_radius=22)
    pygame.draw.rect(superficie, (241, 194, 77), panel, 4, border_radius=22)
    titulo = pygame.font.Font(None, 58).render(
        "JUEGO TERMINADO", True, (255, 230, 160)
    )
    superficie.blit(
        titulo,
        titulo.get_rect(center=(const.WIDTH_WINDOW // 2, 126)),
    )
    cofre = pygame.transform.smoothscale(cofre_imagen_abierto, (112, 100))
    superficie.blit(
        cofre,
        cofre.get_rect(center=(const.WIDTH_WINDOW // 2, 258)),
    )
    minutos, segundos = divmod(max(0, round(tiempo_total)), 60)
    estadisticas = (
        f"Tiempo total: {minutos} min {segundos} s",
        f"Enemigos derrotados: {enemigos_derrotados}",
        f"Monedas obtenidas: {monedas}",
    )
    for indice, texto in enumerate(estadisticas):
        renderizado = fuente.render(texto, True, (239, 232, 221))
        superficie.blit(
            renderizado,
            renderizado.get_rect(
                center=(const.WIDTH_WINDOW // 2, 380 + indice * 42)
            ),
        )
    instruccion = fuente_pequena.render(
        "La aventura de Ailani y su familia ha terminado",
        True,
        (201, 181, 224),
    )
    superficie.blit(
        instruccion,
        instruccion.get_rect(center=(const.WIDTH_WINDOW // 2, 536)),
    )


def dibujar_pantalla_pausa(superficie, estado):
    color_borde = (96, 97, 182)
    color_texto = (201, 181, 224)
    color_acento = (138, 42, 120)
    velo = pygame.Surface(superficie.get_size(), pygame.SRCALPHA)
    velo.fill((20, 12, 38, 205))
    superficie.blit(velo, (0, 0))
    panel = pygame.Rect(135, 65, const.WIDTH_WINDOW - 270, 570)
    pygame.draw.rect(superficie, (84, 33, 119), panel, border_radius=22)
    pygame.draw.rect(superficie, color_borde, panel, 3, border_radius=22)
    pygame.draw.line(
        superficie,
        color_acento,
        (panel.x + 36, panel.y + 92),
        (panel.right - 36, panel.y + 92),
        3,
    )
    titulo = pygame.font.Font(None, 58).render(
        "JUEGO PAUSADO", True, color_texto
    )
    superficie.blit(
        titulo,
        titulo.get_rect(center=(const.WIDTH_WINDOW // 2, panel.y + 52)),
    )
    estadisticas = [
        f"Puntaje total: {estado.puntaje}",
        f"Enemigos restantes: {estado.enemigos_restantes}",
        f"Enemigos derrotados: {estado.enemigos_derrotados}",
        f"Muertes: {estado.muertes}  |  Vidas: {estado.vidas}",
        f"Tiempo: {max(0, round(estado.tiempo))} s  |  Nivel: {estado.nivel_actual}",
    ]
    for indice, linea in enumerate(estadisticas):
        texto = fuente.render(linea, True, color_texto)
        superficie.blit(
            texto,
            texto.get_rect(
                center=(const.WIDTH_WINDOW // 2, panel.y + 144 + indice * 36)
            ),
        )
    instruccion = fuente_pequena.render(
        "Pulsa P para continuar", True, color_texto
    )
    superficie.blit(
        instruccion,
        instruccion.get_rect(center=(const.WIDTH_WINDOW // 2, panel.bottom - 42)),
    )


def dibujar_mapa_familia(superficie):
    superficie.fill((14, 17, 26))
    superficie.blit(imagen_mapa_ubicacion, (0, 0))
    pygame.draw.rect(
        superficie,
        (22, 18, 30),
        (0, const.HEIGHT_WINDOW - 48, const.WIDTH_WINDOW, 48),
    )
    texto = fuente_pequena.render(
        "La X marca el lugar donde retienen a tu familia. Pulsa M, ESC o ENTER para cerrar.",
        True,
        (255, 239, 198),
    )
    superficie.blit(
        texto,
        texto.get_rect(
            center=(const.WIDTH_WINDOW // 2, const.HEIGHT_WINDOW - 24)
        ),
    )


def dibujar_recompensa_cofre(superficie, tiempo):
    velo = pygame.Surface(superficie.get_size(), pygame.SRCALPHA)
    velo.fill((12, 12, 20, 220))
    superficie.blit(velo, (0, 0))
    panel = pygame.Rect(58, 92, const.WIDTH_WINDOW - 116, 516)
    pygame.draw.rect(superficie, (72, 43, 26), panel, border_radius=20)
    pygame.draw.rect(superficie, (241, 194, 77), panel, 3, border_radius=20)
    titulo = pygame.font.Font(None, 48).render(
        "RECOMPENSA DEL COFRE", True, (255, 230, 160)
    )
    superficie.blit(
        titulo,
        titulo.get_rect(center=(panel.centerx, panel.y + 48)),
    )

    recompensas = (
        (imagen_monedas_cofre, "100 monedas"),
        (imagen_codigo_colores, "Código de colores"),
        (imagen_mapa_recompensa, "Mapa de ubicación"),
    )
    centros_x = (250, 480, 710)
    for indice, (imagen, etiqueta) in enumerate(recompensas):
        transcurrido = tiempo - indice * 0.8
        if transcurrido < 0:
            continue
        progreso = min(1.0, transcurrido / 0.35)
        escala = 0.7 + 0.3 * progreso
        ancho = max(1, round(126 * escala))
        alto = max(1, round(126 * escala))
        tarjeta = pygame.Rect(0, 0, 210, 292)
        tarjeta.center = (centros_x[indice], panel.centery + 26)
        pygame.draw.rect(
            superficie, (239, 224, 188), tarjeta, border_radius=14
        )
        pygame.draw.rect(
            superficie, (128, 79, 42), tarjeta, 2, border_radius=14
        )
        imagen_ajustada = pygame.transform.smoothscale(
            imagen, (ancho, alto)
        )
        superficie.blit(
            imagen_ajustada,
            imagen_ajustada.get_rect(
                center=(centros_x[indice], tarjeta.y + 112)
            ),
        )
        texto_recompensa = fuente_pequena.render(
            etiqueta, True, (52, 36, 27)
        )
        superficie.blit(
            texto_recompensa,
            texto_recompensa.get_rect(
                center=(centros_x[indice], tarjeta.bottom - 38)
            ),
        )

    if tiempo >= 1.95:
        instruccion = "Pulsa ENTER para continuar"
    else:
        instruccion = "Los objetos salen del cofre uno por uno..."
    texto_instruccion = fuente_pequena.render(
        instruccion, True, (255, 239, 198)
    )
    superficie.blit(
        texto_instruccion,
        texto_instruccion.get_rect(center=(panel.centerx, panel.bottom - 28)),
    )


def crear_imagen_cofre_abierto():
    imagen = pygame.Surface((56, 50), pygame.SRCALPHA)
    pygame.draw.polygon(
        imagen,
        (119, 62, 31),
        [(8, 24), (15, 7), (43, 7), (50, 24)],
    )
    pygame.draw.polygon(
        imagen,
        (231, 174, 45),
        [(8, 24), (15, 7), (43, 7), (50, 24)],
        4,
    )
    pygame.draw.ellipse(imagen, (255, 215, 54), (17, 15, 9, 6))
    pygame.draw.ellipse(imagen, (255, 215, 54), (28, 12, 10, 7))
    pygame.draw.ellipse(imagen, (255, 215, 54), (36, 17, 8, 6))
    pygame.draw.rect(imagen, (155, 83, 37), (5, 23, 46, 24), border_radius=4)
    pygame.draw.rect(imagen, (241, 185, 48), (5, 23, 46, 24), 4, border_radius=4)
    pygame.draw.line(imagen, (98, 47, 28), (18, 27), (18, 44), 3)
    pygame.draw.line(imagen, (98, 47, 28), (38, 27), (38, 44), 3)
    return imagen


def dibujar_llave_en_mano(superficie, jugador):
    imagen = llave_pirata_imagen
    if jugador.direccion == "Izquierda":
        imagen = pygame.transform.flip(imagen, True, False)
    posicion_x = jugador.rect.centerx + (
        -24 if jugador.direccion == "Izquierda" else 24
    )
    superficie.blit(
        imagen,
        imagen.get_rect(
            center=(posicion_x, jugador.rect.centery + 10)
        ),
    )


def posicion_pantalla_a_mundo(posicion, nivel_actual):
    if nivel_actual not in ESCALA_CAMARA_NIVELES:
        return posicion
    zoom = ESCALA_CAMARA_NIVELES[nivel_actual]
    enfoque_x, enfoque_y = ENFOQUE_CAMARA_NIVELES[nivel_actual]
    desplazamiento_x = const.WIDTH_WINDOW / 2 - enfoque_x * zoom
    desplazamiento_y = mapa.alto_px / 2 - enfoque_y * zoom
    return (
        round((posicion[0] - desplazamiento_x) / zoom),
        round((posicion[1] - desplazamiento_y) / zoom),
    )


def dibujar_prompt_cofre(superficie, texto):
    cuadro = pygame.Rect(0, 0, 242, 36)
    cuadro.midbottom = (cofre_rect.centerx, cofre_rect.top - 8)
    pygame.draw.rect(superficie, (24, 21, 31), cuadro, border_radius=8)
    pygame.draw.rect(superficie, (241, 194, 77), cuadro, 2, border_radius=8)
    etiqueta = fuente_pequena.render(texto, True, (255, 244, 211))
    superficie.blit(etiqueta, etiqueta.get_rect(center=cuadro.center))


def dibujar_control_volumen(superficie, volumen, rectangulo):
    porcentaje = round(volumen * 100)
    etiqueta = fuente_pequena.render(
        f"Volumen de música: {porcentaje}%", True, (201, 181, 224)
    )
    superficie.blit(
        etiqueta,
        etiqueta.get_rect(center=(rectangulo.centerx, rectangulo.y - 20)),
    )
    pygame.draw.rect(superficie, (84, 33, 119), rectangulo, border_radius=6)
    relleno = rectangulo.copy()
    relleno.width = round(rectangulo.width * volumen)
    pygame.draw.rect(superficie, (138, 42, 120), relleno, border_radius=6)
    posicion_x = rectangulo.left + round(rectangulo.width * volumen)
    pygame.draw.circle(
        superficie, (201, 181, 224), (posicion_x, rectangulo.centery), 9
    )


def dibujar_selector_armas(
    superficie, imagenes, arma_seleccionada, y, opciones=None
):
    opciones = ARMAS if opciones is None else opciones
    rectangulos = crear_rectangulos_armas(y, opciones)
    for identificador, nombre, _ in opciones:
        tarjeta = rectangulos[identificador]
        seleccionada = identificador == arma_seleccionada
        pygame.draw.rect(
            superficie,
            (102, 78, 154) if seleccionada else (64, 48, 96),
            tarjeta,
            border_radius=10,
        )
        pygame.draw.rect(
            superficie,
            (239, 232, 221) if seleccionada else (184, 154, 210),
            tarjeta,
            3 if seleccionada else 1,
            border_radius=10,
        )
        imagen = imagenes[identificador]
        superficie.blit(imagen, imagen.get_rect(center=(tarjeta.x + 52, tarjeta.centery)))
        lineas = nombre.split("\n")
        for indice_linea, linea in enumerate(lineas):
            texto = fuente_pequena.render(linea, True, (250, 245, 230))
            superficie.blit(
                texto,
                texto.get_rect(
                    midleft=(tarjeta.x + 96, tarjeta.centery + (indice_linea * 20) - 8)
                ),
            )
    return rectangulos


def preparar_imagen_situacion(imagen, cubrir_pantalla=False):
    if cubrir_pantalla:
        return ajustar_a_pantalla_completa(
            imagen, (const.WIDTH_WINDOW, const.HEIGHT_WINDOW)
        )
    ancho_maximo = const.WIDTH_WINDOW - 40
    alto_maximo = 520
    escala = min(
        ancho_maximo / imagen.get_width(),
        alto_maximo / imagen.get_height(),
    )
    dimensiones = (
        max(1, round(imagen.get_width() * escala)),
        max(1, round(imagen.get_height() * escala)),
    )
    return pygame.transform.smoothscale(imagen, dimensiones)


def dibujar_pantalla_situacion(
    superficie, imagen, texto, indice, total, palabras_mostradas
):
    color_texto = (239, 232, 221)
    color_sombra = (17, 13, 30)
    if imagen is None:
        for y in range(const.HEIGHT_WINDOW):
            progreso = y / max(1, const.HEIGHT_WINDOW - 1)
            pygame.draw.line(
                superficie,
                (
                    round(25 + 23 * progreso),
                    round(20 + 12 * progreso),
                    round(48 + 45 * progreso),
                ),
                (0, y),
                (const.WIDTH_WINDOW, y),
            )
    else:
        superficie.fill((25, 20, 48))

    titulo = pygame.font.Font(None, 30).render(
        "TU MISIÓN" if imagen is None else f"HISTORIA  |  ESCENA {indice + 1} DE {total}",
        True,
        (201, 181, 224),
    )
    titulo_rect = titulo.get_rect(
        center=(const.WIDTH_WINDOW // 2, 46 if imagen is None else 24)
    )
    titulo_sombra = pygame.font.Font(None, 30).render(
        "TU MISIÓN" if imagen is None else f"HISTORIA  |  ESCENA {indice + 1} DE {total}",
        True,
        color_sombra,
    )
    superficie.blit(titulo_sombra, titulo_rect.move(2, 2))
    superficie.blit(titulo, titulo_rect)
    imagen_rect = None
    if imagen is not None:
        centro_y_imagen = (
            const.HEIGHT_WINDOW // 2 if indice == 0 else 300
        )
        imagen_rect = imagen.get_rect(
            center=(const.WIDTH_WINDOW // 2, centro_y_imagen)
        )
        superficie.blit(imagen, imagen_rect)

    fuente_historia = pygame.font.Font(None, 28)
    ancho_texto = const.WIDTH_WINDOW - 70
    lineas = []
    linea = ""
    for palabra in texto.split():
        candidata = f"{linea} {palabra}".strip()
        if fuente_historia.size(candidata)[0] > ancho_texto and linea:
            lineas.append(linea)
            linea = palabra
        else:
            linea = candidata
    if linea:
        lineas.append(linea)

    palabras = texto.split()
    texto_visible = " ".join(palabras[:palabras_mostradas])
    lineas_visibles = []
    linea = ""
    for palabra in texto_visible.split():
        candidata = f"{linea} {palabra}".strip()
        if fuente_historia.size(candidata)[0] > ancho_texto and linea:
            lineas_visibles.append(linea)
            linea = palabra
        else:
            linea = candidata
    if linea:
        lineas_visibles.append(linea)

    if imagen is None:
        y_inicial = 245 - max(0, len(lineas) - 1) * 16
    else:
        y_inicial = imagen_rect.bottom - 54 - max(0, len(lineas) - 1) * 30

    for indice_linea, texto_linea in enumerate(lineas_visibles):
        renderizado = fuente_historia.render(texto_linea, True, color_texto)
        sombra = fuente_historia.render(texto_linea, True, color_sombra)
        texto_rect = renderizado.get_rect(
            center=(
                const.WIDTH_WINDOW // 2,
                y_inicial + indice_linea * 30,
            )
        )
        superficie.blit(sombra, texto_rect.move(2, 2))
        superficie.blit(renderizado, texto_rect)

    if palabras_mostradas >= len(palabras):
        instruccion = pygame.font.Font(None, 22).render(
            "Pulsa ENTER, ESPACIO o haz clic para continuar"
            if indice < total - 1
            else "Pulsa ENTER, ESPACIO o haz clic para comenzar",
            True,
            (201, 181, 224),
        )
        instruccion_rect = instruccion.get_rect(
            center=(const.WIDTH_WINDOW // 2, const.HEIGHT_WINDOW - 26)
        )
        instruccion_sombra = pygame.font.Font(None, 22).render(
            "Pulsa ENTER, ESPACIO o haz clic para continuar"
            if indice < total - 1
            else "Pulsa ENTER, ESPACIO o haz clic para comenzar",
            True,
            color_sombra,
        )
        superficie.blit(instruccion_sombra, instruccion_rect.move(2, 2))
        superficie.blit(instruccion, instruccion_rect)


def posicionar_boton_hablar(rectangulo):
    boton_hablar.midbottom = (rectangulo.centerx, rectangulo.top - 10)
    boton_hablar.centerx = max(
        boton_hablar.width // 2,
        min(
            const.WIDTH_WINDOW - boton_hablar.width // 2,
            boton_hablar.centerx,
        ),
    )


def dibujar_boton_hablar(superficie, rectangulo, nombre):
    pygame.draw.rect(superficie, (245, 242, 226), rectangulo, border_radius=8)
    pygame.draw.rect(superficie, (35, 25, 45), rectangulo, 2, border_radius=8)
    texto = pygame.font.Font(None, 20).render(
        f"Hablar con {nombre}  [E]", True, (25, 20, 32)
    )
    superficie.blit(texto, texto.get_rect(center=rectangulo.center))


def obtener_interlocutor_cercano():
    if "Ryan" not in conversaciones_completadas and nivel == 1:
        if player.hitbox.inflate(100, 100).colliderect(prisionero_hitbox):
            return "Ryan", prisionero_rect
    if "Rosa Mala" not in conversaciones_completadas and nivel == 3:
        rosa = next(
            (
                enemigo
                for enemigo in enemigos
                if enemigo.nombre == "Monstruo rosa" and enemigo.vida > 0
            ),
            None,
        )
        if rosa is not None and player.hitbox.inflate(100, 100).colliderect(
            rosa.hitbox
        ):
            return "Rosa Mala", rosa.rect
    if "Pirata" not in conversaciones_completadas and nivel == 4:
        pirata = next(
            (
                enemigo
                for enemigo in enemigos
                if enemigo.nombre == "Pirata" and enemigo.vida > 0
            ),
            None,
        )
        if pirata is not None and player.hitbox.inflate(100, 100).colliderect(
            pirata.hitbox
        ):
            return "Pirata", pirata.rect
    return None


def jugador_cerca_del_cofre():
    return (
        nivel == 4
        and not tesoro_barco.abierto
        and player.hitbox.inflate(48, 48).colliderect(cofre_rect)
    )


def interactuar_con_cofre():
    global monedas_total, mensaje_tesoro, tiempo_mensaje_tesoro
    global recompensa_cofre_visible, tiempo_recompensa_cofre
    if not jugador_cerca_del_cofre():
        return False
    if not tesoro_barco.llave_pirata:
        mensaje_tesoro = "El cofre está cerrado: necesitas la llave del pirata."
        tiempo_mensaje_tesoro = 3.0
        return True
    if tesoro_barco.abrir():
        monedas_total += 100
        monedas_ganadas_por_nivel[4] += 100
        mensaje_tesoro = (
            "¡Cofre abierto! +100 monedas, llave dorada y mapa (M)"
        )
        tiempo_mensaje_tesoro = 5.0
        tiempo_recompensa_cofre = 0.0
        recompensa_cofre_visible = True
    return True


def comenzar_conversacion(nombre):
    global conversacion_actual, indice_conversacion, tiempo_texto_conversacion
    conversacion_actual = (
        nombre,
        DIALOGOS_CONVERSACION[nombre],
        RETRATOS_CONVERSACION[nombre],
    )
    indice_conversacion = 0
    tiempo_texto_conversacion = 0.0
    sonido_teclado.play(loops=-1)


def dibujar_conversacion(
    superficie,
    jugador,
    retrato_interlocutor,
    dialogos,
    indice_dialogo,
    boton_siguiente,
    palabras_mostradas,
):
    superficie.fill((0, 0, 0))
    hablante, dialogo = dialogos[indice_dialogo]
    if hablante != "Ailani":
        superficie.blit(retrato_interlocutor, (42, 116))
    else:
        retrato_jugador = jugador.frames[0]
        if jugador.direccion == "Izquierda":
            retrato_jugador = pygame.transform.flip(
                retrato_jugador, True, False
            )
        retrato_jugador = pygame.transform.smoothscale(
            retrato_jugador, (300, 192)
        )
        superficie.blit(retrato_jugador, (const.WIDTH_WINDOW - 344, 250))

    cuadro = pygame.Rect(28, 450, const.WIDTH_WINDOW - 56, 230)
    pygame.draw.rect(superficie, (248, 248, 244), cuadro, border_radius=14)
    pygame.draw.rect(superficie, (20, 20, 24), cuadro, 3, border_radius=14)

    fuente_nombre = pygame.font.Font(None, 32)
    fuente_nombre.set_bold(True)
    fuente_dialogo = pygame.font.Font(None, 27)
    color_nombre = (
        (96, 97, 182) if hablante == "Ailani" else (138, 42, 120)
    )
    nombre = fuente_nombre.render(hablante, True, color_nombre)
    superficie.blit(nombre, (cuadro.x + 28, cuadro.y + 18))

    ancho_texto = cuadro.width - 56
    lineas = []
    linea = ""
    palabras = dialogo.split()
    texto_visible = palabras[:palabras_mostradas]
    for palabra in texto_visible:
        candidata = f"{linea} {palabra}".strip()
        if fuente_dialogo.size(candidata)[0] > ancho_texto and linea:
            lineas.append(linea)
            linea = palabra
        else:
            linea = candidata
    if linea:
        lineas.append(linea)

    for indice_linea, texto_linea in enumerate(lineas):
        texto = fuente_dialogo.render(texto_linea, True, (18, 18, 22))
        superficie.blit(
            texto,
            (cuadro.x + 28, cuadro.y + 56 + indice_linea * 30),
        )

    if palabras_mostradas >= len(palabras):
        pygame.draw.rect(
            superficie, (20, 20, 24), boton_siguiente, border_radius=8
        )
        texto_siguiente = pygame.font.Font(None, 24).render(
            "SIGUIENTE", True, (248, 248, 244)
        )
        superficie.blit(
            texto_siguiente,
            texto_siguiente.get_rect(center=boton_siguiente.center),
        )
        instruccion = pygame.font.Font(None, 20).render(
            "o pulsa ENTER", True, (55, 55, 60)
        )
        superficie.blit(instruccion, (cuadro.x + 28, cuadro.bottom - 34))


def dibujar_revelacion_numero(superficie, imagen, instruccion_texto):
    superficie.fill((0, 0, 0))
    imagen_rect = imagen.get_rect(
        center=(const.WIDTH_WINDOW // 2, const.HEIGHT_WINDOW // 2 - 24)
    )
    superficie.blit(imagen, imagen_rect)
    instruccion = pygame.font.Font(None, 28).render(
        instruccion_texto, True, (201, 181, 224)
    )
    superficie.blit(
        instruccion,
        instruccion.get_rect(
            center=(const.WIDTH_WINDOW // 2, const.HEIGHT_WINDOW - 32)
        ),
    )


def crear_rectangulos_armas(y, opciones=None):
    opciones = ARMAS if opciones is None else opciones
    ancho_tarjeta = 260
    espacio = 18
    inicio_x = (const.WIDTH_WINDOW - (3 * ancho_tarjeta + 2 * espacio)) // 2
    return {
        identificador: pygame.Rect(
            inicio_x + indice * (ancho_tarjeta + espacio), y,
            ancho_tarjeta, 100,
        )
        for indice, (identificador, _, _) in enumerate(opciones)
    }


def dibujar_pantalla_inicio(superficie, imagenes, arma_seleccionada, boton_jugar):
    superficie.fill((72, 49, 112))
    for y in range(0, const.HEIGHT_WINDOW, 4):
        mezcla = y / const.HEIGHT_WINDOW
        color = (
            round(72 + 58 * mezcla),
            round(49 + 65 * mezcla),
            round(112 + 38 * mezcla),
        )
        pygame.draw.rect(superficie, color, (0, y, const.WIDTH_WINDOW, 4))

    titulo = pygame.font.Font(None, 68).render("AVENTURA", True, (239, 232, 221))
    superficie.blit(titulo, titulo.get_rect(center=(const.WIDTH_WINDOW // 2, 64)))
    subtitulo = fuente.render("El golem, el bosque y el camino de las monedas", True, (239, 232, 221))
    superficie.blit(subtitulo, subtitulo.get_rect(center=(const.WIDTH_WINDOW // 2, 108)))

    pygame.draw.rect(superficie, (125, 82, 168), boton_jugar, border_radius=12)
    pygame.draw.rect(superficie, (239, 232, 221), boton_jugar, 2, border_radius=12)
    texto_jugar = pygame.font.Font(None, 38).render("JUGAR", True, (239, 232, 221))
    superficie.blit(texto_jugar, texto_jugar.get_rect(center=boton_jugar.center))

    encabezado = fuente.render("Elige el arma para el nivel 1", True, (239, 232, 221))
    superficie.blit(encabezado, encabezado.get_rect(center=(const.WIDTH_WINDOW // 2, 215)))
    rectangulos_armas = dibujar_selector_armas(
        superficie, imagenes, arma_seleccionada, 232
    )

    instrucciones = [
        "Movimiento: usa las flechas para caminar por los mapas.",
        "Nivel 3: espacio salta y arriba/abajo usa escaleras; nivel 4: arriba o espacio salta.",
        "Combate: A usa el arma elegida; H cura; C recarga; IJKL apunta.",
        "Interaccion: E para beber o abrir el cofre; M muestra el mapa de la familia.",
        "Objetivo: supera los 5 niveles, derrota enemigos y llega a cada meta.",
        "Estado: cuida corazones y agua; H cura.",
        "Elige un arma por nivel. P pausa y ajusta musica; D vuelve y pierde monedas del nivel.",
    ]
    panel = pygame.Rect(75, 358, const.WIDTH_WINDOW - 150, 286)
    pygame.draw.rect(superficie, (58, 39, 88), panel, border_radius=12)
    pygame.draw.rect(superficie, (184, 154, 210), panel, 2, border_radius=12)
    encabezado_instrucciones = fuente.render("INSTRUCCIONES", True, (239, 232, 221))
    superficie.blit(encabezado_instrucciones, (panel.x + 20, panel.y + 16))
    for indice, linea in enumerate(instrucciones):
        texto = fuente_pequena.render(linea, True, (239, 232, 221))
        superficie.blit(texto, (panel.x + 20, panel.y + 54 + indice * 34))
    return rectangulos_armas


def dibujar_selector_nivel(
    superficie,
    imagenes,
    arma_seleccionada,
    nivel_destino,
    opciones,
    boton_continuar,
    estado,
):
    superficie.fill((72, 49, 112))
    for y in range(0, const.HEIGHT_WINDOW, 4):
        mezcla = y / const.HEIGHT_WINDOW
        color = (
            round(72 + 58 * mezcla),
            round(49 + 65 * mezcla),
            round(112 + 38 * mezcla),
        )
        pygame.draw.rect(superficie, color, (0, y, const.WIDTH_WINDOW, 4))
    titulo = pygame.font.Font(None, 52).render(
        f"PREPARATE PARA EL NIVEL {nivel_destino}", True, (239, 232, 221)
    )
    superficie.blit(titulo, titulo.get_rect(center=(const.WIDTH_WINDOW // 2, 165)))
    texto = fuente.render(
        "Elige el arma que usaras en este nivel", True, (245, 242, 226)
    )
    superficie.blit(texto, texto.get_rect(center=(const.WIDTH_WINDOW // 2, 220)))
    rectangulos_armas = dibujar_selector_armas(
        superficie, imagenes, arma_seleccionada, 260, opciones
    )
    resumen = (
        f"Puntaje: {estado.puntaje}  |  Derrotados: {estado.enemigos_derrotados}  "
        f"|  Restantes: {estado.enemigos_restantes}",
        f"Vidas: {estado.vidas}  |  Muertes: {estado.muertes}  "
        f"|  Tiempo: {max(0, round(estado.tiempo))} s  |  Nivel: {estado.nivel_actual}",
    )
    for indice, linea in enumerate(resumen):
        texto_resumen = fuente_pequena.render(linea, True, (220, 225, 215))
        superficie.blit(
            texto_resumen,
            texto_resumen.get_rect(center=(const.WIDTH_WINDOW // 2, 398 + 25 * indice)),
        )
    pygame.draw.rect(
        superficie, (125, 82, 168), boton_continuar, border_radius=12
    )
    pygame.draw.rect(
        superficie, (239, 232, 221), boton_continuar, 2, border_radius=12
    )
    texto_continuar = pygame.font.Font(None, 34).render(
        f"IR AL NIVEL {nivel_destino}", True, (255, 255, 240)
    )
    superficie.blit(texto_continuar, texto_continuar.get_rect(center=boton_continuar.center))
    return rectangulos_armas


pygame.init()

window = pygame.display.set_mode((const.WIDTH_WINDOW, const.HEIGHT_WINDOW))
reloj = pygame.time.Clock()
pygame.display.set_caption("Dungeon")
fondo_nivel4 = pygame.Surface((const.WIDTH_WINDOW, const.HEIGHT_WINDOW))
for y in range(const.HEIGHT_WINDOW):
    progreso_fondo = y / max(1, const.HEIGHT_WINDOW - 1)
    tono = round(48 + 104 * progreso_fondo)
    pygame.draw.line(
        fondo_nivel4,
        (tono, round(40 + 62 * progreso_fondo), 112),
        (0, y),
        (const.WIDTH_WINDOW, y),
    )
carpeta_proyecto = Path(__file__).parent
carpeta_imagenes = carpeta_proyecto / "assets" / "images"
carpeta_audio = carpeta_proyecto / "assets" / "audio"
carpeta_mapas = carpeta_proyecto / "assets" / "maps"
ARMAS = (
    ("arma_base", "Arma inicial", carpeta_proyecto / "assets" / "sprites" / "arma.jpg"),
    ("espada_magica", "Espada\nmagica", carpeta_imagenes / "espada_magica.jpg"),
    ("hacha", "Hacha", carpeta_imagenes / "hacha.jpg"),
)
SITUACIONES = (
    (
        "familiaFeliz.png",
        "Una familia de exploradores disfrutaba de la luz de la luna y de una comida deliciosa en lo profundo del bosque, a la orilla de una cascada.",
    ),
    (
        "situacion1.png",
        "Pero jamás creerían que sucedería algo que jamás pensaron: un grupo de mafiosos se acerca a Ailani para hacerle daño, golpeando su cabeza.",
    ),
    (
        "situacion2.png",
        "Ailani se dio cuenta de que las cosas estaban mal, pero ya era demasiado tarde porque la habían dejado inconsciente.",
    ),
    (
        "situacion3.png",
        "Los mafiosos secuestraron a toda la familia, dejando a Ailani inconsciente y llevándose a los demás a un lugar donde nadie pudiera saber dónde están.",
    ),
    (
        "situacion4.png",
        "Así que la llevaron a lo más profundo del bosque, a un calabozo donde tenían más víctimas. Al despertar, Ailani se da cuenta de que está en un lugar distinto y de que su familia ya no está con ella. Sabe que no están bien y que alguien los ha secuestrado.",
    ),
    (
        None,
        "Entonces, para salvarlos, Ailani necesita recorrer varias rutas para encontrarlos. Sin embargo, no será sencillo: se enfrentará a múltiples enemigos en esta aventura. ¿Estás dispuesto a enfrentarlos y ayudar a Ailani a encontrar a su familia?",
    ),
)
DIALOGO_PRISIONERO = (
    ("Ailani", "¿Quién eres? ¿Qué haces aquí?"),
    (
        "Ryan",
        "Hola, me llamo Ryan. Nunca supe por qué me secuestraron y me encerraron en este calabozo. Solo sé que no podré salir de aquí porque estoy muy herido.",
    ),
    ("Ailani", "¿Pero quién te ha herido?"),
    (
        "Ryan",
        "Dentro de este calabozo ronda un golem para que no podamos salir de aquí.",
    ),
    ("Ailani", "¿Un golem?"),
    (
        "Ryan",
        "Sí, he luchado con él, pero estoy muy viejo y ya no tengo fuerzas para seguir enfrentándome a él. Tenía la esperanza de salir de aquí, pero estoy muy herido y sé que moriré pronto.",
    ),
    ("Ailani", "¡Nooo! ¿Qué puedo hacer por ti o cómo te ayudo?"),
    (
        "Ryan",
        "Ya no se puede hacer nada... Sin embargo, he encontrado algo dentro de este calabozo que te puede servir. Lleva esto contigo. Si puedes derrotar al golem, sal de este bosque y no vuelvas más.",
    ),
    (
        "Ailani",
        "Está bien... Te prometo que lo derrotaré y saldré de aquí. Gracias.",
    ),
    ("Ryan", "Adiós."),
)
DIALOGO_ROSA_MALA = (
    (
        "Rosa Mala",
        "Así que tú eres el famoso explorador. Tus secuestradores fallaron, pero yo no. Yo tengo lo que buscas.",
    ),
    ("Ailani", "¡Dame el código para liberar a mi familia!"),
    (
        "Rosa Mala",
        "¿Hablas del código que tiene ese pirata presumido?. Sí lo quieres, tendrás que derrotarme.",
    ),
    ("Ailani", "¡No me importa lo que tengas que hacer, te destruiré!"),
    ("Rosa Mala", "¡Pues prepárate para ser abono!"),
)
DIALOGO_PIRATA = (
    (
        "Pirata",
        "¡Arrr! Así que tú eres el ratón de tierra que ha llegado hasta mi barco. Debo admitir que tienes agallas, muchacho.",
    ),
    ("Ailani", "¡Déjame ver a mi familia, maldito!"),
    (
        "Pirata",
        "Tranquilo, tranquilo. Tu familia está a salvo... por ahora. Pero yo no soy el que tiene el control. (Señala hacia abajo, al bosque). Ese hombre maldito nos obligó a capturarlos a cambio de no hundir mi barco.",
    ),
    ("Ailani", "¡No me importa! ¡Dame la llave o te hundiré yo mismo!"),
    (
        "Pirata",
        "¡Ja! Me gustas. Te propongo un trato: derrótame en un duelo y te daré la llave de mi cofre. Dentro encontrarás algo valioso y un mapa que te acercará a tu familia. Pero si pierdes... ¡te lanzaré por la borda!",
    ),
)
DIALOGO_JEFE_FINAL = (
    (
        "Jefe final",
        "Así que por fin llegaste, humano. Tu familia está justo detrás de mí, temblando. ¿Sabes por qué los secuestré? No fue por venganza, fue por negocios. Tienes el mapa del tesoro que necesito para dominar este bosque. Entrégamelo... y dejaré que te vayas con ellos. Niégalo... y mis raíces se alimentarán de sus huesos y de los tuyos. ¡Es tu última oportunidad!",
    ),
)
DIALOGOS_CONVERSACION = {
    "Ryan": DIALOGO_PRISIONERO,
    "Rosa Mala": DIALOGO_ROSA_MALA,
    "Pirata": DIALOGO_PIRATA,
    "Jefe final": DIALOGO_JEFE_FINAL,
}
NUMERO_POR_NIVEL = {4: 8}
POSICION_NUMERO_POR_NIVEL = {
    4: (550, 327),
}
ESCALA_CAMARA_NIVELES = {4: 2.3, 5: 1.0}
ENFOQUE_CAMARA_NIVELES = {4: (560, 288), 5: (480, 320)}
POSICION_COFRE_NIVEL4 = (630, 352)
POSICION_GRIFO_NIVEL4 = (700, 352)
imagenes_situacion = [
    preparar_imagen_situacion(
        pygame.image.load(str(carpeta_imagenes / archivo)).convert_alpha(),
        cubrir_pantalla=indice == 0,
    )
    if archivo is not None
    else None
    for indice, (archivo, _) in enumerate(SITUACIONES)
]
imagenes_numeros = {
    numero: preparar_imagen_situacion(
        pygame.image.load(
            str(carpeta_imagenes / f"num{numero}.png")
        ).convert_alpha()
    )
    for numero in (1, 2, 6, 8)
}
imagenes_numeros_pickup = {
    numero: ajustar_a_marco(imagen, (96, 48))
    for numero, imagen in imagenes_numeros.items()
}
imagenes_armas = {}
for identificador, _, ruta_arma in ARMAS:
    imagen_arma = quitar_fondo_blanco(pygame.image.load(str(ruta_arma)))
    imagenes_armas[identificador] = ajustar_a_marco(imagen_arma, (72, 72))
arma_nivel1_2 = "arma_base"
mapa = Mapa(carpeta_mapas / "diseño1.tmx")
prisionero_imagen_original = pygame.image.load(
    str(carpeta_imagenes / "prisionero_recortado.png")
).convert_alpha()
prisionero_imagen = pygame.transform.smoothscale(
    prisionero_imagen_original, (72, 121)
)
retrato_prisionero = pygame.transform.smoothscale(
    prisionero_imagen_original, (230, 386)
)
prisionero_rect = prisionero_imagen.get_rect(
    midbottom=(112, mapa.alto_px - mapa.tile_alto)
)
prisionero_hitbox = pygame.Rect(0, 0, 24, 18)
prisionero_hitbox.midbottom = prisionero_rect.midbottom
boton_hablar = pygame.Rect(0, 0, 220, 38)
boton_hablar.midbottom = (prisionero_rect.centerx, prisionero_rect.top - 10)
boton_siguiente_dialogo = pygame.Rect(
    const.WIDTH_WINDOW - 198, const.HEIGHT_WINDOW - 62, 170, 42
)
agua_fuente_imagen = pygame.transform.smoothscale(
    pygame.image.load(
        str(carpeta_imagenes / "aguita.jpg")
    ).convert(),
    (52, 52),
)
grifoagua_imagen = pygame.transform.smoothscale(
    quitar_fondo_blanco(
        pygame.image.load(str(carpeta_imagenes / "grifoagua.jpg"))
    ),
    (44, 44),
)
grifoagua_barco_imagen = pygame.transform.smoothscale(
    grifoagua_imagen, (30, 30)
)
cofre_imagen_cerrado = pygame.transform.smoothscale(
    quitar_fondo_blanco(
        pygame.image.load(str(carpeta_imagenes / "cofre.jpg"))
    ),
    (56, 50),
)
cofre_imagen_abierto = crear_imagen_cofre_abierto()
cofre_rect = cofre_imagen_cerrado.get_rect(
    midbottom=POSICION_COFRE_NIVEL4
)
llave_pirata_original = quitar_fondo_blanco(
    pygame.image.load(
        str(carpeta_imagenes / "llavePirata.jpg")
    )
)
llave_pirata_recortada = llave_pirata_original.subsurface(
    llave_pirata_original.get_bounding_rect()
).copy()
llave_pirata_imagen = pygame.transform.smoothscale(
    llave_pirata_recortada, (24, 38)
)
imagen_monedas_cofre = ajustar_a_marco(
    quitar_fondo_blanco(
        pygame.image.load(str(carpeta_imagenes / "monedas.jpg"))
    ),
    (128, 128),
)
imagen_codigo_colores = ajustar_a_marco(
    pygame.image.load(
        str(carpeta_imagenes / "codigoColores.png")
    ).convert_alpha(),
    (128, 128),
)
imagen_mapa_recompensa = ajustar_a_marco(
    pygame.image.load(
        str(carpeta_imagenes / "mapaUbicacion.png")
    ).convert_alpha(),
    (128, 128),
)
imagen_mapa_ubicacion = ajustar_a_pantalla_completa(
    pygame.image.load(
        str(carpeta_imagenes / "mapaUbicacion.png")
    ).convert_alpha(),
    (const.WIDTH_WINDOW, const.HEIGHT_WINDOW),
)
imagen_mapa_codigo = pygame.transform.smoothscale(
    imagen_mapa_ubicacion, (360, 240)
)
imagenes_cinematica_final = [
    preparar_imagen_situacion(
        pygame.image.load(str(carpeta_imagenes / archivo)).convert_alpha()
    )
    for archivo in ("puertaAbierta.png", "encarcelados.png", "familia.png")
]
agua_imagen = agua_fuente_imagen
agua_rect = agua_imagen.get_rect(
    topleft=(mapa.ancho_px - 72, mapa.alto_px - 64)
)
waypoints = cargar_waypoints(carpeta_mapas / "mapa_Puntual.tmx")
waypoints_nivel2 = cargar_waypoints(carpeta_mapas / "mapa_Pun2.tmx")
rutas_nivel2 = {
    "enemigo2.jpg": cargar_ruta_poligonal(
        carpeta_mapas / "mapa_Pun2.tmx", "recorrido_grande"
    ),
    "enemigo4.jpg": cargar_ruta_poligonal(
        carpeta_mapas / "mapa_Pun2.tmx", "recorrido_pequeno"
    ),
}
player = Player(x=100, y=300, ruta_arma=ARMAS[0][2])
golem_imagen = quitar_fondo_blanco(
    pygame.image.load(str(carpeta_imagenes / "golem.jpg"))
)
golem_imagen = pygame.transform.smoothscale(golem_imagen, (78, 86))
moneda_imagen = quitar_fondo_blanco(
    pygame.image.load(str(carpeta_imagenes / "monedas.jpg"))
)
moneda_imagen = pygame.transform.smoothscale(moneda_imagen, (34, 34))
humo_nivel3_imagen = quitar_fondo_blanco(
    pygame.image.load(str(carpeta_imagenes / "humo.jpg"))
)
humo_nivel3_imagen = pygame.transform.smoothscale(
    humo_nivel3_imagen, (78, 78)
)
humo_jefe_nivel5_imagen = pygame.transform.smoothscale(
    humo_nivel3_imagen, (190, 190)
)
jefe_final_imagen = pygame.transform.smoothscale(
    quitar_fondo_blanco(
        pygame.image.load(str(carpeta_imagenes / "jefeFinal.jpg"))
    ),
    (104, 156),
)
retrato_jefe_final = ajustar_a_marco(jefe_final_imagen, (300, 330))
rosa_monstruo_imagen = ajustar_a_marco(
    quitar_fondo_blanco(
        pygame.image.load(str(carpeta_imagenes / "rosaMonstruo.jpg"))
    ),
    (86, 96),
)
retrato_rosa_mala = ajustar_a_marco(rosa_monstruo_imagen, (300, 330))
pirata_imagen = pygame.transform.smoothscale(
    quitar_fondo_blanco(
        pygame.image.load(str(carpeta_imagenes / "pirata_barco.jpg"))
    ),
    (72, 82),
)
retrato_pirata = ajustar_a_marco(pirata_imagen, (300, 330))
RETRATOS_CONVERSACION = {
    "Ryan": retrato_prisionero,
    "Rosa Mala": retrato_rosa_mala,
    "Pirata": retrato_pirata,
    "Jefe final": retrato_jefe_final,
}
puas_imagen = pygame.transform.smoothscale(
    quitar_fondo_blanco(
        pygame.image.load(str(carpeta_imagenes / "puas.jpg"))
    ),
    (64, 44),
)
golem_rect = golem_imagen.get_rect(midbottom=(760, 420))
golem_hitbox = pygame.Rect(0, 0, 28, 30)
golem_hitbox.center = golem_rect.center
golem_patrulla = PatrullaIA(
    waypoints,
    velocidad=65,
    multiplicador_persecucion=2.2,
    radio_deteccion=190,
    radio_perdida=290,
    posicion_inicial=golem_hitbox.center,
)
golem_estado_patrulla = golem_patrulla.estado
golem_objetivo_ruta = golem_patrulla.ruta.indice
golem_direccion_x = 1
golem_estado_animacion = "quieto"
golem_tiempo_animacion = 0.0
golem_tiempo_danio = 0.0
golem_tiempo_ataque_animacion = 0.0
golem_tiempo_muerte = 0.0
vida_golem = 500
vida_golem_maxima = 500
nivel = 1
pantalla_inicio = True
pantalla_situacion = True
indice_situacion = 0
tiempo_texto_situacion = 0.0
velocidad_texto_situacion = 4
conversaciones_completadas = set()
tesoro_barco = TesoroBarco()
conversacion_actual = None
indice_conversacion = 0
tiempo_texto_conversacion = 0.0
velocidad_texto_conversacion = 4
numero_modal_activo = False
numero_modal_valor = None
numero_mapa_rect = None
numero_mapa_valor = None
codigo_numeros = [None, None, None, None]
codigo_ingresado = [None, None, None, None]
orden_colores_entrada = list(range(len(COLORES_CODIGO)))
indice_casilla_codigo = 0
mensaje_codigo = ""
pantalla_codigo_visible = False
secuencia_final_indice = None
mapa_familia_visible = False
recompensa_cofre_visible = False
tiempo_recompensa_cofre = 0.0
boton_jugar = pygame.Rect(360, 132, 240, 56)
boton_ir_nivel2 = pygame.Rect(330, 440, 300, 58)
boton_comenzar_nivel = pygame.Rect(330, 470, 300, 58)
armas_seleccionadas = {numero: "arma_base" for numero in (1, 2, 3, 4, 5)}
selector_nivel_pendiente = None
monedas_total = 0
monedas_ganadas_por_nivel = {numero: 0 for numero in range(1, 6)}
recompensa_nivel2_otorgada = False
monedas_nivel3 = []
monedas_nivel3_inicializadas = False
puas_rects = []
puas_dibujos = []
corazones_perdidos_puas = 0
danio_puas_continuo_restante = 0.0
meta_nivel3 = None
meta_nivel5 = None
jefe_final_nivel5 = None
tiempo_humo_jefe_nivel5 = None
victoria_nivel3_tiempo = None
salto_solicitado = False
fuente = pygame.font.Font(None, 24)
fuente_pequena = pygame.font.Font(None, 20)
tiempo_jugado = 0.0
puntaje = 0
enemigos_derrotados_total = 0
estado_juego = GameState()
muerte_registrada = False
energia = 100.0
agua = 100.0
energia_acumulada = 0.0
tiempo_parado = 0.0
mensaje_tesoro = ""
tiempo_mensaje_tesoro = 0.0
pausado = False
ajustando_volumen = False
volumen_musica = 1.0
control_volumen_rect = pygame.Rect(
    const.WIDTH_WINDOW // 2 - 130, 444, 260, 12
)
control_volumen_situacion_rect = pygame.Rect(
    const.WIDTH_WINDOW - 250, 58, 210, 12
)
balas = []
proyectiles_golem = []
enemigos = []
golem_ataque_restante = 0.0
golem_efecto_golpe_restante = 0.0
golem_punto_golpe = None
golem_golpe_direccion = pygame.Vector2(1, 0)
humo_golpes = []
golem_ruta_restante = 0.0
golem_camino = []
golem_objetivo_celda = None
pygame.mixer.music.load(str(carpeta_audio / "cancionSituacion.mp3"))
pygame.mixer.music.play(-1)
pygame.mixer.music.set_volume(volumen_musica)
sonido_teclado = pygame.mixer.Sound(str(carpeta_audio / "teclado.mp3"))
sonido_teclado.set_volume(volumen_musica)
sonido_teclado.play(loops=-1)
sonido_disparo = pygame.mixer.Sound(str(carpeta_audio / "laser.wav"))
sonido_golem_caminar = pygame.mixer.Sound(
    str(carpeta_audio / "qubodup-GhostMoan03.mp3")
)
sonido_proyectil_golem = pygame.mixer.Sound(str(carpeta_audio / "stop.flac"))
sonido_victoria = pygame.mixer.Sound(str(carpeta_audio / "victory.wav"))
sonido_risa_jefe_final = pygame.mixer.Sound(
    str(carpeta_audio / "risaJefeFinal.mp3")
)
victoria_pendiente = False
canal_victoria = None
juego_completado = False
musica_derrota = carpeta_audio / "losegamemusic.ogg"
musica_derrota_activa = False


def reproducir_musica_nivel(nivel_destino):
    global volumen_musica
    musica_por_nivel = {
        1: carpeta_audio / "Winds Of Stories.mp3",
        2: carpeta_audio / "fondomusicaN2.mp3",
        3: carpeta_audio / "musicafondoN3.mp3",
        4: carpeta_audio / "cancionPirata.mp3",
        5: carpeta_audio / "cancionfondo5.mp3",
    }
    pygame.mixer.music.stop()
    pygame.mixer.music.load(str(musica_por_nivel[nivel_destino]))
    pygame.mixer.music.play(-1)
    pygame.mixer.music.set_volume(volumen_musica)
    sonido_golem_caminar.stop()
    if nivel_destino == 1:
        sonido_golem_caminar.play(loops=-1)


def reproducir_musica_victoria():
    pygame.mixer.music.stop()
    pygame.mixer.music.load(str(carpeta_audio / "cancionVictoria.mp3"))
    pygame.mixer.music.play(-1)
    pygame.mixer.music.set_volume(volumen_musica)


def actualizar_volumen_musica(posicion_x, rectangulo=None):
    global volumen_musica
    if rectangulo is None:
        rectangulo = control_volumen_rect
    volumen_musica = max(
        0.0,
        min(
            1.0,
            (posicion_x - rectangulo.left) / rectangulo.width,
        ),
    )
    pygame.mixer.music.set_volume(volumen_musica)
    sonido_teclado.set_volume(volumen_musica)


def iniciar_nivel(nivel_destino, identificador_arma):
    global mapa, player, nivel, enemigos, agua_rect, balas, proyectiles_golem
    global agua_imagen
    global numero_mapa_rect, numero_mapa_valor
    global monedas_nivel3, monedas_nivel3_inicializadas, meta_nivel3
    global puas_rects, puas_dibujos, corazones_perdidos_puas
    global danio_puas_continuo_restante
    global meta_nivel5
    global jefe_final_nivel5, tiempo_humo_jefe_nivel5
    global energia, agua, energia_acumulada
    global tiempo_parado, victoria_pendiente
    global juego_completado, victoria_nivel3_tiempo, musica_derrota_activa
    global muerte_registrada
    global vida_golem, golem_tiempo_danio, golem_tiempo_ataque_animacion
    global golem_tiempo_muerte, golem_estado_animacion
    vida_jugador = player.vida
    jefe_final_nivel5 = None
    tiempo_humo_jefe_nivel5 = None
    ruta_arma = next(
        ruta for clave, _, ruta in ARMAS if clave == identificador_arma
    )

    if nivel_destino == 1:
        agua_imagen = agua_fuente_imagen
        mapa = Mapa(carpeta_mapas / "diseño1.tmx")
        x_inicio, y_inicio = 100, 300
        enemigos = []
        agua_rect.topleft = (mapa.ancho_px - 72, mapa.alto_px - 64)
    elif nivel_destino == 2:
        agua_imagen = agua_fuente_imagen
        mapa = Mapa(carpeta_mapas / "mapa_Pun2.tmx")
        x_inicio, y_inicio = 100, 300
        enemigos = crear_enemigos(
            carpeta_proyecto, waypoints_nivel2, rutas_nivel2
        )
        agua_rect.topleft = (mapa.ancho_px - 72, mapa.alto_px - 64)
    elif nivel_destino == 3:
        agua_imagen = grifoagua_imagen
        mapa = Mapa(
            carpeta_mapas / "mapa3.tmx",
            tiles_solidos=Mapa.TILES_SOLIDOS,
            tiles_plataformas={22},
        )
        x_inicio, y_inicio = 100, 544
        suelo_nivel3 = mapa.alto_px - 2 * mapa.tile_alto
        centro_monstruo = (480, suelo_nivel3 - 11)
        enemigos = [
            Enemigo(
                "Monstruo rosa",
                rosa_monstruo_imagen,
                centro_monstruo,
                vida=120,
                danio=12,
                velocidad=80,
                patrulla=None,
                desplazamiento_sprite_y=-37,
                radio_persecucion=1200,
                puede_saltar=True,
            )
        ]
        if not monedas_nivel3_inicializadas:
            monedas_nivel3 = [
                pygame.Rect(x - 13, y - 13, 26, 26)
                for x, y in ((750, 500), (770, 320), (320, 195))
            ]
            monedas_nivel3_inicializadas = True
        meta_nivel3 = pygame.Rect(870, 120, 84, 84)
        posiciones_puas = (280, 450, 620, 790)
        puas_dibujos = [
            puas_imagen.get_rect(bottomleft=(x, suelo_nivel3 + 4))
            for x in posiciones_puas
        ]
        puas_rects = [
            pygame.Rect(x + 7, suelo_nivel3 - 30, 50, 30)
            for x in posiciones_puas
        ]
        corazones_perdidos_puas = 0
        danio_puas_continuo_restante = 0.0
        agua_rect.topleft = (
            mapa.ancho_px - agua_imagen.get_width() - 8,
            mapa.alto_px - 128,
        )
    elif nivel_destino == 4:
        agua_imagen = grifoagua_barco_imagen
        mapa = Mapa(
            carpeta_mapas / "mapa4_barco.tmx",
            tiles_solidos=Mapa.TILES_SOLIDOS | set(range(111, 121)),
        )
        x_inicio, y_inicio = 430, 320
        enemigos = [
            Enemigo(
                "Pirata",
                pirata_imagen,
                (700, 340),
                vida=225,
                danio=18,
                velocidad=72,
                patrulla=None,
                desplazamiento_sprite_y=-29,
                radio_persecucion=180,
            )
        ]
    else:
        agua_imagen = grifoagua_imagen
        mapa = Mapa(
            carpeta_mapas / "mapa5.tmx",
            tiles_solidos=set(range(1, 39)) - {4, 21, 31},
        )
        x_inicio, y_inicio = 160, 270
        enemigos = crear_enemigos_nivel5(carpeta_proyecto)
        meta_nivel5 = pygame.Rect(24 * 32, 9 * 32, 64, 64)

    numero_mapa_rect = None
    numero_mapa_valor = None
    numero = NUMERO_POR_NIVEL.get(nivel_destino)
    if (
        nivel_destino != 4
        and numero is not None
        and codigo_numeros[nivel_destino - 1] is None
    ):
        numero_mapa_valor = numero
        numero_mapa_rect = imagenes_numeros_pickup[numero].get_rect(
            center=POSICION_NUMERO_POR_NIVEL[nivel_destino]
        )

    agua_rect.size = agua_imagen.get_size()
    if nivel_destino == 4:
        agua_rect.midbottom = POSICION_GRIFO_NIVEL4
    player.detener_sonido_caminar()
    player = Player(x=x_inicio, y=y_inicio, ruta_arma=ruta_arma)
    sonido_risa_jefe_final.stop()
    player.vida = min(vida_jugador, player.vida_maxima)
    nivel = nivel_destino
    if nivel_destino == 1:
        golem_rect.midbottom = (760, 420)
        golem_hitbox.center = golem_rect.center
        vida_golem = vida_golem_maxima
        golem_tiempo_danio = 0.0
        golem_tiempo_ataque_animacion = 0.0
        golem_tiempo_muerte = 0.0
        golem_estado_animacion = "quieto"
    energia = 100.0
    agua = 100.0
    energia_acumulada = 0.0
    tiempo_parado = 0.0
    victoria_pendiente = False
    victoria_nivel3_tiempo = None
    juego_completado = False
    if nivel_destino != 5:
        meta_nivel5 = None
    balas.clear()
    proyectiles_golem.clear()
    humo_golpes.clear()
    musica_derrota_activa = False
    muerte_registrada = False
    reproducir_musica_nivel(nivel_destino)


def regresar_nivel_anterior():
    global monedas_total, selector_nivel_pendiente, victoria_pendiente
    global juego_completado, recompensa_nivel2_otorgada
    global monedas_nivel3, monedas_nivel3_inicializadas

    if nivel <= 1:
        return False

    monedas_total = max(0, monedas_total - monedas_ganadas_por_nivel[nivel])
    monedas_ganadas_por_nivel[nivel] = 0
    if nivel == 2:
        recompensa_nivel2_otorgada = False
    if nivel == 3:
        monedas_nivel3 = []
        monedas_nivel3_inicializadas = False

    selector_nivel_pendiente = None
    victoria_pendiente = False
    juego_completado = False
    nivel_destino = nivel - 1
    iniciar_nivel(nivel_destino, armas_seleccionadas[nivel_destino])
    return True


run = True
while run:
    dt = reloj.tick(const.FPS) / 1000.0
    tiempo_mensaje_tesoro = max(0.0, tiempo_mensaje_tesoro - dt)
    estado_juego.actualizar(
        player,
        nivel,
        tiempo_jugado,
        puntaje,
        enemigos,
        vida_golem if nivel == 1 else 0,
        corazones_perdidos_puas,
    )
    if conversacion_actual is not None:
        nombre_conversacion, dialogos_actuales, retrato_actual = (
            conversacion_actual
        )
        texto_dialogo = dialogos_actuales[indice_conversacion][1]
        total_palabras_dialogo = len(texto_dialogo.split())
        palabras_mostradas = min(
            total_palabras_dialogo,
            int(tiempo_texto_conversacion * velocidad_texto_conversacion),
        )
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                run = False
            elif (
                evento.type == pygame.KEYDOWN
                and evento.key in (
                    pygame.K_RETURN,
                    pygame.K_KP_ENTER,
                    pygame.K_SPACE,
                )
            ) or (
                evento.type == pygame.MOUSEBUTTONDOWN
                and evento.button == 1
                and boton_siguiente_dialogo.collidepoint(evento.pos)
            ):
                if palabras_mostradas >= total_palabras_dialogo:
                    tiempo_texto_conversacion = 0.0
                    if indice_conversacion < len(dialogos_actuales) - 1:
                        indice_conversacion += 1
                    else:
                        conversaciones_completadas.add(
                            nombre_conversacion
                        )
                        conversacion_actual = None
                        sonido_teclado.stop()
                        if nombre_conversacion == "Ryan":
                            numero_modal_activo = True
                            numero_modal_valor = 2
        if not run:
            break
        if conversacion_actual is not None:
            (
                nombre_conversacion,
                dialogos_actuales,
                retrato_actual,
            ) = conversacion_actual
            tiempo_texto_conversacion += dt
            texto_dialogo = dialogos_actuales[indice_conversacion][1]
            palabras_mostradas = min(
                len(texto_dialogo.split()),
                int(tiempo_texto_conversacion * velocidad_texto_conversacion),
            )
            dibujar_conversacion(
                window,
                player,
                retrato_actual,
                dialogos_actuales,
                indice_conversacion,
                boton_siguiente_dialogo,
                palabras_mostradas,
            )
            pygame.display.flip()
        continue

    if numero_modal_activo:
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                run = False
            elif (
                evento.type == pygame.KEYDOWN
                and evento.key in (pygame.K_RETURN, pygame.K_KP_ENTER)
            ):
                if numero_modal_valor == 2 and codigo_numeros[0] is None:
                    codigo_numeros[0] = 2
                elif numero_modal_valor == 1 and codigo_numeros[2] is None:
                    codigo_numeros[2] = 1
                numero_modal_activo = False
                numero_modal_valor = None
        if not run:
            break
        if numero_modal_activo:
            dibujar_revelacion_numero(
                window,
                imagenes_numeros[numero_modal_valor],
                (
                    "Pulsa ENTER para volver al juego"
                    if numero_modal_valor == 2
                    else "Pulsa ENTER para continuar"
                ),
            )
            pygame.display.flip()
        continue

    if pantalla_codigo_visible:
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                run = False
            elif evento.type == pygame.KEYDOWN:
                if evento.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    confirmar_codigo()
                elif evento.key == pygame.K_ESCAPE:
                    pantalla_codigo_visible = False
                elif evento.key == pygame.K_BACKSPACE:
                    if codigo_ingresado[indice_casilla_codigo] is not None:
                        codigo_ingresado[indice_casilla_codigo] = None
                    elif indice_casilla_codigo > 0:
                        indice_casilla_codigo -= 1
                        codigo_ingresado[indice_casilla_codigo] = None
                    mensaje_codigo = ""
                elif evento.key == pygame.K_LEFT:
                    indice_casilla_codigo = max(0, indice_casilla_codigo - 1)
                elif evento.key == pygame.K_RIGHT:
                    indice_casilla_codigo = min(
                        len(codigo_ingresado) - 1,
                        indice_casilla_codigo + 1,
                    )
                else:
                    digito = None
                    if evento.unicode and evento.unicode.isdecimal():
                        digito = int(evento.unicode)
                    elif pygame.K_KP0 <= evento.key <= pygame.K_KP9:
                        digito = evento.key - pygame.K_KP0
                    if digito is not None:
                        codigo_ingresado[indice_casilla_codigo] = digito
                        indice_casilla_codigo = min(
                            len(codigo_ingresado) - 1,
                            indice_casilla_codigo + 1,
                        )
                        mensaje_codigo = ""
            elif evento.type == pygame.MOUSEBUTTONDOWN and evento.button == 1:
                casillas, boton_confirmar = dibujar_pantalla_codigo(
                    window,
                    codigo_ingresado,
                    indice_casilla_codigo,
                    codigo_numeros,
                    mensaje_codigo,
                )
                if boton_confirmar.collidepoint(evento.pos):
                    confirmar_codigo()
                else:
                    for indice, casilla in enumerate(casillas):
                        if casilla.collidepoint(evento.pos):
                            indice_casilla_codigo = indice
                            break
        if not run:
            break
        dibujar_pantalla_codigo(
            window,
            codigo_ingresado,
            indice_casilla_codigo,
            codigo_numeros,
            mensaje_codigo,
        )
        pygame.display.flip()
        continue

    if secuencia_final_indice is not None:
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                run = False
            elif (
                evento.type == pygame.KEYDOWN
                and evento.key in (
                    pygame.K_RETURN,
                    pygame.K_KP_ENTER,
                    pygame.K_SPACE,
                )
            ) or (
                evento.type == pygame.MOUSEBUTTONDOWN
                and evento.button == 1
            ):
                if secuencia_final_indice < len(imagenes_cinematica_final):
                    secuencia_final_indice += 1
                    if secuencia_final_indice == 1:
                        sonido_victoria.stop()
                        reproducir_musica_victoria()
                else:
                    secuencia_final_indice = None
                    juego_completado = True
        if not run:
            break
        if secuencia_final_indice is not None:
            dibujar_secuencia_final(
                window,
                secuencia_final_indice,
                imagenes_cinematica_final,
            )
            pygame.display.flip()
        continue

    if recompensa_cofre_visible:
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                run = False
            elif (
                evento.type == pygame.KEYDOWN
                and evento.key in (
                    pygame.K_RETURN,
                    pygame.K_KP_ENTER,
                    pygame.K_SPACE,
                )
                and tiempo_recompensa_cofre >= 1.95
            ):
                recompensa_cofre_visible = False
        if not run:
            break
        tiempo_recompensa_cofre += dt
        dibujar_recompensa_cofre(window, tiempo_recompensa_cofre)
        pygame.display.flip()
        continue

    if mapa_familia_visible:
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                run = False
            elif evento.type == pygame.KEYDOWN and evento.key in (
                pygame.K_m,
                pygame.K_ESCAPE,
                pygame.K_RETURN,
                pygame.K_KP_ENTER,
            ):
                mapa_familia_visible = False
        if not run:
            break
        if mapa_familia_visible:
            dibujar_mapa_familia(window)
            pygame.display.flip()
        continue

    if pantalla_situacion:
        texto_situacion = SITUACIONES[indice_situacion][1]
        total_palabras_situacion = len(texto_situacion.split())
        palabras_mostradas = min(
            total_palabras_situacion,
            int(tiempo_texto_situacion * velocidad_texto_situacion),
        )
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                run = False
            elif (
                evento.type == pygame.MOUSEBUTTONDOWN
                and evento.button == 1
                and control_volumen_situacion_rect.inflate(0, 18).collidepoint(
                    evento.pos
                )
            ):
                ajustando_volumen = True
                actualizar_volumen_musica(
                    evento.pos[0], control_volumen_situacion_rect
                )
            elif (
                evento.type == pygame.MOUSEMOTION
                and ajustando_volumen
            ):
                actualizar_volumen_musica(
                    evento.pos[0], control_volumen_situacion_rect
                )
            elif (
                evento.type == pygame.MOUSEBUTTONUP
                and evento.button == 1
            ):
                ajustando_volumen = False
            elif (
                evento.type == pygame.MOUSEBUTTONDOWN
                and evento.button == 1
            ) or (
                evento.type == pygame.KEYDOWN
                and evento.key in (
                    pygame.K_RETURN,
                    pygame.K_SPACE,
                    pygame.K_RIGHT,
                )
            ):
                if palabras_mostradas >= total_palabras_situacion:
                    if indice_situacion < len(SITUACIONES) - 1:
                        indice_situacion += 1
                        tiempo_texto_situacion = 0.0
                    else:
                        pantalla_situacion = False
                        sonido_teclado.stop()
                        pygame.mixer.music.stop()
                        pygame.mixer.music.load(
                            str(carpeta_audio / "cancionInicio.mp3")
                        )
                        pygame.mixer.music.play(-1)
                        pygame.mixer.music.set_volume(volumen_musica)
        if not run:
            break
        tiempo_texto_situacion += dt
        texto_situacion = SITUACIONES[indice_situacion][1]
        total_palabras_situacion = len(texto_situacion.split())
        palabras_mostradas = min(
            total_palabras_situacion,
            int(tiempo_texto_situacion * velocidad_texto_situacion),
        )
        dibujar_pantalla_situacion(
            window,
            imagenes_situacion[indice_situacion],
            texto_situacion,
            indice_situacion,
            len(SITUACIONES),
            palabras_mostradas,
        )
        dibujar_control_volumen(
            window, volumen_musica, control_volumen_situacion_rect
        )
        pygame.display.flip()
        continue

    if pantalla_inicio:
        rectangulos_armas = crear_rectangulos_armas(232)
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                run = False
            elif evento.type == pygame.MOUSEBUTTONDOWN and evento.button == 1:
                if boton_jugar.collidepoint(evento.pos):
                    armas_seleccionadas[1] = arma_nivel1_2
                    pantalla_inicio = False
                    iniciar_nivel(1, arma_nivel1_2)
                else:
                    for identificador, rectangulo in rectangulos_armas.items():
                        if rectangulo.collidepoint(evento.pos):
                            arma_nivel1_2 = identificador
                            ruta_arma = next(
                                ruta
                                for clave, _, ruta in ARMAS
                                if clave == identificador
                            )
                            player.equipar_arma(ruta_arma)
                            break
        if not run:
            break
        dibujar_pantalla_inicio(
            window, imagenes_armas, arma_nivel1_2, boton_jugar
        )
        pygame.display.flip()
        continue

    if pausado:
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                run = False
            elif evento.type == pygame.KEYDOWN and evento.key == pygame.K_p:
                pausado = False
                pygame.mixer.unpause()
                pygame.mixer.music.unpause()
            elif (
                evento.type == pygame.MOUSEBUTTONDOWN
                and evento.button == 1
                and control_volumen_rect.inflate(0, 18).collidepoint(evento.pos)
            ):
                ajustando_volumen = True
                actualizar_volumen_musica(evento.pos[0])
            elif evento.type == pygame.MOUSEMOTION and ajustando_volumen:
                actualizar_volumen_musica(evento.pos[0])
            elif evento.type == pygame.MOUSEBUTTONUP and evento.button == 1:
                ajustando_volumen = False
        if not run:
            break
        dibujar_hud(
            window,
            player,
            estado_juego,
            agua,
            energia,
            monedas_total,
            corazones_perdidos_puas,
            codigo_numeros,
        )
        dibujar_pantalla_pausa(window, estado_juego)
        dibujar_control_volumen(
            window, volumen_musica, control_volumen_rect
        )
        pygame.display.flip()
        continue

    if juego_completado:
        player.detener_sonido_caminar()
        regreso_desde_victoria = False
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                run = False
            elif evento.type == pygame.KEYDOWN and evento.key == pygame.K_d:
                regreso_desde_victoria = regresar_nivel_anterior()
        if not run:
            break
        if regreso_desde_victoria:
            continue
        dibujar_pantalla_juego_terminado(
            window,
            tiempo_jugado,
            enemigos_derrotados_total,
            monedas_total,
        )
        pygame.display.flip()
        continue

    if selector_nivel_pendiente is not None:
        player.detener_sonido_caminar()
        nivel_destino = selector_nivel_pendiente
        arma_seleccionada = armas_seleccionadas[nivel_destino]
        rectangulos_armas = crear_rectangulos_armas(260)
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                run = False
            elif evento.type == pygame.MOUSEBUTTONDOWN and evento.button == 1:
                if boton_comenzar_nivel.collidepoint(evento.pos):
                    iniciar_nivel(nivel_destino, arma_seleccionada)
                    armas_seleccionadas[nivel_destino] = arma_seleccionada
                    selector_nivel_pendiente = None
                else:
                    for identificador, rectangulo in rectangulos_armas.items():
                        if rectangulo.collidepoint(evento.pos):
                            arma_seleccionada = identificador
                            armas_seleccionadas[nivel_destino] = identificador
                            break
        if not run:
            break
        dibujar_selector_nivel(
            window,
            imagenes_armas,
            armas_seleccionadas[nivel_destino],
            nivel_destino,
            ARMAS,
            boton_comenzar_nivel,
            estado_juego,
        )
        pygame.display.flip()
        continue

    if victoria_pendiente:
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                run = False
            elif evento.type == pygame.MOUSEBUTTONDOWN and evento.button == 1:
                if boton_ir_nivel2.collidepoint(evento.pos):
                    if canal_victoria is not None:
                        canal_victoria.stop()
                    victoria_pendiente = False
                    selector_nivel_pendiente = 2
        if not run:
            break
        window.fill((25, 34, 48))
        mapa.dibujar(window)
        player.dibujar(window)
        golem_tiempo_muerte += dt
        imagen_golem_actual, desplazamiento_golem_x, desplazamiento_golem_y = (
            animar_imagen_enemigo(
                golem_imagen,
                "morir",
                golem_tiempo_muerte,
                golem_direccion_x,
            )
        )
        rectangulo_golem_animado = imagen_golem_actual.get_rect(
            center=(
                golem_rect.centerx + desplazamiento_golem_x,
                golem_rect.centery + desplazamiento_golem_y,
            )
        )
        window.blit(imagen_golem_actual, rectangulo_golem_animado)
        dibujar_pantalla_final(
            window,
            "¡GOLEM DERROTADO!",
            (255, 215, 70),
            estado_juego,
            "Pulsa IR AL NIVEL 2 y despues elige un arma",
        )
        pygame.draw.rect(window, (54, 127, 82), boton_ir_nivel2, border_radius=12)
        pygame.draw.rect(window, (208, 235, 174), boton_ir_nivel2, 2, border_radius=12)
        texto_nivel2 = pygame.font.Font(None, 32).render(
            "IR AL NIVEL 2", True, (255, 255, 240)
        )
        window.blit(texto_nivel2, texto_nivel2.get_rect(center=boton_ir_nivel2.center))
        pygame.display.flip()
        continue

    tiempo_jugado += dt
    agua = max(0.0, agua - 0.35 * dt)
    player.actualizar(dt)
    if player.estado in ("muriendo", "muerto") and not muerte_registrada:
        estado_juego.muertes += 1
        muerte_registrada = True
    if player.estado == "muriendo" and not musica_derrota_activa:
        pygame.mixer.music.stop()
        pygame.mixer.music.load(str(musica_derrota))
        pygame.mixer.music.play(-1)
        pygame.mixer.music.set_volume(volumen_musica)
        musica_derrota_activa = True
    golem_tiempo_animacion += dt
    golem_tiempo_danio = max(0.0, golem_tiempo_danio - dt)
    golem_tiempo_ataque_animacion = max(
        0.0, golem_tiempo_ataque_animacion - dt
    )
    if vida_golem <= 0:
        golem_tiempo_muerte += dt
    posicion_golem_anterior = golem_hitbox.center
    golem_ataque_restante = max(0.0, golem_ataque_restante - dt)
    golem_efecto_golpe_restante = max(0.0, golem_efecto_golpe_restante - dt)

    salto_solicitado = False
    retroceso_solicitado = False
    interlocutor_actual = obtener_interlocutor_cercano()
    if interlocutor_actual is not None:
        posicionar_boton_hablar(interlocutor_actual[1])
    for evento in pygame.event.get():
        if evento.type == pygame.QUIT:
            run = False
        elif (
            evento.type == pygame.MOUSEBUTTONDOWN
            and evento.button == 1
            and interlocutor_actual is not None
            and boton_hablar.collidepoint(
                posicion_pantalla_a_mundo(evento.pos, nivel)
            )
        ):
            comenzar_conversacion(interlocutor_actual[0])
            break
        elif (
            evento.type == pygame.MOUSEBUTTONDOWN
            and evento.button == 1
            and jugador_cerca_de_casa()
            and todos_los_villanos_derrotados()
            and rectangulo_prompt_casa(meta_nivel5).collidepoint(
                posicion_pantalla_a_mundo(evento.pos, nivel)
            )
        ):
            abrir_pantalla_codigo()
            break
        elif evento.type == pygame.KEYDOWN and evento.key == pygame.K_p:
            pausado = True
            pygame.mixer.pause()
            pygame.mixer.music.pause()
        elif evento.type == pygame.KEYDOWN and evento.key == pygame.K_UP and nivel == 4:
            salto_solicitado = True
        elif evento.type == pygame.KEYDOWN and evento.key == pygame.K_SPACE:
            if nivel in (3, 4):
                salto_solicitado = True
        elif evento.type == pygame.KEYDOWN and evento.key == pygame.K_a:
            if player.arma_id == "arma_base":
                if player.disparar():
                    sonido_disparo.play()
                    direccion = player.direccion_disparo
                    x_disparo, y_disparo = player.posicion_disparo()
                    balas.append(Bala(x_disparo, y_disparo, direccion))
            else:
                aplicar_ataque_jugador(0, es_tecla_a=True)
        elif evento.type == pygame.KEYDOWN and evento.key in (
            pygame.K_1,
            pygame.K_2,
            pygame.K_3,
        ):
            tipo_ataque = {
                pygame.K_1: 0,
                pygame.K_2: 1,
                pygame.K_3: 2,
            }[evento.key]
            aplicar_ataque_jugador(tipo_ataque)
        elif evento.type == pygame.KEYDOWN and evento.key == pygame.K_c:
            player.recargar()
        elif evento.type == pygame.KEYDOWN and evento.key in (
            pygame.K_i,
            pygame.K_j,
            pygame.K_k,
            pygame.K_l,
        ):
            direccion_apuntado = {
                pygame.K_i: "Arriba",
                pygame.K_j: "Izquierda",
                pygame.K_k: "Abajo",
                pygame.K_l: "Derecha",
            }[evento.key]
            player.apuntar(direccion_apuntado)
        elif evento.type == pygame.KEYDOWN and evento.key == pygame.K_h:
            player.curar()
        elif (
            evento.type == pygame.KEYDOWN
            and evento.key == pygame.K_m
            and tesoro_barco.mapa_familia
        ):
            mapa_familia_visible = True
        elif evento.type == pygame.KEYDOWN and evento.key == pygame.K_e:
            if interlocutor_actual is not None:
                comenzar_conversacion(interlocutor_actual[0])
                break
            elif jugador_cerca_del_cofre():
                interactuar_con_cofre()
            elif jugador_cerca_de_casa():
                abrir_pantalla_codigo()
            elif (
                nivel in (1, 2, 3, 4)
                and player.hitbox.inflate(48, 48).colliderect(agua_rect)
            ):
                agua = 100.0
        elif evento.type == pygame.KEYDOWN and evento.key == pygame.K_d:
            if regresar_nivel_anterior():
                retroceso_solicitado = True
                break
        elif evento.type == pygame.KEYDOWN and evento.key == pygame.K_s:
            player.activar_escudo()
        elif evento.type == pygame.KEYUP and evento.key == pygame.K_s:
            player.desactivar_escudo()
        elif evento.type == pygame.KEYDOWN and evento.key == pygame.K_r:
            if player.estado == "muerto":
                player.vida = player.vida_maxima
                iniciar_nivel(nivel, armas_seleccionadas[nivel])

    if retroceso_solicitado:
        continue
    if pantalla_codigo_visible:
        continue
    if conversacion_actual is not None:
        _, dialogos_actuales, retrato_actual = conversacion_actual
        tiempo_texto_conversacion += dt
        texto_dialogo = dialogos_actuales[indice_conversacion][1]
        palabras_mostradas = min(
            len(texto_dialogo.split()),
            int(tiempo_texto_conversacion * velocidad_texto_conversacion),
        )
        dibujar_conversacion(
            window,
            player,
            retrato_actual,
            dialogos_actuales,
            indice_conversacion,
            boton_siguiente_dialogo,
            palabras_mostradas,
        )
        pygame.display.flip()
        continue

    keys = pygame.key.get_pressed()
    dx = 0
    dy = 0

    if keys[pygame.K_LEFT]:
        dx -= const.VELOCIDAD
    if keys[pygame.K_RIGHT]:
        dx += const.VELOCIDAD
    if nivel == 4:
        mitad_hitbox = player.hitbox.width // 2
        limite_izquierdo = 11 * mapa.tile_ancho + mitad_hitbox
        limite_derecho = 24 * mapa.tile_ancho - mitad_hitbox
        destino_x = max(
            limite_izquierdo,
            min(limite_derecho, player.hitbox.centerx + round(dx)),
        )
        dx = destino_x - player.hitbox.centerx
    if nivel == 3 and victoria_nivel3_tiempo is not None:
        player.moviendo = False
    elif nivel in (3, 4):
        escalada = int(keys[pygame.K_UP]) - int(keys[pygame.K_DOWN])
        player.movimiento_plataformas(
            dx, dt, mapa, salto_solicitado, escalada if nivel == 3 else 0
        )
    else:
        if keys[pygame.K_UP]:
            dy -= const.VELOCIDAD
        if keys[pygame.K_DOWN]:
            dy += const.VELOCIDAD
        if dx != 0 or dy != 0:
            movimiento = pygame.Vector2(dx, dy)
            movimiento.scale_to_length(const.VELOCIDAD)
            dx, dy = movimiento
        player.movimiento(dx, dy, mapa)
    if (
        numero_mapa_rect is not None
        and numero_mapa_valor is not None
        and player.hitbox.colliderect(numero_mapa_rect)
    ):
        codigo_numeros[nivel - 1] = numero_mapa_valor
        numero_modal_activo = True
        numero_modal_valor = numero_mapa_valor
        numero_mapa_rect = None
        numero_mapa_valor = None
    if player.moviendo:
        tiempo_parado = 0.0
        energia_acumulada += dt
        while energia_acumulada >= 0.12:
            energia = max(0.0, energia - 1)
            energia_acumulada -= 0.12
    else:
        energia_acumulada = 0.0
        tiempo_parado += dt
        if tiempo_parado >= 2.0:
            energia = min(100.0, energia + 22 * dt)
    if (
        nivel in (1, 2, 3, 4)
        and player.hitbox.colliderect(agua_rect.inflate(48, 48))
    ):
        agua = 100.0
    if nivel == 3:
        monedas_antes = monedas_total
        monedas_total = recoger_monedas(
            player.hitbox, monedas_nivel3, monedas_total
        )
        monedas_ganadas_por_nivel[3] += monedas_total - monedas_antes
        en_puas = any(
            player.hitbox.colliderect(rectangulo) for rectangulo in puas_rects
        )
        if en_puas and player.estado not in ("muriendo", "muerto"):
            if player.estado == "escudo":
                danio_puas_continuo_restante = 1.0
            else:
                danio_puas_continuo_restante -= dt
                if danio_puas_continuo_restante <= 0:
                    player.recibir_dano(5)
                    danio_puas_continuo_restante = 1.0
        else:
            danio_puas_continuo_restante = 0.0
        if jugador_dentro_de_meta_nivel3():
            if (
                victoria_nivel3_tiempo is None
                and enemigos
                and all(enemigo.vida <= 0 for enemigo in enemigos)
                and codigo_numeros[2] == 1
            ):
                victoria_nivel3_tiempo = 1.25
                player.detener_sonido_caminar()
                pygame.mixer.music.stop()
                sonido_victoria.play()
        if victoria_nivel3_tiempo is not None:
            victoria_nivel3_tiempo = max(0.0, victoria_nivel3_tiempo - dt)
            if victoria_nivel3_tiempo == 0:
                selector_nivel_pendiente = 4
                player.detener_sonido_caminar()
    if nivel == 1 and vida_golem > 0 and player.estado not in ("muriendo", "muerto"):
        estado_golem = golem_patrulla.actualizar_estado(
            golem_hitbox.center, player.hitbox.center
        )
        if estado_golem != golem_estado_patrulla:
            golem_camino = []
            golem_ruta_restante = 0.0
            golem_objetivo_ruta = None
            golem_estado_patrulla = estado_golem

        golem_ruta_restante = max(0.0, golem_ruta_restante - dt)
        if estado_golem == EstadoPatrulla.CHASE:
            celda_objetivo = (
                player.hitbox.centerx // mapa.tile_ancho,
                player.hitbox.centery // mapa.tile_alto,
            )
            if golem_ruta_restante == 0 and (
                not golem_camino or celda_objetivo != golem_objetivo_celda
            ):
                golem_camino = encontrar_camino(
                    mapa,
                    golem_hitbox,
                    player.hitbox,
                    distancia_objetivo=TOLERANCIA_WAYPOINT,
                )
                golem_objetivo_celda = celda_objetivo
                golem_ruta_restante = 0.25
            velocidad_golem = golem_patrulla.velocidad_persecucion
        else:
            ruta_golem = golem_patrulla.ruta
            if (
                estado_golem == EstadoPatrulla.PATROL
                and ruta_golem.avanzar_si_llego(golem_hitbox.center)
            ):
                golem_camino = []
                golem_ruta_restante = 0.0
            if golem_objetivo_ruta != ruta_golem.indice:
                golem_camino = []
                golem_ruta_restante = 0.0
                golem_objetivo_ruta = ruta_golem.indice
            if golem_ruta_restante == 0 and not golem_camino:
                objetivo_golem = pygame.Rect(0, 0, 2, 2)
                objetivo_golem.center = (
                    round(ruta_golem.objetivo.x),
                    round(ruta_golem.objetivo.y),
                )
                golem_camino = encontrar_camino(
                    mapa,
                    golem_hitbox,
                    objetivo_golem,
                    distancia_objetivo=TOLERANCIA_WAYPOINT,
                )
                golem_ruta_restante = 0.25
            velocidad_golem = golem_patrulla.velocidad

        if golem_camino:
            proximo_punto = pygame.Vector2(golem_camino[0])
            desplazamiento_golem = proximo_punto - golem_hitbox.center
            distancia = desplazamiento_golem.length()
            paso = velocidad_golem * dt
            if distancia <= paso:
                if desplazamiento_golem.x:
                    golem_direccion_x = (
                        1 if desplazamiento_golem.x > 0 else -1
                    )
                golem_hitbox.center = proximo_punto
                golem_camino.pop(0)
            elif distancia:
                if abs(desplazamiento_golem.x) >= abs(desplazamiento_golem.y):
                    movimiento_x = round(
                        max(-paso, min(paso, desplazamiento_golem.x))
                    )
                    movimiento_y = 0
                else:
                    movimiento_x = 0
                    movimiento_y = round(
                        max(-paso, min(paso, desplazamiento_golem.y))
                    )
                if movimiento_x:
                    golem_direccion_x = 1 if movimiento_x > 0 else -1
                candidato_x = golem_hitbox.move(movimiento_x, 0)
                if movimiento_x and not mapa.colisiona(candidato_x):
                    golem_hitbox = candidato_x
                candidato_y = golem_hitbox.move(0, movimiento_y)
                if movimiento_y and not mapa.colisiona(candidato_y):
                    golem_hitbox = candidato_y
            golem_rect.center = golem_hitbox.center

        distancia_golem = pygame.Vector2(
            player.hitbox.centerx - golem_hitbox.centerx,
            player.hitbox.centery - golem_hitbox.centery,
        ).length()
        if (
            player.hitbox.inflate(16, 16).colliderect(golem_hitbox)
            and golem_ataque_restante == 0
        ):
            player.recibir_dano(15)
            sonido_proyectil_golem.play()
            golem_ataque_restante = 1.0
            golem_tiempo_ataque_animacion = 0.36
            golem_efecto_golpe_restante = 0.36
            golem_punto_golpe = player.rect.center
            golem_golpe_direccion = pygame.Vector2(
                player.hitbox.centerx - golem_hitbox.centerx,
                player.hitbox.centery - golem_hitbox.centery,
            )
            if golem_golpe_direccion.length_squared():
                golem_golpe_direccion.normalize_ip()
            humo_golpes.append(HumoGolpe(golem_hitbox.center, player.hitbox.center))
        elif distancia_golem <= 160 and golem_ataque_restante == 0:
            proyectiles_golem.append(
                ProyectilGolem(golem_rect.center, player.hitbox.center)
            )
            golem_ataque_restante = 1.25
            golem_tiempo_ataque_animacion = 0.36

        desplazamiento_golem_actual = (
            pygame.Vector2(golem_hitbox.center) - posicion_golem_anterior
        )
        if golem_tiempo_danio > 0:
            golem_estado_animacion = "recibir_danio"
        elif golem_tiempo_ataque_animacion > 0:
            golem_estado_animacion = "atacar"
        elif abs(desplazamiento_golem_actual.y) > 1:
            golem_estado_animacion = "saltar"
        elif desplazamiento_golem_actual.length_squared():
            golem_estado_animacion = "caminar"
        else:
            golem_estado_animacion = "quieto"

    if nivel in (2, 3, 4, 5) and player.estado not in ("muriendo", "muerto"):
        for enemigo in enemigos:
            enemigo.actualizar(dt, mapa, player)
            if (
                nivel == 5
                and enemigo is jefe_final_nivel5
                and enemigo.vida > 0
            ):
                distancia_jefe = pygame.Vector2(
                    player.hitbox.centerx - enemigo.hitbox.centerx,
                    player.hitbox.centery - enemigo.hitbox.centery,
                ).length()
                if (
                    player.hitbox.inflate(16, 16).colliderect(enemigo.hitbox)
                    and enemigo.ataque_restante == 0
                ):
                    player.recibir_dano(enemigo.danio)
                    sonido_proyectil_golem.play()
                    enemigo.ataque_restante = 1.0
                    enemigo.tiempo_ataque_animacion = 0.36
                    enemigo.estado_animacion = "atacar"
                    golem_efecto_golpe_restante = 0.36
                    golem_punto_golpe = player.rect.center
                    golem_golpe_direccion = pygame.Vector2(
                        player.hitbox.centerx - enemigo.hitbox.centerx,
                        player.hitbox.centery - enemigo.hitbox.centery,
                    )
                    if golem_golpe_direccion.length_squared():
                        golem_golpe_direccion.normalize_ip()
                    humo_golpes.append(
                        HumoGolpe(enemigo.hitbox.center, player.hitbox.center)
                    )
                elif distancia_jefe <= 160 and enemigo.ataque_restante == 0:
                    proyectiles_golem.append(
                        ProyectilGolem(enemigo.rect.center, player.hitbox.center)
                    )
                    enemigo.ataque_restante = 1.25
                    enemigo.tiempo_ataque_animacion = 0.36
                    enemigo.estado_animacion = "atacar"

    for humo in humo_golpes:
        humo.actualizar(dt)
    humo_golpes = [
        humo for humo in humo_golpes if humo.tiempo < humo.duracion
    ]
    for proyectil in proyectiles_golem[:]:
        proyectil.actualizar(dt)
        if (
            proyectil.rect.colliderect(player.hitbox)
            and player.estado not in ("muriendo", "muerto")
        ):
            distancia_golem = pygame.Vector2(
                player.hitbox.centerx - golem_hitbox.centerx,
                player.hitbox.centery - golem_hitbox.centery,
            ).length()
            if (
                nivel == 1
                and vida_golem > 0
                and distancia_golem <= 160
            ) or (
                nivel == 5
                and jefe_final_nivel5 is not None
                and jefe_final_nivel5.vida > 0
            ):
                player.recibir_dano(proyectil.danio)
                sonido_proyectil_golem.play()
            proyectiles_golem.remove(proyectil)
            humo_golpes.append(
                HumoGolpe(proyectil.rect.center, player.hitbox.center)
            )
            continue
        if (
            proyectil.rect.right < 0
            or proyectil.rect.left > mapa.ancho_px
            or proyectil.rect.bottom < 0
            or proyectil.rect.top > mapa.alto_px
            or mapa.colisiona(proyectil.rect)
        ):
            proyectiles_golem.remove(proyectil)

    for bala in balas[:]:
        bala.actualizar()
        if (
            bala.rect.left > const.WIDTH_WINDOW
            or bala.rect.right < 0
            or bala.rect.top > mapa.alto_px
            or bala.rect.bottom < 0
        ):
            balas.remove(bala)
            continue
        if nivel == 1 and vida_golem > 0 and bala.rect.colliderect(golem_hitbox):
            vida_golem = max(0, vida_golem - bala.danio)
            golem_tiempo_danio = 0.3
            balas.remove(bala)
            if vida_golem == 0:
                puntaje += 20
                enemigos_derrotados_total += 1
                victoria_pendiente = True
                golem_tiempo_muerte = 0.0
                sonido_golem_caminar.stop()
                pygame.mixer.music.stop()
                canal_victoria = sonido_victoria.play()
        elif nivel in (2, 3, 4, 5):
            enemigo_impactado = next(
                (
                    enemigo
                    for enemigo in enemigos
                    if enemigo.vida > 0 and bala.rect.colliderect(enemigo.hitbox)
                ),
                None,
            )
            if enemigo_impactado is not None:
                enemigo_impactado.recibir_dano(bala.danio)
                if enemigo_impactado.vida == 0:
                    if enemigo_impactado is jefe_final_nivel5:
                        sonido_risa_jefe_final.stop()
                    puntaje += 30 if nivel == 4 else 10
                    registrar_derrota_enemigo(enemigo_impactado)
                balas.remove(bala)

    if nivel == 5:
        enemigos_finales = [
            enemigo
            for enemigo in enemigos
            if enemigo.nombre.startswith("Enemigo final ")
        ]
        if (
            len(enemigos_finales) == 5
            and all(enemigo.vida <= 0 for enemigo in enemigos_finales)
            and jefe_final_nivel5 is None
        ):
            jefe_final_nivel5 = Enemigo(
                "Jefe final",
                jefe_final_imagen,
                (800, 360),
                vida=400,
                danio=20,
                velocidad=55,
                patrulla=None,
                radio_persecucion=None,
                ataque_cercano=False,
            )
            tiempo_humo_jefe_nivel5 = 0.0
        if tiempo_humo_jefe_nivel5 is not None:
            tiempo_humo_jefe_nivel5 += dt
            if tiempo_humo_jefe_nivel5 >= 1.8:
                enemigos.append(jefe_final_nivel5)
                sonido_risa_jefe_final.play(loops=-1)
                tiempo_humo_jefe_nivel5 = None
                comenzar_conversacion("Jefe final")

    if (
        nivel in (2, 4)
        and enemigos
        and all(enemigo.vida == 0 for enemigo in enemigos)
        and all(enemigo.tiempo_muerte >= 0.8 for enemigo in enemigos)
    ):
        if nivel == 2 and selector_nivel_pendiente is None:
            if not recompensa_nivel2_otorgada:
                monedas_total += 60
                monedas_ganadas_por_nivel[2] += 60
                recompensa_nivel2_otorgada = True
            selector_nivel_pendiente = 3
            pygame.mixer.music.stop()
            sonido_victoria.play()
        elif (
            nivel == 4
            and tesoro_barco.abierto
            and selector_nivel_pendiente is None
        ):
            selector_nivel_pendiente = 5
            pygame.mixer.music.stop()
            sonido_victoria.play()

    ventana_juego = window
    escena_nivel = None
    if nivel in (4, 5):
        escena_nivel = pygame.Surface((const.WIDTH_WINDOW, mapa.alto_px))
        window = escena_nivel
    if nivel in (3, 4, 5):
        if nivel == 4:
            window.blit(fondo_nivel4, (0, 0))
        else:
            window.fill((135, 205, 235))
    mapa.dibujar(window)
    if nivel in (1, 2, 3, 4):
        window.blit(agua_imagen, agua_rect)
        etiqueta_agua = fuente_pequena.render("AGUA", True, (235, 250, 255))
        window.blit(
            etiqueta_agua,
            etiqueta_agua.get_rect(midtop=(agua_rect.centerx, agua_rect.bottom + 3)),
        )
    if nivel == 4:
        cofre_imagen = (
            cofre_imagen_abierto
            if tesoro_barco.abierto
            else cofre_imagen_cerrado
        )
        window.blit(cofre_imagen, cofre_rect)
    if nivel == 5 and meta_nivel5 is not None:
        pygame.draw.ellipse(window, (255, 215, 70), meta_nivel5, 4)
    if nivel == 3 and meta_nivel3 is not None:
        pygame.draw.ellipse(window, (255, 215, 70), meta_nivel3, 4)
    if nivel == 1 and (vida_golem > 0 or golem_tiempo_muerte < 0.8):
        estado_golem_para_dibujar = (
            "morir"
            if vida_golem <= 0
            else golem_estado_animacion
        )
        tiempo_animacion_golem = (
            golem_tiempo_muerte
            if vida_golem <= 0
            else golem_tiempo_animacion
        )
        imagen_golem_actual, desplazamiento_golem_x, desplazamiento_golem_y = (
            animar_imagen_enemigo(
                golem_imagen,
                estado_golem_para_dibujar,
                tiempo_animacion_golem,
                golem_direccion_x,
            )
        )
        rectangulo_golem_animado = imagen_golem_actual.get_rect(
            center=(
                golem_rect.centerx + desplazamiento_golem_x,
                golem_rect.centery + desplazamiento_golem_y,
            )
        )
        window.blit(imagen_golem_actual, rectangulo_golem_animado)
    if nivel == 1 and vida_golem > 0:
        vida_golem_x = golem_rect.centerx - 50
        pygame.draw.rect(window, (45, 30, 28), (vida_golem_x, golem_rect.y - 16, 100, 10))
        ancho_barra_vida = round(100 * vida_golem / vida_golem_maxima)
        pygame.draw.rect(
            window,
            (190, 62, 48),
            (vida_golem_x, golem_rect.y - 16, ancho_barra_vida, 10),
        )
    for enemigo in enemigos:
        enemigo.dibujar(window, fuente_pequena)
    if (
        nivel == 5
        and jefe_final_nivel5 is not None
        and tiempo_humo_jefe_nivel5 is not None
    ):
        humo_aparicion = humo_jefe_nivel5_imagen.copy()
        humo_aparicion.set_alpha(
            max(0, round(255 * min(1, (1.8 - tiempo_humo_jefe_nivel5) / 0.6)))
        )
        window.blit(
            humo_aparicion,
            humo_aparicion.get_rect(center=jefe_final_nivel5.rect.center),
        )
    if nivel == 3:
        for rectangulo in puas_dibujos:
            window.blit(puas_imagen, rectangulo)
        for moneda in monedas_nivel3:
            window.blit(
                moneda_imagen, moneda_imagen.get_rect(center=moneda.center)
            )
    for bala in balas:
        bala.dibujar(window)
    for proyectil in proyectiles_golem:
        proyectil.dibujar(window)
    interlocutor_visible = obtener_interlocutor_cercano()
    if nivel == 1:
        window.blit(prisionero_imagen, prisionero_rect)
    if interlocutor_visible is not None:
        nombre_interlocutor, rect_interlocutor = interlocutor_visible
        posicionar_boton_hablar(rect_interlocutor)
        dibujar_boton_hablar(
            window, boton_hablar, nombre_interlocutor
        )
    if jugador_cerca_del_cofre():
        dibujar_prompt_cofre(
            window,
            (
                "Abrir tesoro [E]"
                if tesoro_barco.llave_pirata
                else "Cofre cerrado"
            ),
        )
    if nivel == 5 and meta_nivel5 is not None and jugador_cerca_de_casa():
        if todos_los_villanos_derrotados():
            texto_casa = "Ingresar código [E]"
        elif tiempo_humo_jefe_nivel5 is not None:
            texto_casa = "El jefe final está apareciendo"
        elif jefe_final_nivel5 is not None:
            texto_casa = "Derrota al jefe final"
        else:
            restantes = sum(enemigo.vida > 0 for enemigo in enemigos)
            texto_casa = f"Derrota a los villanos ({restantes})"
        dibujar_prompt_casa(
            window,
            meta_nivel5,
            texto_casa,
            todos_los_villanos_derrotados(),
        )
    if numero_mapa_rect is not None and numero_mapa_valor is not None:
        window.blit(
            imagenes_numeros_pickup[numero_mapa_valor],
            numero_mapa_rect,
        )
    player.dibujar(interfaz=window)
    if nivel in (4, 5) and tesoro_barco.llave_pirata:
        dibujar_llave_en_mano(window, player)
    if nivel == 3 and victoria_nivel3_tiempo is not None:
        distancia_humo = 38 if player.direccion == "Derecha" else -38
        humo_rect = humo_nivel3_imagen.get_rect(
            center=(
                player.rect.centerx + distancia_humo,
                player.rect.centery + 5,
            )
        )
        window.blit(humo_nivel3_imagen, humo_rect)
    if golem_efecto_golpe_restante > 0 and (
        nivel == 1
        or (
            nivel == 5
            and jefe_final_nivel5 is not None
            and jefe_final_nivel5.vida > 0
        )
    ):
        progreso_golpe = 1 - golem_efecto_golpe_restante / 0.36
        extension_brazo = 16 + 24 * min(progreso_golpe * 2, 1)
        atacante_rect = golem_rect if nivel == 1 else jefe_final_nivel5.rect
        origen_brazo = pygame.Vector2(
            atacante_rect.centerx,
            atacante_rect.centery + 7,
        )
        punto_puno = origen_brazo + golem_golpe_direccion * extension_brazo
        inicio_puno = (round(origen_brazo.x), round(origen_brazo.y))
        fin_puno = (round(punto_puno.x), round(punto_puno.y))
        pygame.draw.line(window, (55, 48, 47), inicio_puno, fin_puno, 15)
        pygame.draw.line(window, (145, 125, 105), inicio_puno, fin_puno, 10)
        pygame.draw.circle(window, (75, 65, 58), fin_puno, 11)
        pygame.draw.circle(window, (185, 160, 132), fin_puno, 8)
    for humo in humo_golpes:
        humo.dibujar(window)
    if golem_efecto_golpe_restante > 0 and golem_punto_golpe is not None:
        efecto = pygame.Surface((40, 40), pygame.SRCALPHA)
        pygame.draw.line(efecto, (255, 55, 45, 235), (7, 7), (33, 33), 5)
        pygame.draw.line(efecto, (255, 225, 110, 255), (29, 6), (10, 34), 3)
        pygame.draw.line(efecto, (255, 55, 45, 190), (5, 20), (35, 20), 2)
        window.blit(efecto, efecto.get_rect(center=golem_punto_golpe))
    if escena_nivel is not None:
        zoom = ESCALA_CAMARA_NIVELES[nivel]
        enfoque = ENFOQUE_CAMARA_NIVELES[nivel]
        tamano_escena = (
            round(escena_nivel.get_width() * zoom),
            round(escena_nivel.get_height() * zoom),
        )
        escena_ampliada = pygame.transform.scale(
            escena_nivel, tamano_escena
        )
        posicion_escena = (
            round(const.WIDTH_WINDOW / 2 - enfoque[0] * zoom),
            round(mapa.alto_px / 2 - enfoque[1] * zoom),
        )
        window = ventana_juego
        window.fill((15, 25, 38))
        window.blit(escena_ampliada, posicion_escena)
    pygame.draw.rect(window, (24, 24, 30), (0, mapa.alto_px, const.WIDTH_WINDOW, 60))
    pygame.draw.rect(window, (90, 45, 48), (18, mapa.alto_px + 12, 204, 18))
    pygame.draw.rect(
        window,
        (65, 190, 105),
        (18, mapa.alto_px + 12, round(204 * player.vida / player.vida_maxima), 18),
    )
    if player.arma_id == "arma_base":
        estado_arma = f"Municion: {player.municion}/30 (C recargar)"
    else:
        nombre_arma = "Espada" if player.arma_id == "espada_magica" else "Hacha"
        estado_arma = f"{nombre_arma} equipada  |  H: curar"
    texto = fuente.render(
        f"{player.estado}  |  {estado_arma}", True, (245, 242, 226)
    )
    window.blit(texto, (238, mapa.alto_px + 10))
    estado_juego.actualizar(
        player,
        nivel,
        tiempo_jugado,
        puntaje,
        enemigos,
        vida_golem if nivel == 1 else 0,
        corazones_perdidos_puas,
    )
    accion_arma = (
        "A: disparar" if player.arma_id == "arma_base" else "A: golpear"
    )
    controles_arma = (
        f"{accion_arma}  1-3: ataques  C: recargar  H: curar"
        if player.arma_id == "arma_base"
        else f"{accion_arma}  1-3: ataques  H: curar"
    )
    if tesoro_barco.mapa_familia:
        controles_arma += "  M: mapa"
    if nivel == 3:
        texto_controles = (
            "IZQ/DER: caminar  ESPACIO: saltar  ARRIBA/ABAJO: escaleras  "
            f"{controles_arma}  D: volver"
        )
    elif nivel == 4:
        texto_controles = (
            "IZQ/DER: caminar  ARRIBA/ESPACIO: saltar  "
            f"{controles_arma}  D: volver"
        )
    else:
        texto_controles = (
            f"Flechas: mover  IJKL: apuntar  {controles_arma}  D: volver"
        )
    controles = fuente_pequena.render(
        texto_controles, True, (205, 205, 198)
    )
    window.blit(controles, (18, mapa.alto_px + 37))
    if nivel == 1 and vida_golem > 0:
        objetivo = fuente_pequena.render("Derrota al golem para entrar al bosque", True, (255, 230, 180))
        window.blit(objetivo, (620, mapa.alto_px + 10))
    elif nivel == 2:
        enemigos_restantes = sum(enemigo.vida > 0 for enemigo in enemigos)
        texto_objetivo = (
            f"Enemigos restantes: {enemigos_restantes}"
            if enemigos_restantes
            else "Bosque despejado"
        )
        objetivo = fuente_pequena.render(
            texto_objetivo, True, (170, 220, 170)
        )
        window.blit(objetivo, (620, mapa.alto_px + 10))
    elif nivel == 3:
        if any(enemigo.vida > 0 for enemigo in enemigos):
            texto_objetivo = "Derrota a Rosa Mala para obtener el numero 1"
        else:
            texto_objetivo = "Llega a la salida marcada para continuar"
        objetivo = fuente_pequena.render(
            f"{texto_objetivo}  |  Monedas: +5 al tocar",
            True,
            (255, 230, 180),
        )
        window.blit(objetivo, (620, mapa.alto_px + 10))
    elif nivel == 4:
        if estado_juego.enemigos_restantes:
            texto_objetivo = "Derrota al pirata para conseguir la llave"
        elif not tesoro_barco.abierto:
            texto_objetivo = "Usa la llave del pirata para abrir el cofre [E]"
        else:
            texto_objetivo = "Tesoro abierto; sigue la ruta del mapa [M]"
        objetivo = fuente_pequena.render(
            texto_objetivo, True, (255, 230, 180)
        )
        window.blit(objetivo, (620, mapa.alto_px + 10))
    elif nivel == 5:
        restantes = sum(enemigo.vida > 0 for enemigo in enemigos)
        if tiempo_humo_jefe_nivel5 is not None:
            texto_objetivo = "El jefe final está apareciendo"
        elif jefe_final_nivel5 is not None and jefe_final_nivel5.vida > 0:
            texto_objetivo = "Derrota al jefe final"
        elif todos_los_villanos_derrotados():
            texto_objetivo = "Casa: ingresa código [E]"
        else:
            texto_objetivo = f"Enemigos restantes: {restantes}"
        objetivo = fuente_pequena.render(
            texto_objetivo,
            True,
            (255, 230, 180),
        )
        window.blit(objetivo, (620, mapa.alto_px + 10))
    dibujar_hud(
        window,
        player,
        estado_juego,
        agua,
        energia,
        monedas_total,
        corazones_perdidos_puas,
        codigo_numeros,
    )
    if tiempo_mensaje_tesoro > 0:
        banda = pygame.Rect(160, 122, const.WIDTH_WINDOW - 320, 44)
        pygame.draw.rect(window, (54, 35, 18), banda, border_radius=10)
        pygame.draw.rect(window, (241, 194, 77), banda, 2, border_radius=10)
        aviso = fuente_pequena.render(
            mensaje_tesoro, True, (255, 244, 211)
        )
        window.blit(aviso, aviso.get_rect(center=banda.center))
    if player.estado == "muerto":
        dibujar_pantalla_final(
            window,
            "GAME OVER",
            (235, 75, 85),
            estado_juego,
            "Pulsa R para volver a intentarlo",
        )

    pygame.display.update()


# FUNCIÓN PARA OBTENER TILES
def get_gid(x, y):
    tile_x = int(x // tmx_data.tilewidth)
    tile_y = int(y // tmx_data.tileheight)

    if (
        tile_x < 0
        or tile_y < 0
        or tile_x >= tmx_data.width
        or tile_y >= tmx_data.height
    ):
        return -1

    layer = tmx_data.get_layer_by_name("Capa de patrones")

    return layer.data[tile_y][tile_x]


pygame.quit()