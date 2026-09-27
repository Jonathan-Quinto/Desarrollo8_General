"""
Validación de datos ingresados por el usuario (requisito 7).
"""

from __future__ import annotations

import re

from parqueo.config import PATRON_PLACA


class EntradaInvalidaError(ValueError):
    """Se lanza cuando el usuario ingresa un valor que no es válido."""


def validar_entero_no_negativo(texto: str, nombre_campo: str = "valor") -> int:
    """Convierte `texto` a entero >= 0 o lanza EntradaInvalidaError."""
    texto = texto.strip()
    if texto == "":
        raise EntradaInvalidaError(f"El {nombre_campo} no puede estar vacío.")
    try:
        numero = int(texto)
    except ValueError:
        raise EntradaInvalidaError(
            f"'{texto}' no es un número entero válido para {nombre_campo}."
        ) from None
    if numero < 0:
        raise EntradaInvalidaError(f"El {nombre_campo} no puede ser negativo.")
    return numero


def validar_placa(texto: str) -> str:
    """Normaliza la placa (mayúsculas, sin espacios/guiones) y valida su formato."""
    placa = texto.strip().upper().replace("-", "").replace(" ", "")
    if not re.fullmatch(PATRON_PLACA, placa):
        raise EntradaInvalidaError(
            f"Placa '{texto}' inválida. Formato esperado: 2 letras + 4 dígitos (ej. AB1234)."
        )
    return placa
