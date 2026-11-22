-- 03_permisos_rls.sql
-- Permisos (GRANT) y seguridad a nivel de fila (RLS). Se ejecuta como sismo_owner.
-- Es idempotente: se puede volver a correr.
--
-- Dos capas, como indica la documentación de PostgreSQL: GRANT decide a qué tablas y
-- columnas puede entrar cada rol; la RLS decide qué FILAS puede ver o escribir.
-- Con FORCE ROW LEVEL SECURITY la RLS aplica también al dueño de la tabla, y sin
-- política no se ve ni se escribe ninguna fila (denegar por defecto).

SET search_path = sismo;

-- ---------------------------------------------------------------- base y esquema
DO $$
BEGIN
    EXECUTE format('REVOKE ALL ON DATABASE %I FROM PUBLIC', current_database());
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO sismo_owner, sismo_ingesta, sismo_web_obs, sismo_web_admin, sismo_auth',
                   current_database());
END
$$;

REVOKE ALL ON SCHEMA sismo FROM PUBLIC;
GRANT USAGE ON SCHEMA sismo TO sismo_ingesta, sismo_web_obs, sismo_web_admin, sismo_auth;
REVOKE ALL ON ALL TABLES IN SCHEMA sismo FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA sismo
    FROM sismo_ingesta, sismo_web_obs, sismo_web_admin, sismo_auth;   -- se vuelve a otorgar abajo

-- ---------------------------------------------------------------- GRANT por rol
-- Servicio de ingesta: escribe lo que llega del equipo y actualiza el cierre de eventos y el ack.
GRANT SELECT ON dispositivos TO sismo_ingesta;
GRANT INSERT ON lecturas TO sismo_ingesta;
GRANT SELECT, INSERT, UPDATE ON eventos TO sismo_ingesta;
GRANT SELECT, INSERT ON mensajes_evento, estado_dispositivo TO sismo_ingesta;
GRANT SELECT ON comandos TO sismo_ingesta;
GRANT UPDATE (publicado_en, ack, ts_ack, respuesta) ON comandos TO sismo_ingesta;

-- Observador: solo lectura de datos de monitoreo. Sin comandos y sin usuarios.
GRANT SELECT ON dispositivos, lecturas, eventos, mensajes_evento, estado_dispositivo, configuracion
    TO sismo_web_obs;

-- Administrador: lo del observador, más comandos y cambio de parámetros deseados.
GRANT SELECT ON dispositivos, lecturas, eventos, mensajes_evento, estado_dispositivo, configuracion
    TO sismo_web_admin;
GRANT SELECT, INSERT ON comandos TO sismo_web_admin;
GRANT UPDATE (umbral_leve, umbral_moderado, umbral_fuerte, duracion_min_s, enfriamiento_s,
              escalamiento_s, modo, armado, actualizado_en, actualizado_por)
    ON configuracion TO sismo_web_admin;

-- Login: solo la tabla de usuarios, y solo este rol.
GRANT SELECT ON usuarios TO sismo_auth;

-- ---------------------------------------------------------------- activar RLS
DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['dispositivos', 'usuarios', 'lecturas', 'eventos', 'mensajes_evento',
                             'estado_dispositivo', 'configuracion', 'comandos'] LOOP
        EXECUTE format('ALTER TABLE sismo.%I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE sismo.%I FORCE ROW LEVEL SECURITY', t);
        -- Mantenimiento: solo para migraciones y para sembrar datos. La aplicación no usa este rol.
        EXECUTE format('DROP POLICY IF EXISTS mantenimiento_owner ON sismo.%I', t);
        EXECUTE format('CREATE POLICY mantenimiento_owner ON sismo.%I FOR ALL TO sismo_owner '
                       'USING (true) WITH CHECK (true)', t);
    END LOOP;
END
$$;

-- ---------------------------------------------------------------- políticas
-- "Dispositivo registrado" = existe en dispositivos y está activo.

-- dispositivos
DROP POLICY IF EXISTS ingesta_sel ON dispositivos;
CREATE POLICY ingesta_sel ON dispositivos FOR SELECT TO sismo_ingesta USING (true);
DROP POLICY IF EXISTS obs_sel ON dispositivos;
CREATE POLICY obs_sel ON dispositivos FOR SELECT TO sismo_web_obs USING (true);
DROP POLICY IF EXISTS admin_sel ON dispositivos;
CREATE POLICY admin_sel ON dispositivos FOR SELECT TO sismo_web_admin USING (true);

-- lecturas
DROP POLICY IF EXISTS ingesta_ins ON lecturas;
CREATE POLICY ingesta_ins ON lecturas FOR INSERT TO sismo_ingesta
    WITH CHECK (EXISTS (SELECT 1 FROM sismo.dispositivos d WHERE d.id = dispositivo_id AND d.activo));
DROP POLICY IF EXISTS obs_sel ON lecturas;
CREATE POLICY obs_sel ON lecturas FOR SELECT TO sismo_web_obs USING (true);
DROP POLICY IF EXISTS admin_sel ON lecturas;
CREATE POLICY admin_sel ON lecturas FOR SELECT TO sismo_web_admin USING (true);

-- eventos
DROP POLICY IF EXISTS ingesta_sel ON eventos;
CREATE POLICY ingesta_sel ON eventos FOR SELECT TO sismo_ingesta
    USING (EXISTS (SELECT 1 FROM sismo.dispositivos d WHERE d.id = dispositivo_id AND d.activo));
