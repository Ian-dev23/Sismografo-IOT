-- 01_roles.sql
-- Crea los cinco roles de la aplicación. Se ejecuta UNA vez como superusuario
-- (lo hace instalar.py). Las claves NO están aquí: instalar.py las asigna
-- desde el archivo .env, que no se sube al repositorio.
--
-- Ningún rol es superusuario, ni puede crear bases o roles, ni tiene BYPASSRLS.
-- La aplicación nunca se conecta como sismo_owner: ese rol es solo para las
-- migraciones (crear tablas, permisos y políticas).

DO $$
DECLARE
    r text;
BEGIN
    FOREACH r IN ARRAY ARRAY[
        'sismo_owner',      -- dueño de las tablas (solo migraciones)
        'sismo_ingesta',    -- servicio Python suscrito al broker
        'sismo_web_obs',    -- Flask, sesión de observador
        'sismo_web_admin',  -- Flask, sesión de administrador
        'sismo_auth'        -- Flask, solo la función de login
    ] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format('CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS', r);
        ELSE
            EXECUTE format('ALTER ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS', r);
        END IF;
        EXECUTE format('ALTER ROLE %I SET search_path = sismo', r);
    END LOOP;
END
$$;
