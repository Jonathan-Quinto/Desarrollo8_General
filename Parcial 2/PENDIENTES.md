# Pendientes – Parcial 2 (Invernadero Inteligente)

## Realizados
- `wokwi/main.py` – código MicroPython del ESP32: sensores, control automático por umbrales, MQTT bidireccional y envío a Supabase.
- `wokwi/diagram.json` – circuito completo en Wokwi (DHT22, potenciómetro, fotoresistor, relé, LEDs, servo, buzzer).
- `dashboard/index.html` – dashboard web: datos en tiempo real, gráfica, control remoto, umbrales e histórico.
- `nube/supabase.sql` – tabla `lecturas`, políticas y consulta de procesamiento.
- `README.md` – arquitectura, conexiones, tópicos y cómo ejecutarlo.
- Tarjeta de *Alertas* en el dashboard (23/11/2026): temperatura crítica/alta, suelo seco, poca luz y error del DHT22, según los umbrales actuales.

## Faltantes
1. **Wokwi:** crear el proyecto (ESP32 → MicroPython), pegar `main.py` y `diagram.json`, darle Play y comprobar que salga `WiFi OK` y `MQTT OK`. Guardar y copiar el link.
2. **Supabase:** crear proyecto gratis, ejecutar `nube/supabase.sql`, copiar *Project URL* y *anon key* y ponerlas en `SUPABASE_URL` / `SUPABASE_KEY` de `main.py` y en *Configuración* del dashboard. Verificar `Supabase: 201` en la consola y que el histórico se vea.
3. **Dashboard:** abrir `index.html`, probar que llegan los datos y que los botones mueven LEDs/servo en Wokwi. (Opcional: publicarlo en GitHub Pages).
4. **Evidencias:** capturas de Wokwi, dashboard, tabla en Supabase y consulta por hora; video corto de la demo.
5. **README:** poner el link de Wokwi y (si aplica) el de GitHub Pages al inicio.
6. ~~Tarjeta de Alertas~~ ✅ hecho.
