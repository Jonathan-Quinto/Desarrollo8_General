"""
Generación de datos simulados y ejecución de ciclos (requisito 5).
"""

from __future__ import annotations

import random
import string

from parqueo.config import (
    MAX_MOVIMIENTOS_ALEATORIOS,
    MINUTOS_MAX_POR_CICLO,
    MINUTOS_MIN_POR_CICLO,
)
from parqueo.estacionamiento import Estacionamiento


def generar_placa(existentes: set[str] | None = None) -> str:
    """Genera una placa aleatoria única con formato AB1234."""
    existentes = existentes or set()
    while True:
        placa = "".join(random.choices(string.ascii_uppercase, k=2)) + "".join(
            random.choices(string.digits, k=4)
        )
        if placa not in existentes:
            return placa


def ejecutar_ciclo(parqueo: Estacionamiento, entran: int, salen: int) -> dict:
    """
    Ejecuta un ciclo de simulación:
      1. Avanza el reloj simulado.
      2. Salen `salen` autos elegidos al azar entre los que están dentro.
      3. Entran `entran` autos nuevos con placas generadas.

    Si se piden más movimientos de los posibles, se ajustan y se reportan
    como 'rechazados' en lugar de romper el programa.
    """
    if entran < 0 or salen < 0:
        raise ValueError("La cantidad de autos no puede ser negativa.")

    parqueo.avanzar_reloj(random.randint(MINUTOS_MIN_POR_CICLO, MINUTOS_MAX_POR_CICLO))

    # Salidas primero: liberan espacio para los que llegan
    salidas_reales = min(salen, parqueo.espacios_ocupados)
    placas_salen = random.sample(parqueo.autos_dentro, salidas_reales)
    eventos_salida = [parqueo.registrar_salida(p) for p in placas_salen]

    entradas_reales = min(entran, parqueo.espacios_libres)
    usadas = set(parqueo.historial) | set(parqueo.autos_dentro)
    eventos_entrada = []
    for _ in range(entradas_reales):
        placa = generar_placa(usadas)
        usadas.add(placa)
        eventos_entrada.append(parqueo.registrar_entrada(placa))

    return {
        "entradas": eventos_entrada,
        "salidas": eventos_salida,
        "entradas_rechazadas": entran - entradas_reales,
        "salidas_rechazadas": salen - salidas_reales,
    }


def ciclo_aleatorio(parqueo: Estacionamiento) -> dict:
    """
    Ciclo donde la cantidad de autos que entran y salen es aleatoria.

    Simula la afluencia de un centro comercial: suelen llegar más autos de los
    que se van, así en pocos ciclos se ven los estados "disponible",
    "medio ocupado" y "lleno".
    """
    entran = random.randint(0, MAX_MOVIMIENTOS_ALEATORIOS)
    salen = random.randint(0, min(MAX_MOVIMIENTOS_ALEATORIOS // 2, parqueo.espacios_ocupados))
    return ejecutar_ciclo(parqueo, entran, salen)
