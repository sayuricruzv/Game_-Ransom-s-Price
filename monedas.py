def recoger_monedas(hitbox, monedas, total):
    recogidas = [moneda for moneda in monedas if hitbox.colliderect(moneda)]
    for moneda in recogidas:
        monedas.remove(moneda)
    return total + 5 * len(recogidas)
