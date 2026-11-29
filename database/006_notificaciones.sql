-- Ampliación aditiva; no modifica pedidos, clientes ni stock existentes.
BEGIN;
CREATE TABLE notificaciones (
    id VARCHAR(32) PRIMARY KEY,
    pedido_id BIGINT NOT NULL REFERENCES pedidos(id) ON DELETE RESTRICT,
    tipo VARCHAR(24) NOT NULL CHECK (tipo IN ('pedido.registrado','pedido.cancelado')),
    payload JSONB NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    estado VARCHAR(12) NOT NULL DEFAULT 'pendiente'
        CHECK (estado IN ('pendiente','enviando','aceptada','fallida','incierta')),
    intentos INTEGER NOT NULL DEFAULT 0 CHECK (intentos >= 0),
    fecha_creacion TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_intento TIMESTAMPTZ,
    proveedor_id VARCHAR(36),
    error_codigo VARCHAR(32),
    CONSTRAINT notificaciones_id_check CHECK (id ~ '^[0-9a-f]{32}$'),
    CONSTRAINT notificaciones_pedido_tipo_key UNIQUE (pedido_id,tipo)
);
CREATE INDEX ix_notificaciones_pendientes ON notificaciones (fecha_creacion,id)
    WHERE estado='pendiente';
COMMENT ON TABLE notificaciones IS
    'Outbox transaccional. aceptada significa aceptada por el proveedor, no entregada al buzón.';
COMMIT;
