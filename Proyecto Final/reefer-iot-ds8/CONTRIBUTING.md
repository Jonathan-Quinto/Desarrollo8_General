# Cómo trabajamos en equipo (Grupo 4)

Repositorio: https://github.com/Jonathan-Quinto/Desarrollo8_General
Carpeta del proyecto: `Proyecto Final/reefer-iot-ds8/`

## 1. Primera vez
```powershell
git clone https://github.com/Jonathan-Quinto/Desarrollo8_General.git
cd "Desarrollo8_General\Proyecto Final\reefer-iot-ds8"
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # pide las claves de Adafruit IO por WhatsApp, NUNCA las subas
pytest -q                   # deben pasar todas las pruebas
```

## 2. Flujo diario
1. Actualiza main: `git checkout main` y luego `git pull`.
2. Crea tu rama: `git checkout -b <tu-nombre>/<tarea>`, por ejemplo `isaac/consultas-sql`.
3. Trabaja **solo en tu parte** (ver la tabla de abajo) y corre `pytest -q` antes de subir.
4. Guarda y sube tu rama: `git add .`, luego `git commit -m "descripción corta"` y `git push -u origin <tu-rama>`.
5. Abre un **Pull Request** hacia `main` en GitHub. Otro integrante lo revisa y lo aprueba.
6. Nadie hace push directo a `main`.

## 3. Reparto sugerido
| Integrante | Rama base | Archivos principales | Pendiente |
|---|---|---|---|
| Jonathan Quinto | `jonathan/...` | `firmware/` | Montar en Wokwi, probar y exportar el zip |
| Isaac Vega | `isaac/...` | `gateway/db.py`, `sql/` | Revisar consultas y explicar el modelo de datos |
| Eliecer Gonzalez | `eliecer/...` | `gateway/cloud/`, `docs/CONFIG_NUBE.md` | Cuenta y dashboard de Adafruit IO |
| Brayan Rios | `brayan/...` | `docs/`, `docs/capturas/` | Capturas, revisar documentación y ensayar la guía |

Todos: leer `docs/GUIA_SUSTENTACION.md`. La sustentación vale el 50 % y cualquiera puede recibir preguntas de cualquier módulo.

## 4. Reglas
- No subir `.env`, `data/`, `*.db` ni `.venv/` (ya están en `.gitignore`).
- Si cambias `firmware/config.py` (tópicos MQTT, pines), avísale al grupo: afecta al gateway y a Wokwi.
- Mensajes de commit en español y en presente: "Agrega consulta de excursiones".
