"""
Lógica principal del estacionamiento.

Estructuras de datos usadas:
  - autos_dentro  -> list  : placas de los autos estacionados ahora (req. 8 y 9)
  - hora_entrada  -> dict  : placa -> datetime de entrada (para cobrar al salir)
  - eventos       -> list  : cada evento es una TUPLA (placa, tipo, hora, tarifa) (req. 10)
  - historial     -> dict  : placa -> lista de tuplas de eventos de ese auto (req. 11)
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta

from parqueo.config import (
    CAPACIDAD_MAXIMA,
    ENTRADA,
    SALIDA,
    TARIFA_MINIMA,
    TARIFA_POR_HORA,
    UMBRAL_LLENO,
    UMBRAL_MEDIO_OCUPADO,
)
from parqueo.validaciones import EntradaInvalidaError, validar_placa


class Estacionamiento:
    def __init__(self, capacidad: int = CAPACIDAD_MAXIMA, hora_inicio: datetime | None = None):
        if capacidad <= 0:
            raise ValueError("La capacidad debe ser mayor que cero.")
        self.capacidad = capacidad
        self.autos_dentro: list[str] = []
        self.hora_entrada: dict[str, datetime] = {}
        self.eventos: list[tuple[str, str, datetime, float]] = []
        self.historial: dict[str, list[tuple[str, str, datetime, float]]] = {}
        self.reloj: datetime = hora_inicio or datetime.now().replace(second=0, microsecond=0)
        self.total_recaudado: float = 0.0

    # ------------------------------------------------------------------ #
    # Cálculos de ocupación (req. 3, 4 y 6)
    # ------------------------------------------------------------------ #
    @property
    def espacios_ocupados(self) -> int:
        return len(self.autos_dentro)

    @property
    def espacios_libres(self) -> int:
        return self.capacidad - self.espacios_ocupados

    def porcentaje_ocupacion(self) -> float:
        return round(self.espacios_ocupados / self.capacidad * 100, 2)

    def estado(self) -> str:
        """Devuelve 'lleno', 'medio ocupado' o 'disponible'."""
        porcentaje = self.porcentaje_ocupacion()
        if porcentaje >= UMBRAL_LLENO:
            return "lleno"
        if porcentaje >= UMBRAL_MEDIO_OCUPADO:
            return "medio ocupado"
        return "disponible"

    # ------------------------------------------------------------------ #
    # Tarifa
    # ------------------------------------------------------------------ #
    @staticmethod
    def calcular_tarifa(entrada: datetime, salida: datetime) -> float:
        """Cobra TARIFA_POR_HORA por hora o fracción, con un mínimo de TARIFA_MINIMA."""
        minutos = max(0, (salida - entrada).total_seconds() / 60)
        horas = math.ceil(minutos / 60) if minutos > 0 else 0
        return round(max(TARIFA_MINIMA, horas * TARIFA_POR_HORA), 2)

    # ------------------------------------------------------------------ #
    # Movimientos
    # ------------------------------------------------------------------ #
    def avanzar_reloj(self, minutos: int) -> None:
        if minutos < 0:
            raise ValueError("No se puede retroceder el reloj.")
        self.reloj += timedelta(minutes=minutos)

    def _registrar_evento(self, placa: str, tipo: str, tarifa: float) -> tuple:
        evento = (placa, tipo, self.reloj, tarifa)
        self.eventos.append(evento)
        self.historial.setdefault(placa, []).append(evento)
        return evento

    def registrar_entrada(self, placa: str) -> tuple:
        placa = validar_placa(placa)
        if self.espacios_libres == 0:
            raise EntradaInvalidaError("El parqueo está lleno. No se puede registrar la entrada.")
        if placa in self.autos_dentro:
            raise EntradaInvalidaError(f"El auto {placa} ya se encuentra dentro del parqueo.")
        self.autos_dentro.append(placa)
        self.hora_entrada[placa] = self.reloj
        return self._registrar_evento(placa, ENTRADA, 0.0)

    def registrar_salida(self, placa: str) -> tuple:
        placa = validar_placa(placa)
        if placa not in self.autos_dentro:
            raise EntradaInvalidaError(f"El auto {placa} no está dentro del parqueo.")
        tarifa = self.calcular_tarifa(self.hora_entrada.pop(placa), self.reloj)
        self.autos_dentro.remove(placa)
        self.total_recaudado = round(self.total_recaudado + tarifa, 2)
        return self._registrar_evento(placa, SALIDA, tarifa)

    # ------------------------------------------------------------------ #
    # Consultas
    # ------------------------------------------------------------------ #
    def historial_de(self, placa: str) -> list[tuple]:
        placa = validar_placa(placa)
        return list(self.historial.get(placa, []))

    def resumen(self) -> dict:
        return {
            "capacidad": self.capacidad,
            "ocupados": self.espacios_ocupados,
            "libres": self.espacios_libres,
            "porcentaje": self.porcentaje_ocupacion(),
            "estado": self.estado(),
            "recaudado": self.total_recaudado,
            "hora": self.reloj,
        }
