import csv
import io
import xml.etree.ElementTree as ET
from pathlib import Path

import pygame


class Mapa:
    TILES_SOLIDOS = {1, 2, 3, 6, 8, 9, 11, 12, 13, 14, 15}

    def __init__(
        self, ruta_tmx, tiles_solidos=None, tiles_plataformas=None
    ):
        ruta_tmx = Path(ruta_tmx)
        self.tiles_solidos = (
            self.TILES_SOLIDOS if tiles_solidos is None else tiles_solidos
        )
        self.tiles_plataformas = (
            set() if tiles_plataformas is None else tiles_plataformas
        )
        raiz = ET.parse(ruta_tmx).getroot()
        self.ancho = int(raiz.attrib["width"])
        self.alto = int(raiz.attrib["height"])
        self.tile_ancho = int(raiz.attrib["tilewidth"])
        self.tile_alto = int(raiz.attrib["tileheight"])
        self.ancho_px = self.ancho * self.tile_ancho
        self.alto_px = self.alto * self.tile_alto

        self.tiles = {}
        for tileset_ref in raiz.findall("tileset"):
            ruta_tileset = ruta_tmx.parent / tileset_ref.attrib["source"]
            tileset = ET.parse(ruta_tileset).getroot()
            columnas = int(tileset.attrib["columns"])
            cantidad = int(tileset.attrib["tilecount"])
            imagen_info = tileset.find("image")
            imagen = pygame.image.load(
                str(ruta_tileset.parent / imagen_info.attrib["source"])
            ).convert_alpha()
            gid_inicial = int(tileset_ref.attrib["firstgid"])

            for indice in range(cantidad):
                x = (indice % columnas) * self.tile_ancho
                y = (indice // columnas) * self.tile_alto
                self.tiles[gid_inicial + indice] = imagen.subsurface(
                    (x, y, self.tile_ancho, self.tile_alto)
                ).copy()

        self.capas = []
        self.celdas = [[0 for _ in range(self.ancho)] for _ in range(self.alto)]
        self.gids_celdas = [
            [[] for _ in range(self.ancho)] for _ in range(self.alto)
        ]
        for capa in raiz.findall("layer"):
            datos = capa.find("data")
            if datos.attrib.get("encoding") != "csv":
                raise ValueError("El mapa debe guardar sus tiles en formato CSV")
            filas = [
                [int(valor) for valor in fila if valor.strip()]
                for fila in csv.reader(io.StringIO(datos.text.strip()))
            ]
            if len(filas) != self.alto or any(
                len(fila) != self.ancho for fila in filas
            ):
                raise ValueError(
                    "Las dimensiones de los tiles no coinciden con el mapa"
                )
            self.capas.append(filas)
            for y, fila in enumerate(filas):
                for x, gid_con_banderas in enumerate(fila):
                    gid = gid_con_banderas & 0x1FFFFFFF
                    if gid:
                        self.celdas[y][x] = gid_con_banderas
                        self.gids_celdas[y][x].append(gid)

    def dibujar(self, superficie):
        for capa in self.capas:
            for y, fila in enumerate(capa):
                for x, gid_con_banderas in enumerate(fila):
                    gid = gid_con_banderas & 0x1FFFFFFF
                    if gid:
                        tile = self.tiles[gid]
                        diagonal = bool(gid_con_banderas & 0x20000000)
                        horizontal = bool(gid_con_banderas & 0x80000000)
                        vertical = bool(gid_con_banderas & 0x40000000)
                        if diagonal:
                            tile = pygame.transform.rotate(tile, 90)
                            tile = pygame.transform.flip(tile, True, False)
                        if horizontal or vertical:
                            tile = pygame.transform.flip(tile, horizontal, vertical)
                        superficie.blit(
                            tile, (x * self.tile_ancho, y * self.tile_alto)
                        )

    def colisiona(self, rectangulo):
        if (
            rectangulo.left < 0
            or rectangulo.top < 0
            or rectangulo.right > self.ancho_px
            or rectangulo.bottom > self.alto_px
        ):
            return True

        x_inicio = rectangulo.left // self.tile_ancho
        x_fin = (rectangulo.right - 1) // self.tile_ancho
        y_inicio = rectangulo.top // self.tile_alto
        y_fin = (rectangulo.bottom - 1) // self.tile_alto
        for y in range(y_inicio, y_fin + 1):
            for x in range(x_inicio, x_fin + 1):
                if any(
                    gid in self.tiles_solidos
                    for gid in self.gids_celdas[y][x]
                ):
                    return True
        return False

    def altura_plataforma(self, rectangulo, candidato):
        if candidato.bottom < rectangulo.bottom:
            return None

        y_inicio = max(0, rectangulo.bottom // self.tile_alto)
        y_fin = min(candidato.bottom // self.tile_alto, self.alto - 1)
        x_inicio = max(0, candidato.left // self.tile_ancho)
        x_fin = min(
            (candidato.right - 1) // self.tile_ancho,
            self.ancho - 1,
        )
        for y in range(y_inicio, y_fin + 1):
            altura = y * self.tile_alto
            if not rectangulo.bottom <= altura <= candidato.bottom:
                continue
            for x in range(x_inicio, x_fin + 1):
                if any(
                    gid in self.tiles_plataformas
                    for gid in self.gids_celdas[y][x]
                ):
                    return altura
        return None

    def toca_tiles(self, rectangulo, gids):
        x_inicio = max(0, rectangulo.left // self.tile_ancho)
        x_fin = min((rectangulo.right - 1) // self.tile_ancho, self.ancho - 1)
        y_inicio = max(0, rectangulo.top // self.tile_alto)
        y_fin = min((rectangulo.bottom - 1) // self.tile_alto, self.alto - 1)
        for y in range(y_inicio, y_fin + 1):
            for x in range(x_inicio, x_fin + 1):
                if any(gid in gids for gid in self.gids_celdas[y][x]):
                    return True
        return False