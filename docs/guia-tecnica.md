# Guía técnica de Phrenetic Shoes

## Recorrido de una operación

El navegador carga HTML, CSS y JavaScript desde FastAPI. Sus peticiones HTTP
pasan por autenticación y permisos, validación de Pydantic y servicios de negocio.
SQLAlchemy y Psycopg consultan PostgreSQL en sesiones gestionadas. Las escrituras
confirman una transacción; ante error se revierte y se cierra la sesión.
PostgreSQL es la fuente de verdad para cuentas, catálogo, pedidos y avisos.

| Pieza | Responsabilidad | Detalle |
|---|---|---|
| JWT | Token firmado, con caducidad; identifica a la cuenta | [Autenticación](autenticacion.md) |
| Roles y propiedad | Cuenta/rol actuales en PostgreSQL; clientes solo sus pedidos | [Permisos](permisos.md) |
| MFA | Desafío de administrador de cinco minutos, intentos limitados y uso único | [Autenticación](autenticacion.md), [Gmail API](gmail-api.md) |
| Persistencia | Ocho tablas; relaciones, restricciones, SKU y transacciones | [SQL](../database/README.md) |
| Caché | Redis guarda consultas temporales e invalida cambios | [Caché](cache.md) |
| Eventos | Redis Pub/Sub distribuye avisos; WebSocket autentica y filtra | [WebSocket](websockets.md) |
| Correo de pedidos | Outbox persistida, reservas e intentos limitados | [Integración externa](integracion-externa.md) |
| Interfaz | Sesión en memoria, filtros y confirmaciones; permisos también en servidor | [Interfaz](interfaz.md) |

## Sesión y cuentas

POST /auth/token recibe formulario. Un administrador con MFA activo obtiene un
desafío, no el token final: POST /auth/mfa/verificar completa el acceso. El código
no se guarda en claro en la base. El token no sustituye la consulta del estado
actual: una cuenta desactivada o vencida pierde acceso aunque conserve el token.

El registro público permite los tres roles por decisión del proyecto. Las cuentas
creadas por ese flujo duran tres horas desde el registro; la cuenta permanente
se prepara mediante el comando local. No hay un panel de administración general
de cuentas ni recuperación de contraseña en la interfaz.

## Pedidos, precios y stock

Las cinco tablas comerciales son clientes, productos, variantes, pedidos y
detalles_pedido. Usuarios referencia opcionalmente clientes; notificaciones
referencia pedidos y desafios_mfa referencia usuarios: ocho tablas y siete
relaciones. El diagrama representa las ocho entidades; el SQL es la referencia de restricciones.

Crear un pedido agrupa variantes repetidas, obtiene el precio del producto,
guarda cantidad y precio histórico y descuenta stock en una transacción.
Las comprobaciones y bloqueos evitan confirmar una venta parcial o sobreventa.
Subtotal=cantidad×precio_unitario; total=suma de subtotales. No hay columnas
redundantes de subtotal/total que mantener. Completar no vuelve a descontar;
cancelar un pendiente repone una vez. La API no ofrece edición libre de líneas
confirmadas ni garantiza idempotencia de creación.

Desactivar mantiene registros. El borrado definitivo administrativo elimina
explícitamente las dependencias autorizadas en una transacción, conserva cuentas
ajenas/protegidas y repone solo stock pendiente. Las claves foráneas no tienen
borrado comercial automático en cascada. Ver [Clientes](clientes.md).

## Caché y eventos

Redis no es el almacén de pedidos ni la cola duradera de correo. La caché tiene
TTL y namespace por entorno; sus fallos no deben convertirse en permisos más
amplios. Los eventos anuncian cambios confirmados: el navegador recupera datos
autorizados por API. Pub/Sub no conserva un historial para un navegador desconectado.
La reconexión y actualización HTTP recuperan estado; no se promete entrega de
cada evento. Los borradores abiertos se preservan hasta que la persona decida
actualizar. Los tokens no se pasan en la URL WebSocket.

## Correo y consistencia

Con avisos activados, el pedido y su aviso se confirman juntos en PostgreSQL.
El envío al proveedor ocurre después, fuera de esa transacción. El trabajador
reserva, intenta entregar y registra el resultado; tiene tiempos y reintentos
limitados. Un resultado incierto requiere su tratamiento específico, no reenviar
manualmente sin revisar. No se garantiza entrega externa exactamente una vez.
Aceptación del proveedor y recepción en una bandeja son evidencias diferentes.

El código administrativo usa su transporte directo; no espera a ese trabajador.
La publicación documentada usa Gmail API para MFA y Resend para avisos de prueba.
Activar NOTIFICATIONS_ENABLED en la API produce avisos; activar el programador
de Actions decide cuándo se procesan. Son controles distintos.

## Entornos y validación

| Entorno | Base o recursos | Uso |
|---|---|---|
| Desarrollo nativo | phrenetic_dev | Trabajo local con API en 8011 |
| Tests API | phrenetic_test, Redis de tests según guía | Fixtures y datos aislados; nunca limpiar desarrollo |
| Docker normal | phrenetic_container y volumen del Compose normal | API en 8013; datos propios |
| E2E/CI | Proyectos UUID con base, Redis y buzón temporales | Navegador real y transporte simulado |
| Cloud | phrenetic_cloud en Neon, Upstash y Render | Publicación; no destino de limpieza de tests |

Las dependencias Python se fijan en requirements.txt; las de navegador en
e2e/requirements.txt; Dockerfile y Compose fijan imágenes por digest.
[Pruebas](pruebas.md), [CI](ci-contenedores.md) y [evidencias cloud](despliegue-evidencias.md)
distinguen lo automatizado en Docker de lo comprobado sobre la publicación.
Las capturas y los logs no deben contener contraseñas, códigos, JWT ni claves.

## Instalación, cambios y mantenimiento

Empezar por el [README](../README.md), preparar el [esquema completo](../database/README.md)
y consultar [Docker](docker.md) si se elige ese entorno. Las variables de ejemplo
no contienen credenciales funcionales. [Mantenimiento](mantenimiento.md) describe
respaldo, recuperación, revisión de versiones y reversión. Alembic no forma parte
del flujo actual: las ampliaciones SQL son explícitas, no automáticas al arrancar.


## Limpieza de cuentas vencidas

Las cuentas temporales vencidas y sus datos vinculados se eliminan automáticamente;
las permanentes (fecha_expiracion=NULL), incluida IvanMS, quedan excluidas.
El bloqueo de acceso sucede al vencer; el borrado depende del proceso y sus
intervalos. Ver [alcance, configuración y límites](limpieza-temporales.md).
