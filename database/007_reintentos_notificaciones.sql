-- Ejecutar una sola vez después de 006, con los trabajadores detenidos.
-- No modifica clientes, pedidos ni existencias.
BEGIN;
ALTER TABLE notificaciones
    ADD COLUMN proximo_intento TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ADD COLUMN fecha_primer_intento TIMESTAMPTZ,
    ADD COLUMN fecha_limite TIMESTAMPTZ,
    ADD COLUMN reserva_token VARCHAR(32),
    ADD COLUMN reserva_hasta TIMESTAMPTZ,
    ADD COLUMN resultado_incierto BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE notificaciones DROP CONSTRAINT notificaciones_estado_check;
ALTER TABLE notificaciones ADD CONSTRAINT notificaciones_estado_check
    CHECK (estado IN ('pendiente','enviando','aceptada','fallida','incierta','reintento','agotada','revision'));
-- Los resultados inciertos anteriores no se reenvían automáticamente al migrar.
UPDATE notificaciones SET
    fecha_primer_intento=fecha_intento,
    fecha_limite=fecha_intento + INTERVAL '23 hours',
    resultado_incierto=(estado IN ('enviando','incierta')),
    estado=CASE WHEN estado IN ('enviando','incierta') THEN 'revision' ELSE estado END
WHERE intentos > 0;
ALTER TABLE notificaciones ADD CONSTRAINT notificaciones_reserva_check CHECK (
    (estado='enviando' AND reserva_token IS NOT NULL AND reserva_hasta IS NOT NULL)
    OR (estado<>'enviando' AND reserva_token IS NULL AND reserva_hasta IS NULL)
);
ALTER TABLE notificaciones ADD CONSTRAINT notificaciones_ventana_check CHECK (
    (fecha_primer_intento IS NULL AND fecha_limite IS NULL)
    OR (fecha_primer_intento IS NOT NULL AND fecha_limite IS NOT NULL AND fecha_limite=fecha_primer_intento + INTERVAL '23 hours')
);
CREATE INDEX ix_notificaciones_reintentos ON notificaciones(proximo_intento,id)
    WHERE estado IN ('pendiente','reintento');
CREATE INDEX ix_notificaciones_reservas ON notificaciones(reserva_hasta,id)
    WHERE estado='enviando';
CREATE FUNCTION preservar_mensaje_notificacion() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.id IS DISTINCT FROM OLD.id OR NEW.pedido_id IS DISTINCT FROM OLD.pedido_id
       OR NEW.tipo IS DISTINCT FROM OLD.tipo OR NEW.payload IS DISTINCT FROM OLD.payload THEN
        RAISE EXCEPTION 'El mensaje de notificación es inmutable' USING ERRCODE='23514';
    END IF;
    IF OLD.fecha_primer_intento IS NOT NULL AND
       (NEW.fecha_primer_intento IS DISTINCT FROM OLD.fecha_primer_intento
        OR NEW.fecha_limite IS DISTINCT FROM OLD.fecha_limite) THEN
        RAISE EXCEPTION 'La ventana de envío no se puede reiniciar' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER trg_preservar_mensaje_notificacion BEFORE UPDATE ON notificaciones
    FOR EACH ROW EXECUTE FUNCTION preservar_mensaje_notificacion();
COMMIT;
