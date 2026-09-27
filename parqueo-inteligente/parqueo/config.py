"""
Constantes del sistema de parqueo inteligente.

Estos valores NO cambian durante la ejecución del programa (requisito 2).
"""

# Capacidad y tarifas
CAPACIDAD_MAXIMA = 50          # Espacios totales del estacionamiento
TARIFA_POR_HORA = 1.50         # Dólares (B/.) por hora o fracción
TARIFA_MINIMA = 1.00           # Cobro mínimo por visita

# Umbrales para clasificar la ocupación (en porcentaje)
UMBRAL_MEDIO_OCUPADO = 50.0    # Desde 50 % se considera "medio ocupado"
UMBRAL_LLENO = 100.0           # 100 % = "lleno"

# Simulación
MINUTOS_MIN_POR_CICLO = 10     # Cada ciclo avanza el reloj simulado entre
MINUTOS_MAX_POR_CICLO = 60     # 10 y 60 minutos
MAX_MOVIMIENTOS_ALEATORIOS = 12  # Máx. autos que entran por ciclo aleatorio (salen hasta la mitad)
MAX_CICLOS = 100               # Máx. ciclos que se pueden simular de una vez
HORA_APERTURA = "08:00"        # Hora en que inicia la simulación

# Tipos de evento
ENTRADA = "ENTRADA"
SALIDA = "SALIDA"

# Formato de placa (Panamá): 2 letras + 4 dígitos, ej. "AB1234"
PATRON_PLACA = r"^[A-Z]{2}\d{4}$"