DROP POLICY IF EXISTS ingesta_ins ON eventos;
CREATE POLICY ingesta_ins ON eventos FOR INSERT TO sismo_ingesta
    WITH CHECK (EXISTS (SELECT 1 FROM sismo.dispositivos d WHERE d.id = dispositivo_id AND d.activo));
DROP POLICY IF EXISTS ingesta_upd ON eventos;
CREATE POLICY ingesta_upd ON eventos FOR UPDATE TO sismo_ingesta
    USING (EXISTS (SELECT 1 FROM sismo.dispositivos d WHERE d.id = dispositivo_id AND d.activo))
    WITH CHECK (EXISTS (SELECT 1 FROM sismo.dispositivos d WHERE d.id = dispositivo_id AND d.activo));
DROP POLICY IF EXISTS obs_sel ON eventos;
CREATE POLICY obs_sel ON eventos FOR SELECT TO sismo_web_obs USING (true);
DROP POLICY IF EXISTS admin_sel ON eventos;
CREATE POLICY admin_sel ON eventos FOR SELECT TO sismo_web_admin USING (true);

-- mensajes_evento (bitácora: solo se inserta y se lee)
DROP POLICY IF EXISTS ingesta_sel ON mensajes_evento;
CREATE POLICY ingesta_sel ON mensajes_evento FOR SELECT TO sismo_ingesta
    USING (EXISTS (SELECT 1 FROM sismo.dispositivos d WHERE d.id = dispositivo_id AND d.activo));
DROP POLICY IF EXISTS ingesta_ins ON mensajes_evento;
CREATE POLICY ingesta_ins ON mensajes_evento FOR INSERT TO sismo_ingesta
    WITH CHECK (EXISTS (SELECT 1 FROM sismo.dispositivos d WHERE d.id = dispositivo_id AND d.activo));
DROP POLICY IF EXISTS obs_sel ON mensajes_evento;
CREATE POLICY obs_sel ON mensajes_evento FOR SELECT TO sismo_web_obs USING (true);
DROP POLICY IF EXISTS admin_sel ON mensajes_evento;
CREATE POLICY admin_sel ON mensajes_evento FOR SELECT TO sismo_web_admin USING (true);

-- estado_dispositivo
DROP POLICY IF EXISTS ingesta_sel ON estado_dispositivo;
CREATE POLICY ingesta_sel ON estado_dispositivo FOR SELECT TO sismo_ingesta
    USING (EXISTS (SELECT 1 FROM sismo.dispositivos d WHERE d.id = dispositivo_id AND d.activo));
DROP POLICY IF EXISTS ingesta_ins ON estado_dispositivo;
CREATE POLICY ingesta_ins ON estado_dispositivo FOR INSERT TO sismo_ingesta
    WITH CHECK (EXISTS (SELECT 1 FROM sismo.dispositivos d WHERE d.id = dispositivo_id AND d.activo));
DROP POLICY IF EXISTS obs_sel ON estado_dispositivo;
CREATE POLICY obs_sel ON estado_dispositivo FOR SELECT TO sismo_web_obs USING (true);
DROP POLICY IF EXISTS admin_sel ON estado_dispositivo;
CREATE POLICY admin_sel ON estado_dispositivo FOR SELECT TO sismo_web_admin USING (true);

-- configuracion (el observador la ve; solo el administrador puede modificar sus parámetros)
DROP POLICY IF EXISTS obs_sel ON configuracion;
CREATE POLICY obs_sel ON configuracion FOR SELECT TO sismo_web_obs USING (true);
DROP POLICY IF EXISTS admin_sel ON configuracion;
CREATE POLICY admin_sel ON configuracion FOR SELECT TO sismo_web_admin USING (true);
DROP POLICY IF EXISTS admin_upd ON configuracion;
CREATE POLICY admin_upd ON configuracion FOR UPDATE TO sismo_web_admin
    USING (EXISTS (SELECT 1 FROM sismo.dispositivos d WHERE d.id = dispositivo_id AND d.activo))
    WITH CHECK (EXISTS (SELECT 1 FROM sismo.dispositivos d WHERE d.id = dispositivo_id AND d.activo));

-- comandos (el observador no tiene ni GRANT ni política)
DROP POLICY IF EXISTS admin_sel ON comandos;
CREATE POLICY admin_sel ON comandos FOR SELECT TO sismo_web_admin USING (true);
DROP POLICY IF EXISTS admin_ins ON comandos;
CREATE POLICY admin_ins ON comandos FOR INSERT TO sismo_web_admin
    WITH CHECK (EXISTS (SELECT 1 FROM sismo.dispositivos d WHERE d.id = dispositivo_id AND d.activo));
DROP POLICY IF EXISTS ingesta_sel ON comandos;
CREATE POLICY ingesta_sel ON comandos FOR SELECT TO sismo_ingesta
    USING (EXISTS (SELECT 1 FROM sismo.dispositivos d WHERE d.id = dispositivo_id AND d.activo));
DROP POLICY IF EXISTS ingesta_upd ON comandos;
CREATE POLICY ingesta_upd ON comandos FOR UPDATE TO sismo_ingesta
    USING (EXISTS (SELECT 1 FROM sismo.dispositivos d WHERE d.id = dispositivo_id AND d.activo))
    WITH CHECK (EXISTS (SELECT 1 FROM sismo.dispositivos d WHERE d.id = dispositivo_id AND d.activo));

-- usuarios (solo el rol de login, solo cuentas activas)
DROP POLICY IF EXISTS auth_sel ON usuarios;
CREATE POLICY auth_sel ON usuarios FOR SELECT TO sismo_auth USING (activo);
