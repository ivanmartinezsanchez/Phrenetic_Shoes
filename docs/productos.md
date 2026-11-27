# Registrar modelos de calzado

## Datos del modelo

POST /productos registra un modelo activo.

| Campo | Regla |
|---|---|
| nombre | Obligatorio, entre 1 y 150 caracteres después de quitar espacios exteriores. |
| precio | Obligatorio, positivo y finito, con precisión de céntimos y hasta 99999999.99. |
| marca | Opcional, null o texto de hasta 80 caracteres después de quitar espacios exteriores. |
| descripcion | Opcional, null o texto. Conserva su formato y espacios. |

El precio es final en EUR con IVA incluido y común a todas las variantes del
modelo. Se trabaja con Decimal. La respuesta lo representa como cadena con dos
decimales, por ejemplo "49.90". En la entrada se recomienda enviar esa misma
representación decimal como texto.

Los ceros finales se normalizan. Un precio como "49.900" equivale a "49.90".
Una fracción adicional de céntimo, como "49.901", produce 422.

El servidor asigna id y activo=true. Los campos adicionales producen 422.
Los textos con carácter nulo, incompatible con PostgreSQL, se rechazan.

## Usar Swagger

Desde la raíz con el entorno activado:

~~~bash
python -m uvicorn app.main:app --reload --port 8011
~~~

Abrir http://127.0.0.1:8011/docs. Desplegar POST /productos,
pulsar Try it out y utilizar este ejemplo.

~~~json
{
  "nombre": "Varela",
  "precio": "49.90",
  "marca": "Phrenetic",
  "descripcion": "Modelo de calzado."
}
~~~

Al pulsar Execute se espera HTTP 201 con el identificador generado, los datos
guardados, precio "49.90" y activo=true. Si marca o descripción se omiten,
se devuelven como null.

Cada ejecución válida guarda un registro en la base configurada.
El esquema identifica los modelos por ID y permite nombres repetidos.
Varela, WaveSound y MonicaOsmo ya existen al aplicar los ejemplos SQL.

## Alcance del SKU

El trigger actual reconoce estos nombres, ignorando mayúsculas y espacios exteriores:

| Modelo | Código |
|---|---|
| Varela | VAR |
| WaveSound | WAVE |
| MonicaOsmo | MON |

Los colores verde, amarillo y rojo usan VER, AMA y ROJ.

POST /productos permite registrar otros nombres. Para crear variantes de esos
modelos habrá que acordar un código y ampliar la función SQL antes de utilizarlos.
El SKU es único en toda la tabla variantes. Repetir un nombre comercial puede
producir el mismo SKU para una combinación de talla y color; cada alta de variante
deberá respetar esa unicidad. Esta limitación también se describe en la guía SQL.

## Organización del código

- app/schemas/producto.py valida los campos y normaliza el precio.
- app/services/productos.py guarda el modelo y confirma la transacción.
- app/api/productos.py define el endpoint y su documentación.
- app/api/routes.py incluye las rutas de catálogo.
- El evento Modelo de calzado registrado se emite después de commit.

## Pruebas

~~~bash
python -m app.db.prepare_tests
python -m pytest app/tests -q
~~~

app/tests/test_productos.py cubre precio mínimo y máximo, representación decimal,
campos opcionales, longitudes, datos inválidos, nombres adicionales y documentación.
Las pruebas se ejecutan en phrenetic_test y revierten sus registros.
