Contexto: el Proyecto Final de Desarrollo de Software VIII (UTP, Grupo 4) ya está desarrollado y colocado en:
C:\Users\jonat\projects\desarrollo-software-8\Proyecto Final\reefer-iot-ds8\

Es un sistema IoT "Reefer Monitor" (contenedores refrigerados):
- firmware/ en MicroPython para Raspberry Pi Pico W (se simula en Wokwi)
- gateway/ en Python: bridge MQTT (HiveMQ) -> SQLite -> Adafruit IO/ThingSpeak
- sql/, tools/, tests/, docs/
Lee README.md, docs/ARQUITECTURA.md y CONTRIBUTING.md antes de tocar nada. NO cambies la arquitectura ni reescribas módulos: tu trabajo es verificarlo y dejarlo en el repositorio listo para que mis compañeros trabajen.

Tareas, en orden:

1. Entorno (dentro de reefer-iot-ds8):
   - crea un venv (.venv) e instala requirements.txt
   - corre `pytest -q`; deben pasar 49 pruebas
   - si algo falla, explícame la causa antes de corregirlo

2. Prueba real contra el broker público:
   - copia .env.example a .env con CLOUD_PROVIDER=none (todavía no hay claves de Adafruit)
   - terminal 1: python gateway/bridge.py
   - terminal 2: python tools/simulador_dispositivo.py --intervalo 2 (déjalo ~30 s)
   - envía comandos:
     python gateway/enviar_comando.py --dev REEFER-PA-001-SIM "comp on"
     y también "profile FARMA" y "vent 45"; todos deben responder ACK EJECUTADO
   - muéstrame historico.py stats, comandos y eventos -n 10; luego detén los procesos

3. Repositorio (el repo es C:\Users\jonat\projects\desarrollo-software-8, remoto
   https://github.com/Jonathan-Quinto/Desarrollo8_General, rama main):
   - corre `git status` y `git fetch`. Puede haber cambios viejos sin commit en OTRAS carpetas:
     NO los incluyas, no los descartes y no los toques
   - `git pull --rebase` en main. Si hay conflicto, detente y pregúntame
   - haz commit SOLO de la carpeta "Proyecto Final/" con el mensaje:
     "Proyecto Final DS8: Reefer Monitor (firmware Pico W, gateway, SQLite, nube, docs)"
   - verifica antes del commit que .env, data/, *.db y .venv NO estén incluidos
   - TIENES MI AUTORIZACIÓN para hacer `git push origin main` de ese commit
     (es para que el grupo empiece ya). Si el push falla por permisos o porque se requiere un PR, dime qué pasó
   - crea y sube las ramas de trabajo desde ese commit, una por integrante:
     jonathan/wokwi, isaac/base-datos, eliecer/nube, brayan/documentacion
   - si tengo `gh` instalado y autenticado:
     a) revisa los colaboradores del repo (gh api repos/Jonathan-Quinto/Desarrollo8_General/collaborators)
        y dime quiénes faltan; NO invites a nadie sin preguntarme sus usuarios de GitHub
     b) crea 4 issues, uno por integrante, con sus tareas pendientes según la tabla de CONTRIBUTING.md,
        con la etiqueta "proyecto-final"

4. Actualiza el CLAUDE.md de la raíz (C:\Users\jonat\projects\desarrollo-software-8\CLAUDE.md): agrega
   la carpeta "Proyecto Final/" a la lista de carpetas y una línea de estado con la fecha de hoy.
   No borres nada de lo que ya tiene.

5. Al final dame un resumen corto con:
   - qué funcionó y qué falló
   - el link del repo y de las ramas
   - el mensaje para el grupo de WhatsApp: cómo clonar, en qué rama trabaja cada uno
     y que lean CONTRIBUTING.md y docs/GUIA_SUSTENTACION.md
   - mis pendientes: Wokwi, cuenta y dashboard de Adafruit IO, capturas, zip de Wokwi

Reglas: responde en español, corto y directo; estamos en Windows + PowerShell; no borres archivos
y no hagas otro push distinto a los autorizados arriba sin preguntarme.
