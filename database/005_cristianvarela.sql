BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '15s';

-- Mantiene el prefijo VAR, identidades, existencias e importes históricos.
LOCK TABLE productos IN SHARE ROW EXCLUSIVE MODE;
CREATE OR REPLACE FUNCTION asignar_sku_variante() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
DECLARE
    nombre_modelo TEXT;
    codigo_modelo TEXT;
    codigo_color TEXT;
BEGIN
    -- Una variante es una identidad estable: no se transforma en otro zapato.
    IF TG_OP = 'UPDATE' THEN
        IF NEW.producto_id IS DISTINCT FROM OLD.producto_id
           OR NEW.talla IS DISTINCT FROM OLD.talla
           OR NEW.color IS DISTINCT FROM OLD.color
           OR NEW.sku IS DISTINCT FROM OLD.sku THEN
            RAISE EXCEPTION 'No cambiar modelo, talla, color ni SKU: crear otra variante y desactivar la anterior';
        END IF;
        RETURN NEW;
    END IF;

    SELECT nombre INTO nombre_modelo FROM productos WHERE id = NEW.producto_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'El producto indicado no existe' USING ERRCODE = '23503';
    END IF;
    codigo_modelo := CASE lower(btrim(nombre_modelo))
        WHEN 'cristianvarela' THEN 'VAR'
        WHEN 'wavesound' THEN 'WAVE'
        WHEN 'monicaosmo' THEN 'MON'
        ELSE NULL END;
    IF codigo_modelo IS NULL THEN
        RAISE EXCEPTION 'Modelo sin codigo SKU acordado: %', nombre_modelo;
    END IF;
    codigo_color := CASE NEW.color
        WHEN 'verde' THEN 'VER' WHEN 'amarillo' THEN 'AMA' WHEN 'rojo' THEN 'ROJ'
        ELSE NULL END;
    IF codigo_color IS NULL THEN
        RAISE EXCEPTION 'Color no permitido' USING ERRCODE = '23514';
    END IF;
    NEW.sku := codigo_modelo || '-' || NEW.talla || '-' || codigo_color;
    RETURN NEW;
END;
$$;

-- El nombre anterior solo se usa como entrada de la actualización de bases existentes.
UPDATE productos
SET nombre = 'CristianVarela'
WHERE lower(btrim(nombre)) = 'varela';

COMMIT;
