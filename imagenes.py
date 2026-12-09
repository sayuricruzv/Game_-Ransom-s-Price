import pygame


def quitar_fondo_blanco(imagen, tolerancia=28):
    """Hace transparentes las zonas casi blancas conectadas con los bordes."""
    imagen = imagen.convert_alpha()
    ancho, alto = imagen.get_size()
    candidatos = pygame.mask.from_threshold(
        imagen,
        (255, 255, 255, 255),
        (tolerancia, tolerancia, tolerancia, 255),
    )
    fondo = pygame.mask.Mask((ancho, alto))

    for componente in candidatos.connected_components():
        toca_borde = any(
            componente.get_at((x, y))
            for x, y in (
                *((x, 0) for x in range(ancho)),
                *((x, alto - 1) for x in range(ancho)),
                *((0, y) for y in range(alto)),
                *((ancho - 1, y) for y in range(alto)),
            )
        )
        if toca_borde:
            fondo.draw(componente, (0, 0))

    mascara_alpha = fondo.to_surface(
        setcolor=(255, 255, 255, 0),
        unsetcolor=(255, 255, 255, 255),
    )
    imagen.blit(mascara_alpha, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return imagen.subsurface(imagen.get_bounding_rect()).copy()


def ajustar_a_marco(imagen, tamano):
    ancho, alto = imagen.get_size()
    escala = min(tamano[0] / ancho, tamano[1] / alto)
    dimensiones = max(1, round(ancho * escala)), max(1, round(alto * escala))
    ajustada = pygame.transform.smoothscale(imagen, dimensiones)
    marco = pygame.Surface(tamano, pygame.SRCALPHA)
    marco.blit(ajustada, ajustada.get_rect(center=marco.get_rect().center))
    return marco


def ajustar_a_pantalla_completa(imagen, tamano):
    ancho, alto = imagen.get_size()
    escala = max(tamano[0] / ancho, tamano[1] / alto)
    dimensiones = max(1, round(ancho * escala)), max(1, round(alto * escala))
    ajustada = pygame.transform.smoothscale(imagen, dimensiones)
    pantalla = pygame.Surface(tamano, pygame.SRCALPHA)
    pantalla.blit(ajustada, ajustada.get_rect(center=pantalla.get_rect().center))
    return pantalla
