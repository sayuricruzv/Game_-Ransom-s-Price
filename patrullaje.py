from enum import Enum
from pathlib import Path

import pygame
from pytmx import TiledMap, TiledObjectGroup


TOLERANCIA_WAYPOINT = 24


class EstadoPatrulla(Enum):
    PATROL = "PATROL"
    CHASE = "CHASE"
    RETURN = "RETURN"


def cargar_waypoints(ruta_mapa, nombre_capa="waypoints"):
    mapa_tiled = TiledMap(str(Path(ruta_mapa)), load_all_tiles=False)
    capa = mapa_tiled.get_layer_by_name(nombre_capa)
    if not isinstance(capa, TiledObjectGroup):
        raise ValueError(f"No existe una capa de objetos llamada '{nombre_capa}'")

    puntos = [
        pygame.Vector2(objeto.x, objeto.y)
        for objeto in capa
        if objeto.width == 0
        and objeto.height == 0
        and not getattr(objeto, "points", None)
    ]
    if len(puntos) < 3:
        raise ValueError(
            f"La capa '{nombre_capa}' debe contener al menos 3 objetos punto"
        )
    return puntos


def cargar_ruta_poligonal(ruta_mapa, nombre_objeto, nombre_capa="waypoints"):
    mapa_tiled = TiledMap(str(Path(ruta_mapa)), load_all_tiles=False)
    capa = mapa_tiled.get_layer_by_name(nombre_capa)
    if not isinstance(capa, TiledObjectGroup):
        raise ValueError(f"No existe una capa de objetos llamada '{nombre_capa}'")

    for objeto in capa:
        if objeto.name == nombre_objeto and getattr(objeto, "points", None):
            puntos = [pygame.Vector2(punto) for punto in objeto.points]
            if len(puntos) < 3:
                raise ValueError(
                    f"El recorrido '{nombre_objeto}' debe tener al menos 3 puntos"
                )
            return puntos
    raise ValueError(f"No existe un recorrido poligonal llamado '{nombre_objeto}'")


class PatrullaBasica:
    def __init__(self, posicion, eje="horizontal", distancia=120):
        if eje not in ("horizontal", "vertical"):
            raise ValueError("El eje debe ser 'horizontal' o 'vertical'")
        if distancia <= 0:
            raise ValueError("La distancia de patrulla debe ser positiva")

        self.origen = pygame.Vector2(posicion)
        self.eje = eje
        self.distancia = distancia
        self.direccion = 1

    def actualizar(self, posicion, velocidad, dt):
        actual = pygame.Vector2(posicion)
        atributo = "x" if self.eje == "horizontal" else "y"
        minimo = getattr(self.origen, atributo) - self.distancia / 2
        maximo = getattr(self.origen, atributo) + self.distancia / 2
        tramo = maximo - minimo
        desplazamiento = getattr(actual, atributo) - minimo
        fase = desplazamiento if self.direccion > 0 else 2 * tramo - desplazamiento
        fase = (fase + velocidad * dt) % (2 * tramo)
        if fase <= tramo:
            siguiente = minimo + fase
            self.direccion = 1 if fase < tramo else -1
        else:
            siguiente = maximo - (fase - tramo)
            self.direccion = -1
        setattr(actual, atributo, siguiente)
        return actual


class PatrullaWaypoints:
    def __init__(self, puntos, velocidad=85, posicion_inicial=None):
        if len(puntos) < 3:
            raise ValueError("La patrulla por waypoints requiere al menos 3 puntos")
        if velocidad <= 0:
            raise ValueError("La velocidad debe ser positiva")

        self.puntos = [pygame.Vector2(punto) for punto in puntos]
        self.velocidad = velocidad
        if posicion_inicial is None:
            self.indice = 0
        else:
            inicio = pygame.Vector2(posicion_inicial)
            self.indice = min(
                range(len(self.puntos)),
                key=lambda indice: inicio.distance_squared_to(self.puntos[indice]),
            )
        self.direccion_x = 1

    @property
    def objetivo(self):
        return self.puntos[self.indice]

    def actualizar(
        self, posicion, dt, velocidad=None, avanzar_al_llegar=True
    ):
        actual = pygame.Vector2(posicion)
        desplazamiento = self.objetivo - actual
        distancia = desplazamiento.length()
        paso = (self.velocidad if velocidad is None else velocidad) * dt

        if distancia <= paso:
            actual = self.objetivo.copy()
            if avanzar_al_llegar:
                self.indice = (self.indice + 1) % len(self.puntos)
        elif distancia:
            actual += desplazamiento * (paso / distancia)

        if actual.x != posicion[0]:
            self.direccion_x = 1 if actual.x > posicion[0] else -1
        return actual

    def regresar_al_punto_mas_cercano(self, posicion):
        inicio = pygame.Vector2(posicion)
        self.indice = min(
            range(len(self.puntos)),
            key=lambda indice: inicio.distance_squared_to(self.puntos[indice]),
        )

    def avanzar_si_llego(self, posicion, tolerancia=TOLERANCIA_WAYPOINT):
        if pygame.Vector2(posicion).distance_to(self.objetivo) > tolerancia:
            return False
        self.indice = (self.indice + 1) % len(self.puntos)
        return True


class PatrullaIA:
    def __init__(
        self,
        puntos,
        velocidad=95,
        multiplicador_persecucion=1.6,
        radio_deteccion=150,
        radio_perdida=230,
        posicion_inicial=None,
    ):
        if radio_deteccion <= 0 or radio_perdida <= radio_deteccion:
            raise ValueError(
                "El radio de pérdida debe ser mayor que el radio de detección"
            )
        if multiplicador_persecucion <= 1:
            raise ValueError("El multiplicador de persecución debe ser mayor que 1")

        self.ruta = PatrullaWaypoints(puntos, velocidad, posicion_inicial)
        self.velocidad = velocidad
        self.velocidad_persecucion = velocidad * multiplicador_persecucion
        self.radio_deteccion = radio_deteccion
        self.radio_perdida = radio_perdida
        self.estado = EstadoPatrulla.PATROL
        self.indice_retorno = None

    def actualizar_estado(self, posicion, jugador):
        distancia = pygame.Vector2(posicion).distance_to(jugador)
        if self.estado == EstadoPatrulla.CHASE:
            if distancia > self.radio_perdida:
                self.estado = EstadoPatrulla.RETURN
                self.ruta.regresar_al_punto_mas_cercano(posicion)
                self.indice_retorno = self.ruta.indice
        elif distancia <= self.radio_deteccion:
            self.estado = EstadoPatrulla.CHASE
        elif self.estado == EstadoPatrulla.RETURN:
            if self.indice_retorno is not None:
                punto_retorno = self.ruta.puntos[self.indice_retorno]
            else:
                return self.estado
            if (
                pygame.Vector2(posicion).distance_to(punto_retorno)
                <= TOLERANCIA_WAYPOINT
            ):
                self.estado = EstadoPatrulla.PATROL
                self.indice_retorno = None
        return self.estado
