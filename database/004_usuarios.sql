-- Ampliacion del esquema: cuentas de acceso de personal y clientes.
-- Requiere 001_esquema.sql. Ejecutar una sola vez en la base seleccionada.
-- No crea cuentas ni modifica clientes, catalogo, pedidos o existencias.
BEGIN;

CREATE TABLE usuarios (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre VARCHAR(120) NOT NULL,
    email VARCHAR(254) NOT NULL,
    -- La aplicacion generara el hash; nunca insertar la contrasena original.
    password_hash TEXT NOT NULL,
    -- Exigir el rol explicitamente, sin asignar permisos por defecto.
    rol VARCHAR(20) NOT NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    fecha_creacion TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    cliente_id BIGINT,

    CONSTRAINT usuarios_nombre_check
        CHECK (btrim(nombre) <> ''),
    CONSTRAINT usuarios_email_check
        CHECK (email = lower(btrim(email)) AND email <> ''),
    CONSTRAINT usuarios_email_key UNIQUE (email),
    CONSTRAINT usuarios_password_hash_check
        CHECK (btrim(password_hash) <> ''),
    CONSTRAINT usuarios_rol_check
        CHECK (rol IN ('admin', 'operador', 'cliente')),

    -- Varias cuentas de personal pueden tener NULL; cada ficha de cliente
    -- solo puede estar vinculada a una cuenta.
    CONSTRAINT usuarios_cliente_id_key UNIQUE (cliente_id),
    CONSTRAINT usuarios_cliente_id_fkey
        FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE RESTRICT,
    CONSTRAINT usuarios_rol_cliente_check CHECK (
        (rol = 'cliente' AND cliente_id IS NOT NULL)
        OR (rol IN ('admin', 'operador') AND cliente_id IS NULL)
    )
);

COMMENT ON TABLE usuarios IS
    'Cuentas de acceso. Los clientes comerciales pueden existir sin cuenta.';
COMMENT ON COLUMN usuarios.password_hash IS
    'Hash generado por la aplicacion. No guardar contrasenas originales ni devolverlo en la API.';
COMMENT ON COLUMN usuarios.email IS
    'Identificador de acceso unico y normalizado; validar formato de correo en la aplicacion.';
COMMENT ON COLUMN usuarios.cliente_id IS
    'Obligatorio y unico para rol cliente; NULL para admin y operador. No vincular fichas ajenas en el registro publico.';

COMMIT;
