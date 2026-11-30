-- =============================================================================
--  02_vistas.sql - Vistas para consultas históricas frecuentes
--  (Las horas se muestran en hora de Panamá = UTC-5)
-- =============================================================================

-- Última lectura de cada contenedor
DROP VIEW IF EXISTS v_ultima_lectura;
CREATE VIEW v_ultima_lectura AS
SELECT l.*,
       datetime(l.ts_dispositivo / 1000, 'unixepoch', '-5 hours') AS hora_panama
FROM lecturas l
JOIN (SELECT device_id, MAX(ts_dispositivo) AS ts FROM lecturas GROUP BY device_id) u
  ON u.device_id = l.device_id AND u.ts = l.ts_dispositivo;

-- Resumen por hora: promedios, extremos y % de tiempo con compresor encendido
DROP VIEW IF EXISTS v_resumen_horario;
CREATE VIEW v_resumen_horario AS
SELECT device_id,
       strftime('%Y-%m-%d %H:00', ts_dispositivo / 1000, 'unixepoch', '-5 hours') AS hora_panama,
       COUNT(*)                          AS muestras,
       ROUND(AVG(temperatura), 2)        AS temp_prom,
       ROUND(MIN(temperatura), 1)        AS temp_min,
       ROUND(MAX(temperatura), 1)        AS temp_max,
       ROUND(AVG(humedad), 1)            AS hum_prom,
       ROUND(AVG(co2_ppm), 0)            AS co2_prom,
       ROUND(100.0 * AVG(compresor), 1)  AS pct_compresor_on,
       SUM(CASE WHEN nivel_alarma = 'CRIT' THEN 1 ELSE 0 END) AS muestras_criticas
FROM lecturas
GROUP BY device_id, hora_panama;

-- Alarmas actualmente abiertas (tienen ALARM_ON sin un ALARM_OFF posterior)
DROP VIEW IF EXISTS v_alarmas_abiertas;
CREATE VIEW v_alarmas_abiertas AS
SELECT e.device_id, e.codigo, e.severidad, e.mensaje,
       datetime(e.ts_dispositivo / 1000, 'unixepoch', '-5 hours') AS desde_panama,
       ROUND((strftime('%s', 'now') * 1000 - e.ts_dispositivo) / 60000.0, 1) AS minutos_abierta
FROM eventos e
WHERE e.tipo = 'ALARM_ON'
  AND NOT EXISTS (SELECT 1 FROM eventos f
                  WHERE f.device_id = e.device_id AND f.codigo = e.codigo
                    AND f.tipo = 'ALARM_OFF' AND f.ts_dispositivo >= e.ts_dispositivo)
  AND e.ts_dispositivo = (SELECT MAX(g.ts_dispositivo) FROM eventos g
                          WHERE g.device_id = e.device_id AND g.codigo = e.codigo AND g.tipo = 'ALARM_ON');

-- Excursiones de temperatura cerradas (clave en cadena de frío: cuánto duró)
DROP VIEW IF EXISTS v_excursiones;
CREATE VIEW v_excursiones AS
SELECT device_id,
       datetime((ts_dispositivo / 1000) - CAST(json_extract(datos, '$.dur_s') AS INTEGER),
                'unixepoch', '-5 hours')                     AS inicio_panama,
       datetime(ts_dispositivo / 1000, 'unixepoch', '-5 hours') AS fin_panama,
       json_extract(datos, '$.dur_s')                         AS duracion_s,
       codigo
FROM eventos
WHERE tipo = 'ALARM_OFF' AND codigo IN ('TEMP_FUERA_RANGO', 'EXCURSION_TEMP');

-- Bitácora de comandos con su resultado
DROP VIEW IF EXISTS v_comandos;
CREATE VIEW v_comandos AS
SELECT id, device_id, origen, texto_original, comando, estado, respuesta, latencia_ms,
       datetime(substr(enviado_en, 1, 19), '-5 hours') AS enviado_panama
FROM comandos;

-- Conteo de eventos por código y severidad
DROP VIEW IF EXISTS v_estadistica_eventos;
CREATE VIEW v_estadistica_eventos AS
SELECT device_id, tipo, codigo, severidad, COUNT(*) AS veces,
       datetime(MAX(ts_dispositivo) / 1000, 'unixepoch', '-5 hours') AS ultima_vez_panama
FROM eventos
GROUP BY device_id, tipo, codigo, severidad;
