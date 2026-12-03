# Comprobaciones del despliegue de Phrenetic Shoes

Fecha: 1 de diciembre de 2026. Seguimiento: #45.

## Versión y servicios

- Versión desplegada: `5d7a719dd37a1fd691a03e913a446675e10254cb` (PR #91).
- Aplicación: https://phrenetic-shoes.onrender.com/app/
- Swagger: https://phrenetic-shoes.onrender.com/docs
- Salud HTTP: https://phrenetic-shoes.onrender.com/health
- Render: servicio Docker Free en Frankfurt, puerto 8000, sonda `/health` y despliegues manuales.
- PostgreSQL: Neon Free, versión observada 18.7, base `phrenetic_cloud` en Frankfurt.
- Redis: Upstash Free en Frankfurt, conexión TCP con TLS (`rediss://`).
- Correo administrativo: Gmail API HTTPS; el propietario confirmó recepción y acceso con doble factor en la web publicada.

No se introdujeron métodos de pago durante esta configuración. Los planes tienen
cuotas y suspensión por inactividad; no ofrecen disponibilidad ilimitada.

## Preparación de datos y permisos

Se comprobó la base vacía antes de aplicar, en una transacción, los scripts 001,
004, 005, 006, 007 y 008. Se verificaron ocho tablas, SKU automático y rechazo de
stock negativo con datos temporales revertidos. Las conexiones verifican el
certificado y el nombre del servidor (`verify-full`).

Se crearon dos cuentas PostgreSQL de ejecución, sin privilegios administrativos:

- `phrenetic_api`: SELECT, INSERT y UPDATE de las tablas de negocio y MFA;
  SELECT e INSERT de notificaciones y uso de secuencias. Sin DELETE ni DDL.
- `phrenetic_mailer`: SELECT de notificaciones y UPDATE de las columnas de
  entrega. Sin acceso a clientes, usuarios, catálogo, inserción o borrado de
  avisos ni modificación de su contenido.

Se probaron conexiones reales con ambos roles y operaciones permitidas y
prohibidas. El propietario creó IvanMS mediante entrada local oculta: cuenta
administradora activa y permanente. No se copiaron hashes ni cuentas locales.

Las configuraciones privadas cloud se guardan fuera del repositorio. Render
recibe únicamente el usuario limitado de la API, Redis, OAuth de envío y una
clave JWT propia. No recibe el propietario de Neon, la cuenta del trabajador,
la contraseña SMTP ni la clave Resend.

## Conexión y caché

Se comprobó Upstash mediante escritura, lectura, TTL, la clase CatalogCache del
proyecto y su invalidación. También se verificó Pub/Sub asíncrono con TLS y
protocolo Redis 2. Se retiraron únicamente las claves del namespace aleatorio
de la comprobación; no se ejecutó FLUSHDB ni FLUSHALL.

## Recorrido real sobre Render

Ejecución identificada: `c64b93ab`. Se empleó un operador temporal de tres horas,
un cliente ficticio, un producto y dos variantes. Peticiones HTTPS contra el
servicio publicado y dos conexiones WSS independientes, sin navegador automatizado.

| Comprobación | Resultado observado |
|---|---|
| Salud y acceso sin sesión | `/health` correcto; clientes sin sesión devuelve 401. |
| Operador temporal | Registro, caducidad declarada y login comprobados. |
| Clientes | Alta sin teléfono, duplicado 409, correo inválido 422, actualización, baja y reactivación. |
| Catálogo y variantes | Precio cero y talla 41 rechazados; SKU automático; duplicado 409; reactivaciones. |
| Stock | Reposición y ajuste correctos; resultado negativo rechazado sin alterar existencias. |
| Pedido inválido | Stock insuficiente devuelve 409; no crea pedido ni descuenta otra línea. |
| Pedido multivariante | Líneas repetidas agrupadas; subtotales 37,50 + 25,00; total 62,50 EUR; stock descontado. |
| Eventos | Dos conexiones WSS autenticadas reciben `pedido.creado`. |
| Precio histórico | El total del pedido permanece en 62,50 tras modificar el precio del catálogo. |
| Consulta | Filtro por cliente, paginación y CSV comprobados. |
| Cancelación | Devuelve el stock; segunda cancelación 409 sin devolución duplicada. |

El operador y el cliente de prueba quedaron desactivados; el pedido cancelado
conserva su historial. IvanMS permaneció activo y sin caducidad. Posteriormente,
el producto ficticio y sus variantes se reutilizaron para el catálogo autorizado
del siguiente apartado, conservando el precio histórico del pedido.

## Catálogo de demostración autorizado

| Modelo | Precio final EUR con IVA | Tallas | Colores | Variantes | Stock por variante |
|---|---:|---|---|---:|---:|
| CristianVarela | 49,90 | 36–40 | verde, amarillo, rojo | 15 | 10 |
| WaveSound | 59,90 | 36–40 | verde, amarillo, rojo | 15 | 10 |
| MonicaOsmo | 79,90 | 36–40 | verde, amarillo, rojo | 15 | 10 |

Carga comprobada: tres modelos activos, 45 variantes activas y 450 unidades.
Se verificaron los SKU y la conservación de los importes de pedidos existentes.
Se invalidó la caché y se publicó el aviso de actualización del catálogo.

Estos valores corresponden a esta carga cloud aprobada. El script local 002
mantiene sus propios datos de ejemplo; no se ejecutó para esta carga ni se
reiniciará stock automáticamente al arrancar o desplegar la API.

## Reinicio y persistencia comprobados

El 1 de diciembre de 2026 el historial de Render confirmó dos solicitudes de
reinicio del servicio web. La segunda se produjo al repetir la acción antes de
consultar el historial. No se reiniciaron Neon ni Upstash ni se desplegó otro commit.

Se compararon recuentos y huellas agregadas de las ocho tablas antes y después:
no hubo diferencias. Se conservaron tres modelos activos, 45 variantes, 450
unidades, IvanMS activo y permanente y el pedido de prueba con sus detalles.
Tras el reinicio, `/health`, `/app/`, `/docs` y `/openapi.json` devolvieron 200.
Los informes de comparación no exportan contenido de filas ni credenciales.

## Respaldo y restauración comprobados

Se generó un respaldo privado en formato custom mediante pg_dump 18.6, usando
conexión directa con certificado validado y un snapshot coherente. Se conserva
fuera de Git, en la carpeta privada cloud; no se adjunta a esta documentación
porque contiene datos de cuentas y hashes de contraseñas.

El primer intento de restaurar en una base local nueva PostgreSQL 18.6 falló
por el parámetro interno `pg_attver`, procedente del origen Neon 18.7. La
transacción de restauración se revirtió: esa compatibilidad local no queda validada.

La restauración completa con pg_restore se realizó después en una base aislada
del mismo proyecto Neon Free, con PostgreSQL 18.7, sin cambiar el destino de la
aplicación ni restaurar sobre `phrenetic_cloud`.

Se verificaron los datos de las ocho tablas, los valores de secuencias, las
funciones y los triggers. Siete restricciones de listas se reescribieron con
conversiones equivalentes entre arrays varchar y text: se normalizaron solo
esas formas explícitas para comparar sus definiciones. Las demás definiciones
coincidieron. Operaciones temporales comprobaron unicidad de SKU, stock no
negativo, claves foráneas, tallas, colores, roles y estados; se revirtieron al terminar.

La restauración se hizo con `--no-owner --no-acl`: los roles PostgreSQL y sus
permisos no forman parte de esta prueba de recuperación y se deben preparar por
separado. Se conservan el respaldo, la base restaurada de comprobación y la base
local vacía del intento inicial. Ninguna está conectada a la aplicación publicada.

## Recorrido visual manual con administrador

Después del inicio de sesión y MFA realizados por el propietario, se comprobó
la interfaz publicada con IvanMS. El catálogo mostró tres modelos y sus
variantes; combinar WaveSound, talla 38 y rojo devolvió WAVE-38-ROJ con diez unidades.

Se creó la ficha ficticia `PRUEBA VISUAL 45be2f` (ID 5), se editó su teléfono
ficticio y se verificaron los diálogos de baja y reactivación. Esta ficha no
crea una cuenta de acceso y quedó desactivada al terminar.

Desde el formulario web se creó el pedido de prueba #2 para esa ficha:
dos WAVE-38-ROJ a 59,90 EUR y una MON-40-VER a 79,90 EUR. El borrador y el
detalle mostraron subtotales de 119,80 y 79,90 EUR, total 199,70 EUR. Se canceló
mediante su confirmación visual; se conservó el historial y ambas variantes
volvieron a diez unidades. La actividad de la tienda mostró los eventos del
pedido y el estado de conexión en tiempo real.

Se revisó el catálogo a 1366 px, 768 px y 375 px sin desbordamiento horizontal
de la página. En tablet se comprobó apertura del menú superpuesto, cierre con
Escape y devolución del foco al botón. En móvil se navegó a Existencias y se
consultó el SKU; se restauró el tamaño original del navegador al terminar.
Esto no equivale a una auditoría completa de accesibilidad ni a probar todos
los formularios en todos los tamaños y perfiles.

Observación menor: Inicio conserva el texto de que las secciones de gestión se
incorporarán próximamente, aunque ya están disponibles. Su corrección de contenido
queda pendiente; esta rama solo actualiza documentación.

## Pendientes antes de cerrar #45

- Completar la automatización y perfiles adicionales del recorrido e2e de #46;
  el recorrido manual anterior cubre únicamente una sesión administradora.
- Preparar y probar el trabajador de avisos de pedidos con Resend si forma parte
  de la aceptación de integración externa. `NOTIFICATIONS_ENABLED=false` sigue
  en Render y la programación de Actions no se ha activado.
- Revisar e integrar la documentación y enlazar su PR como evidencia.

El login administrativo por Gmail está verificado; no equivale a haber probado
los avisos de pedidos con Resend en cloud. Estas comprobaciones funcionales
tampoco sustituyen la suite completa, pruebas de carga o una auditoría de seguridad.
