-- =============================================================================
--  01_schema.sql - Esquema de la base de datos (SQLite)
--  Proyecto Final DS8 - Reefer Monitor (Grupo 4)
-- -----------------------------------------------------------------------------
--  Tablas:
--    dispositivos  -> contenedores registrados y su estado de conexión (LWT)
--    lecturas      -> telemetría de sensores + estado de actuadores, con timestamp
--    eventos       -> alarmas, cambios de actuadores, puerta, sello, arranques
--    comandos      -> comandos enviados al dispositivo y su confirmación (ACK)
--
--  Idempotencia: UNIQUE(device_id, seq). Si la outbox del Pico reenvía un
--  mensaje o el broker lo duplica, el INSERT OR IGNORE no crea duplicados.
--  Timestamps: ts_dispositivo = epoch en ms (hora NTP del Pico W, UTC);
--  recibido_en = hora del gateway (UTC, ISO-8601).
-- =============================================================================

PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;          -- lecturas concurrentes mientras el bridge escribe

CREATE TABLE IF NOT EXISTS dispositivos (
    device_id        TEXT PRIMARY KEY,
    ubicacion        TEXT,
    firmware         TEXT,
    online           INTEGER NOT NULL DEFAULT 0 CHECK (online IN (0, 1)),
    ultimo_cambio    TEXT,                                   -- ISO UTC del último online/offline
    creado_en        TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS lecturas (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id          TEXT    NOT NULL REFERENCES dispositivos(device_id),
    seq                INTEGER NOT NULL,
    ts_dispositivo     INTEGER NOT NULL,                     -- epoch ms UTC
    ts_iso             TEXT    NOT NULL,
    hora_sincronizada  INTEGER NOT NULL DEFAULT 1,           -- 0 = sin NTP (se usó hora del gateway)
    recibido_en        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    temperatura        REAL,                                 -- °C  (DHT22)
    humedad            REAL,                                 -- %HR (DHT22)
    co2_ppm            INTEGER,                              -- ppm (potenciómetro ADC)
    luz_lux            REAL,                                 -- lux (LDR ADC)
    puerta_abierta     INTEGER CHECK (puerta_abierta IN (0, 1)),
    movimiento         INTEGER CHECK (movimiento IN (0, 1)),
    compresor          INTEGER CHECK (compresor IN (0, 1)),  -- relé
    compuerta_grados   INTEGER,                              -- servo
    modo               TEXT CHECK (modo IN ('AUTO', 'MANUAL')),
    perfil             TEXT,
    setpoint           REAL,
    sellado            INTEGER CHECK (sellado IN (0, 1)),
    nivel_alarma       TEXT CHECK (nivel_alarma IN ('OK', 'WARN', 'CRIT')),
    alarmas_activas    TEXT,                                 -- JSON: ["INTRUSION", ...]
    rssi               INTEGER,
    memoria_libre      INTEGER,
    outbox_pendientes  INTEGER,
    UNIQUE (device_id, seq)
);
CREATE INDEX IF NOT EXISTS idx_lecturas_dev_ts ON lecturas (device_id, ts_dispositivo);

CREATE TABLE IF NOT EXISTS eventos (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id          TEXT    NOT NULL REFERENCES dispositivos(device_id),
    seq                INTEGER NOT NULL,
    ts_dispositivo     INTEGER NOT NULL,
    ts_iso             TEXT    NOT NULL,
    hora_sincronizada  INTEGER NOT NULL DEFAULT 1,
    recibido_en        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    tipo               TEXT    NOT NULL,   -- ALARM_ON | ALARM_OFF | ACTUADOR | PUERTA | SELLO | ACK | MOVIMIENTO | SISTEMA
    codigo             TEXT    NOT NULL,   -- ej. INTRUSION, COMPRESOR_ON, PUERTA_ABIERTA
    severidad          TEXT    NOT NULL CHECK (severidad IN ('INFO', 'WARN', 'CRIT')),
    mensaje            TEXT,
    datos              TEXT,               -- JSON con contexto (temp, dur_s, etc.)
    UNIQUE (device_id, seq)
);
CREATE INDEX IF NOT EXISTS idx_eventos_dev_ts ON eventos (device_id, ts_dispositivo);
CREATE INDEX IF NOT EXISTS idx_eventos_codigo ON eventos (codigo, tipo);

CREATE TABLE IF NOT EXISTS comandos (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    cmd_id          TEXT UNIQUE,                          -- id de correlación (NULL si vino sin id)
    device_id       TEXT NOT NULL,
    origen          TEXT NOT NULL DEFAULT 'externo',      -- adafruit | thingspeak | cli | externo
    comando         TEXT,                                 -- nombre canónico (comp, vent, ...)
    texto_original  TEXT NOT NULL,                        -- tal como se envió
    estado          TEXT NOT NULL DEFAULT 'ENVIADO'
                    CHECK (estado IN ('ENVIADO', 'EJECUTADO', 'RECHAZADO', 'SIN_RESPUESTA')),
    respuesta       TEXT,                                 -- mensaje del ACK
    enviado_en      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    confirmado_en   TEXT,
    latencia_ms     INTEGER                               -- envío -> ACK
);
CREATE INDEX IF NOT EXISTS idx_comandos_dev ON comandos (device_id, enviado_en);
