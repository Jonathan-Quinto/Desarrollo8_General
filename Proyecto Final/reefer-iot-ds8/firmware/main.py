# =============================================================================
#  main.py - Punto de entrada (MicroPython lo ejecuta automáticamente al iniciar)
#  Proyecto Final DS8 (UTP) - "Reefer Monitor" - Grupo 4
#  Toda la lógica vive en app.py y sus módulos; aquí solo se arranca.
# =============================================================================
from app import ReeferApp

app = ReeferApp()
app.run()
