# 🅿️ Sistema de Parqueo Inteligente

Proyecto de **Desarrollo de Software 8** — Universidad Tecnológica de Panamá.

Simulación en Python de un sistema de parqueo inteligente que monitorea la ocupación de los estacionamientos de un centro comercial: registra entradas y salidas, calcula la ocupación y la tarifa, y guarda el historial de cada auto.

## 👥 Integrantes

**Grupo N.º __**

| Nombre | Cédula |
|---|---|
| Jonathan Quinto | |
| _Nombre 2_ | |
| _Nombre 3_ | |
| _Nombre 4_ | |

## ▶️ Cómo ejecutarlo

**Requisitos:** Python 3.8 o superior. No usa librerías externas (solo la librería estándar).

```bash
# 1. Clonar el repositorio
git clone <url-del-repo>
cd parqueo-inteligente

# 2. Ejecutar el menú interactivo
python main.py

# 3. (Opcional) Simulación automática sin preguntas (corre hasta pasar por los 3 estados)
python main.py --demo

# 4. (Opcional) Correr las pruebas unitarias
python -m unittest discover -s tests -t . -v
```

> En Linux/macOS puede que tengas que usar `python3` en lugar de `python`.

## 📋 Menú

| Opción | Acción |
|---|---|
| 1 | Ciclo de simulación: el usuario indica cuántos autos entran y salen |
| 2 | Ciclo de simulación aleatorio |
| 3 | Simular varios ciclos aleatorios seguidos |
| 4 / 5 | Registrar entrada / salida manual de una placa |
| 6 | Ver estado: ocupados, espacios libres, % de ocupación y estado |
| 7 | Ver los autos que están dentro |
| 8 | Ver el historial de un auto por su placa |
| 9 | Ver todos los eventos registrados |
| 10 | Ver el diccionario de historial completo |
| 0 | Salir |

## ✅ Cumplimiento de requisitos

| # | Requisito | Dónde está |
|---|---|---|
| 1 | Manejar espacios ocupados, tarifa, placas | `parqueo/estacionamiento.py` |
| 2 | Constantes (capacidad máxima, tarifa…) y variables (autos entrando/saliendo) | `parqueo/config.py`, `entran` / `salen` en `parqueo/simulador.py` |
| 3 | Calcular porcentaje de ocupación | `Estacionamiento.porcentaje_ocupacion()` |
| 4 | Estado "lleno", "medio ocupado" o "disponible" | `Estacionamiento.estado()` |
| 5 | El usuario o el azar indica cuántos autos entran/salen por ciclo | Opciones 1, 2 y 3 del menú |
| 6 | Mostrar espacios libres | `mostrar_estado()` en `main.py` |
| 7 | Manejo de errores por valores inválidos | `parqueo/validaciones.py` + `try/except` en `main.py` |
| 8 | Placas estacionadas en una lista | `Estacionamiento.autos_dentro` (list) |
| 9 | Mostrar autos dentro en un momento dado | Opción 7 |
| 10 | Cada evento como tupla `(placa, tipo, hora, tarifa)` | `Estacionamiento.eventos` |
| 11 | Diccionario placa → historial de eventos | `Estacionamiento.historial` (dict), opciones 8 y 10 |
| 12 | README con instrucciones, integrantes y grupo | Este archivo |

## ⚙️ Reglas del sistema

- **Capacidad máxima:** 50 espacios.
- **Tarifa:** B/. 1.50 por hora o fracción, con cobro mínimo de B/. 1.00. Se cobra al salir.
- **Estados:**
  - 🟢 `disponible` → menos del 50 % ocupado
  - 🟡 `medio ocupado` → del 50 % al 99 %
  - 🔴 `lleno` → 100 %
- **Ciclo aleatorio:** entran de 0 a 12 autos y salen de 0 a 6 (como en un centro comercial, llegan más de los que se van).
- **Reloj simulado:** inicia a las 08:00 y cada ciclo avanza entre 10 y 60 minutos, así las tarifas tienen sentido.
- **Placas:** formato panameño de 2 letras + 4 dígitos (ej. `AB1234`). Se aceptan minúsculas y guiones (`ab-1234`), el sistema las normaliza.
- En cada ciclo primero **salen** autos (liberan espacio) y luego **entran**. Si se piden más entradas que espacios libres, o más salidas que autos dentro, el exceso se reporta como rechazado sin detener el programa.

Todas estas constantes se pueden cambiar en `parqueo/config.py`.

## 🗂️ Estructura

```
parqueo-inteligente/
├── main.py                  # Menú interactivo y modo demo
├── parqueo/
│   ├── config.py            # Constantes del sistema
│   ├── estacionamiento.py   # Clase Estacionamiento (lista, tuplas, diccionario)
│   ├── simulador.py         # Generación de placas y ciclos de simulación
│   └── validaciones.py      # Validación de entradas del usuario
└── tests/
    └── test_parqueo.py      # Pruebas unitarias (unittest)
```
