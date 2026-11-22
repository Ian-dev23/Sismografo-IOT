-- 02_esquema.sql
-- Tablas del sismógrafo (Tabla 4 del Entregable 1, adaptadas a PostgreSQL).
-- Se ejecuta como sismo_owner. Es idempotente: se puede volver a correr.
--
-- Columnas agregadas respecto de la Tabla 4 del v4 (todas con motivo):
--   lecturas.recibido_en          hora de llegada al servidor (si el equipo aún no tiene hora NTP)
--   eventos.sesion, t_ms_ref      el contador de eventos del ESP32 vuelve a 0 al reiniciar;
--                                 "sesion" distingue un arranque de otro y evita duplicados QoS 1
--   eventos.descartado            los golpes descartados se guardan para el ranking y el historial
--   eventos.respuesta_s           tiempo que tardó en confirmarse la alarma
--   mensajes_evento.dispositivo_id/sesion/t_ms   necesarios para la política RLS y para no duplicar
--   estado_dispositivo.pendientes/parametros     el v4 los publica en el mensaje de estado
--   comandos.usuario, publicado_en, respuesta    trazabilidad y seguimiento del ack

CREATE SCHEMA IF NOT EXISTS sismo AUTHORIZATION sismo_owner;
SET search_path = sismo;

CREATE TABLE IF NOT EXISTS dispositivos (
    id         text PRIMARY KEY,
    nombre     text NOT NULL,
    ubicacion  text,
    activo     boolean NOT NULL DEFAULT true,
    creado_en  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS usuarios (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usuario     text NOT NULL UNIQUE CHECK (usuario ~ '^[a-z0-9_.-]{3,32}$'),
    hash_clave  text NOT NULL,
    rol         text NOT NULL CHECK (rol IN ('administrador', 'observador')),
    activo      boolean NOT NULL DEFAULT true,
    creado_en   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS lecturas (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dispositivo_id text NOT NULL REFERENCES dispositivos (id),
    ts             timestamptz NOT NULL,
    recibido_en    timestamptz NOT NULL DEFAULT now(),
    t_ms           bigint,
    pico_g         double precision NOT NULL CHECK (pico_g >= 0),
    rms_g          double precision NOT NULL CHECK (rms_g >= 0),
    estado         text NOT NULL CHECK (estado IN
                       ('REPOSO', 'VERIFICANDO', 'LEVE', 'MODERADO', 'FUERTE', 'CONFIRMADA', 'ENFRIAMIENTO')),
    modo           text NOT NULL CHECK (modo IN ('normal', 'noche'))
);
CREATE INDEX IF NOT EXISTS lecturas_disp_ts ON lecturas (dispositivo_id, ts DESC);

CREATE TABLE IF NOT EXISTS eventos (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dispositivo_id  text NOT NULL REFERENCES dispositivos (id),
    sesion          bigint NOT NULL DEFAULT 0,
    evento_num      integer,
    t_ms_ref        bigint,
    descartado      boolean NOT NULL DEFAULT false,
    inicio          timestamptz NOT NULL,
    fin             timestamptz,
    duracion_s      double precision CHECK (duracion_s >= 0),
    nivel           text NOT NULL CHECK (nivel IN ('LEVE', 'MODERADO', 'FUERTE')),
    pico_max_g      double precision NOT NULL CHECK (pico_max_g >= 0),
    rms_max_g       double precision NOT NULL CHECK (rms_max_g >= 0),
    modo            text NOT NULL CHECK (modo IN ('normal', 'noche')),
    sonora          boolean NOT NULL DEFAULT false,
    escalado        boolean NOT NULL DEFAULT false,
    confirmado_por  text,
    confirmado_en   timestamptz,
    respuesta_s     double precision,
    CHECK (descartado OR evento_num IS NOT NULL),
    CHECK (NOT descartado OR t_ms_ref IS NOT NULL)
);
-- Un evento real se identifica por (equipo, arranque, número); un descartado, por (equipo, arranque, t_ms).
CREATE UNIQUE INDEX IF NOT EXISTS eventos_real_unico
    ON eventos (dispositivo_id, sesion, evento_num) WHERE NOT descartado;
CREATE UNIQUE INDEX IF NOT EXISTS eventos_descartado_unico
    ON eventos (dispositivo_id, sesion, t_ms_ref) WHERE descartado;
CREATE INDEX IF NOT EXISTS eventos_inicio ON eventos (dispositivo_id, inicio DESC);
CREATE INDEX IF NOT EXISTS eventos_pico ON eventos (pico_max_g DESC) WHERE NOT descartado;

-- Bitácora de cada mensaje recibido. Nadie tiene permiso de UPDATE ni DELETE sobre ella.
CREATE TABLE IF NOT EXISTS mensajes_evento (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    evento_id       bigint NOT NULL REFERENCES eventos (id),
    dispositivo_id  text NOT NULL REFERENCES dispositivos (id),
    sesion          bigint NOT NULL DEFAULT 0,
    t_ms            bigint NOT NULL,
    tipo            text NOT NULL CHECK (tipo IN
                        ('inicio', 'cambio_nivel', 'confirmacion', 'escalamiento', 'fin', 'descartado')),
    ts              timestamptz NOT NULL,
    json            jsonb NOT NULL,
    UNIQUE (dispositivo_id, sesion, t_ms, tipo)
);
CREATE INDEX IF NOT EXISTS mensajes_evento_evento ON mensajes_evento (evento_id, ts);

CREATE TABLE IF NOT EXISTS estado_dispositivo (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dispositivo_id  text NOT NULL REFERENCES dispositivos (id),
    ts              timestamptz NOT NULL,
    recibido_en     timestamptz NOT NULL DEFAULT now(),
    online          boolean NOT NULL,
    uptime_s        bigint,
    mem_libre       bigint,
    rssi_dbm        integer,
    errores_sensor  integer,
    pendientes      integer,
    parametros      jsonb
);
CREATE INDEX IF NOT EXISTS estado_disp_ts ON estado_dispositivo (dispositivo_id, ts DESC);

-- Parámetros DESEADOS (los que el administrador pidió). Los vigentes según el equipo
-- llegan en estado_dispositivo.parametros y en el ack de cada comando.
CREATE TABLE IF NOT EXISTS configuracion (
    dispositivo_id   text PRIMARY KEY REFERENCES dispositivos (id),
    umbral_leve      double precision NOT NULL,
    umbral_moderado  double precision NOT NULL,
    umbral_fuerte    double precision NOT NULL,
    duracion_min_s   double precision NOT NULL CHECK (duracion_min_s BETWEEN 0.5 AND 30),
    enfriamiento_s   double precision NOT NULL CHECK (enfriamiento_s BETWEEN 0 AND 600),
    escalamiento_s   double precision NOT NULL CHECK (escalamiento_s BETWEEN 1 AND 600),
    modo             text NOT NULL CHECK (modo IN ('normal', 'noche')),
    armado           boolean NOT NULL,
    actualizado_en   timestamptz NOT NULL DEFAULT now(),
    actualizado_por  text,
    CHECK (umbral_leve > 0 AND umbral_leve < umbral_moderado AND umbral_moderado < umbral_fuerte
           AND umbral_fuerte <= 2)
);

CREATE TABLE IF NOT EXISTS comandos (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dispositivo_id  text NOT NULL REFERENCES dispositivos (id),
    usuario_id      bigint NOT NULL REFERENCES usuarios (id),
    usuario         text NOT NULL,
    cmd             text NOT NULL CHECK (cmd IN
                        ('config', 'modo', 'calibrar', 'confirmar', 'silenciar', 'armar', 'desarmar')),
    payload         jsonb NOT NULL DEFAULT '{}'::jsonb,
    ts_envio        timestamptz NOT NULL DEFAULT now(),
    publicado_en    timestamptz,
    ack             boolean NOT NULL DEFAULT false,
    ts_ack          timestamptz,
    respuesta       jsonb
);
CREATE INDEX IF NOT EXISTS comandos_pendientes ON comandos (dispositivo_id, ts_envio DESC);
