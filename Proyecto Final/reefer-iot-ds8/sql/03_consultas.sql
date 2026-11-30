-- =============================================================================
--  03_consultas.sql - Consultas para recuperar históricos (ejemplos listos)
--  Ejecutar con:  sqlite3 data/reefer.db < sql/03_consultas.sql
--  o una por una desde DB Browser for SQLite / la extensión SQLite de VS Code.
--  (También están implementadas en gateway/historico.py)
-- =============================================================================
.headers on
.mode column

-- 1) Últimas 10 lecturas (hora de Panamá)
SELECT datetime(ts_dispositivo / 1000, 'unixepoch', '-5 hours') AS hora,
       temperatura, humedad, co2_ppm, luz_lux, compresor, compuerta_grados, nivel_alarma
FROM lecturas
ORDER BY ts_dispositivo DESC
LIMIT 10;

-- 2) Lecturas en un rango de fechas (hora de Panamá)
SELECT datetime(ts_dispositivo / 1000, 'unixepoch', '-5 hours') AS hora, temperatura, humedad, co2_ppm
FROM lecturas
WHERE ts_dispositivo BETWEEN (strftime('%s', '2026-12-01 08:00:00', '+5 hours') * 1000)
                         AND (strftime('%s', '2026-12-01 12:00:00', '+5 hours') * 1000)
ORDER BY ts_dispositivo;

-- 3) Resumen por hora de las últimas 24 horas
SELECT * FROM v_resumen_horario
WHERE hora_panama >= strftime('%Y-%m-%d %H:00', 'now', '-5 hours', '-24 hours')
ORDER BY hora_panama;

-- 4) Alarmas abiertas en este momento
SELECT * FROM v_alarmas_abiertas;

-- 5) Últimos 20 eventos críticos
SELECT datetime(ts_dispositivo / 1000, 'unixepoch', '-5 hours') AS hora, tipo, codigo, mensaje
FROM eventos
WHERE severidad = 'CRIT'
ORDER BY ts_dispositivo DESC
LIMIT 20;

-- 6) Excursiones de temperatura y su duración total
SELECT * FROM v_excursiones ORDER BY fin_panama DESC;
SELECT device_id, COUNT(*) AS excursiones, SUM(duracion_s) AS segundos_fuera_de_rango
FROM v_excursiones WHERE codigo = 'TEMP_FUERA_RANGO' GROUP BY device_id;

-- 7) Comandos ejecutados, rechazados o sin respuesta + latencia promedio
SELECT * FROM v_comandos ORDER BY id DESC LIMIT 20;
SELECT estado, COUNT(*) AS cantidad, ROUND(AVG(latencia_ms)) AS latencia_prom_ms
FROM comandos GROUP BY estado;

-- 8) Ciclos del compresor (encendidos) por hora
SELECT strftime('%Y-%m-%d %H:00', ts_dispositivo / 1000, 'unixepoch', '-5 hours') AS hora,
       COUNT(*) AS arranques_compresor
FROM eventos WHERE codigo = 'COMPRESOR_ON'
GROUP BY hora ORDER BY hora;

-- 9) Aperturas de puerta y cuánto tiempo estuvo abierta
SELECT datetime(ts_dispositivo / 1000, 'unixepoch', '-5 hours') AS cerrada_a_las,
       json_extract(datos, '$.dur_s') AS segundos_abierta
FROM eventos WHERE codigo = 'PUERTA_CERRADA' ORDER BY ts_dispositivo DESC;

-- 10) Huecos de datos (posibles desconexiones): saltos > 30 s entre lecturas
SELECT datetime(ts_dispositivo / 1000, 'unixepoch', '-5 hours') AS hora,
       (ts_dispositivo - LAG(ts_dispositivo) OVER (ORDER BY ts_dispositivo)) / 1000.0 AS hueco_s
FROM lecturas
WHERE device_id = 'REEFER-PA-001'
ORDER BY hueco_s DESC
LIMIT 10;

-- 11) Mensajes que llegaron tarde gracias a la outbox (store & forward)
SELECT seq, ts_iso,
       ROUND((julianday(recibido_en) - julianday(ts_iso)) * 86400, 1) AS retraso_s
FROM lecturas
WHERE hora_sincronizada = 1
  AND (julianday(recibido_en) - julianday(ts_iso)) * 86400 > 10
ORDER BY retraso_s DESC;
