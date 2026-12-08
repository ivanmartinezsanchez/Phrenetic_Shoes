-- Ampliación aditiva. Las cuentas existentes conservan sus datos y no caducan.
BEGIN;
ALTER TABLE usuarios ADD COLUMN fecha_expiracion TIMESTAMPTZ;
CREATE TABLE desafios_mfa (
    id VARCHAR(32) PRIMARY KEY CHECK (id ~ '^[0-9a-f]{32}$'),
    usuario_id BIGINT NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    codigo_hash VARCHAR(64) NOT NULL,
    vence TIMESTAMPTZ NOT NULL,
    intentos INTEGER NOT NULL DEFAULT 0 CHECK (intentos BETWEEN 0 AND 5),
    usado BOOLEAN NOT NULL DEFAULT FALSE,
    creado TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ix_desafios_usuario ON desafios_mfa(usuario_id,creado DESC);
COMMENT ON COLUMN usuarios.fecha_expiracion IS
    'NULL: cuenta permanente. Registro público: tres horas; limpieza posterior de la cuenta y sus datos vinculados.';
COMMIT;
