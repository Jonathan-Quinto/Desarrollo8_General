"""
Pruebas unitarias. Ejecutar desde la raíz del proyecto:
    python -m unittest discover -s tests -v
"""

import unittest
from datetime import datetime, timedelta

from parqueo.estacionamiento import Estacionamiento
from parqueo.simulador import ejecutar_ciclo, generar_placa
from parqueo.validaciones import (
    EntradaInvalidaError,
    validar_entero_no_negativo,
    validar_placa,
)

INICIO = datetime(2026, 1, 1, 8, 0)


class TestValidaciones(unittest.TestCase):
    def test_entero_valido(self):
        self.assertEqual(validar_entero_no_negativo(" 5 "), 5)

    def test_entero_invalido(self):
        for malo in ["", "abc", "-3", "2.5"]:
            with self.assertRaises(EntradaInvalidaError):
                validar_entero_no_negativo(malo)

    def test_placa_se_normaliza(self):
        self.assertEqual(validar_placa(" ab-1234 "), "AB1234")

    def test_placa_invalida(self):
        for mala in ["123456", "ABC123", "A1234", ""]:
            with self.assertRaises(EntradaInvalidaError):
                validar_placa(mala)


class TestEstacionamiento(unittest.TestCase):
    def setUp(self):
        self.p = Estacionamiento(capacidad=4, hora_inicio=INICIO)

    def test_estados(self):
        self.assertEqual(self.p.estado(), "disponible")
        self.p.registrar_entrada("AA0001")
        self.p.registrar_entrada("AA0002")
        self.assertEqual(self.p.porcentaje_ocupacion(), 50.0)
        self.assertEqual(self.p.estado(), "medio ocupado")
        self.p.registrar_entrada("AA0003")
        self.p.registrar_entrada("AA0004")
        self.assertEqual(self.p.estado(), "lleno")
        self.assertEqual(self.p.espacios_libres, 0)

    def test_no_entra_si_esta_lleno(self):
        for i in range(4):
            self.p.registrar_entrada(f"AA000{i}")
        with self.assertRaises(EntradaInvalidaError):
            self.p.registrar_entrada("ZZ9999")

    def test_no_duplica_placa(self):
        self.p.registrar_entrada("AB1234")
        with self.assertRaises(EntradaInvalidaError):
            self.p.registrar_entrada("AB1234")

    def test_salida_de_auto_inexistente(self):
        with self.assertRaises(EntradaInvalidaError):
            self.p.registrar_salida("AB1234")

    def test_eventos_son_tuplas_y_historial(self):
        self.p.registrar_entrada("AB1234")
        self.p.avanzar_reloj(90)
        self.p.registrar_salida("AB1234")
        self.assertTrue(all(isinstance(e, tuple) for e in self.p.eventos))
        historial = self.p.historial_de("AB1234")
        self.assertEqual([e[1] for e in historial], ["ENTRADA", "SALIDA"])
        self.assertEqual(historial[1][2], INICIO + timedelta(minutes=90))

    def test_tarifa_por_hora_o_fraccion(self):
        calc = Estacionamiento.calcular_tarifa
        self.assertEqual(calc(INICIO, INICIO + timedelta(minutes=10)), 1.50)
        self.assertEqual(calc(INICIO, INICIO + timedelta(minutes=61)), 3.00)
        self.assertEqual(calc(INICIO, INICIO), 1.00)  # tarifa mínima

    def test_recaudacion(self):
        self.p.registrar_entrada("AB1234")
        self.p.avanzar_reloj(120)
        self.p.registrar_salida("AB1234")
        self.assertEqual(self.p.total_recaudado, 3.00)


class TestSimulador(unittest.TestCase):
    def test_placa_generada_valida(self):
        placa = generar_placa()
        self.assertEqual(validar_placa(placa), placa)

    def test_ciclo_respeta_capacidad(self):
        p = Estacionamiento(capacidad=5, hora_inicio=INICIO)
        r = ejecutar_ciclo(p, entran=8, salen=3)
        self.assertEqual(p.espacios_ocupados, 5)
        self.assertEqual(r["entradas_rechazadas"], 3)
        self.assertEqual(r["salidas_rechazadas"], 3)

    def test_ciclo_negativo(self):
        p = Estacionamiento(capacidad=5, hora_inicio=INICIO)
        with self.assertRaises(ValueError):
            ejecutar_ciclo(p, -1, 0)


if __name__ == "__main__":
    unittest.main()
