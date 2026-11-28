# Verificación del nivel avanzado

## Resultado y alcance

Verificación realizada el **28 de noviembre de 2026** sobre el código integrado
en main, revisión `c5b75291e84a3b18e6cfdb21bad606ed99630fd7`. La rama de la tarjeta #37 añade esta evidencia y
correcciones de documentación, sin modificar el comportamiento de la API.

Resultado local: **996 pruebas superadas, 0 fallos, 0 errores y 0 omitidas**, con
PostgreSQL y Redis de pruebas reales. `pip check` no detectó dependencias rotas.
`git diff --check` no detectó errores de formato en los cambios de documentación.

Se verifican los cuatro requisitos avanzados del [enunciado](../Enunciado/README.md):
JWT, roles y permisos, caché de respuestas y WebSocket. Las pruebas anteriores
de los niveles esencial y medio se conservan y se ejecutan en la misma suite.
El número de pruebas no garantiza ausencia de defectos ni certifica rendimiento
de producción. El nivel experto y la revisión global de entregables siguen
fuera de esta tarjeta.

## Evidencia automatizada y entregas integradas

La ejecución de GitHub Actions de main sobre esta revisión terminó con
**996 pruebas superadas en 22,31 segundos**, con PostgreSQL y Redis temporales:
[ver ejecución](https://github.com/ivanmartinezsanchez/Zapateria_Phrenetic/actions/runs/46164584079).
La repetición local de esta verificación terminó con 996 superadas en 34,38
segundos. Son tiempos de suite en entornos distintos, no una medida de latencia
de la API. El informe JUnit se generó fuera del repositorio; no contiene una
copia del .env ni se utiliza como configuración del proyecto.

| Requisito | Implementación y guía | Pruebas concretas | Entrega |
|---|---|---|---|
| JWT | [Rutas de autenticación](../app/api/auth.py), [tokens](../app/utils/tokens.py), [guía](autenticacion.md) | `test_auth_login.py::test_active_roles_can_log_in`, `test_tokens.py::test_expired_token_is_rejected`, `test_tokens.py::test_tampered_payload_is_rejected` y pruebas de `/auth/me` | [#33](https://github.com/ivanmartinezsanchez/Zapateria_Phrenetic/issues/33), [PR #73](https://github.com/ivanmartinezsanchez/Zapateria_Phrenetic/pull/73) |
| Roles y permisos | [Dependencias](../app/api/dependencies.py), rutas comerciales y [matriz](permisos.md) | `test_permissions.py::test_internal_routes_enforce_permissions`, `test_order_visibility_list_totals_filters_and_csv`, `test_create_order_checks_owner_before_stock_changes` | [#34](https://github.com/ivanmartinezsanchez/Zapateria_Phrenetic/issues/34), [PR #74](https://github.com/ivanmartinezsanchez/Zapateria_Phrenetic/pull/74) |
| Caché | [Servicio](../app/services/cache.py), [listado](../app/api/productos.py), [configuración y límites](cache.md) | `test_cache.py::test_cached_http_list_reduces_queries_and_preserves_authentication`, `test_confirmed_changes_invalidate_http_catalog`, `test_real_redis_expiration_and_shared_invalidation` | [#35](https://github.com/ivanmartinezsanchez/Zapateria_Phrenetic/issues/35), [PR #75](https://github.com/ivanmartinezsanchez/Zapateria_Phrenetic/pull/75) |
| Tiempo real | [Canal](../app/api/ws.py), [eventos](../app/services/events.py), [guía](websockets.md) | `test_websockets.py::test_ws_broadcasts_stock_to_two_staff_connections`, `test_ws_filters_other_customer_orders_and_stock`, `test_ws_closes_when_token_expires_during_connection`, `test_confirmed_order_and_transition_emit_expected_events` | [#36](https://github.com/ivanmartinezsanchez/Zapateria_Phrenetic/issues/36), [PR #76](https://github.com/ivanmartinezsanchez/Zapateria_Phrenetic/pull/76) |

Los nombres de función sin prefijo de archivo pertenecen al archivo indicado
al comienzo de su celda. Los casos parametrizados comprueban varias variantes
de cada regla. El [workflow](../.github/workflows/tests.yml) instala dependencias,
ejecuta pip check, prepara phrenetic_test y ejecuta toda la suite con Redis real.

## Entorno comprobado

| Componente | Versión / destino |
|---|---|
| Python, Windows, 64 bits | 3.12.10 |
| PostgreSQL de pruebas | 18.6; base phrenetic_test |
| FastAPI | 0.165.0 |
| SQLAlchemy / Psycopg | 2.0.58 / 3.3.9 |
| PyJWT | 2.15.1 |
| redis-py / Redis server | 8.2.0 / 8.10.3 |
| pytest / websockets | 9.2.0 / 17.4 |
| Redis de desarrollo / pruebas | 127.0.0.1:6379 / 127.0.0.1:6380 |

Las versiones reproducibles están en [requirements.txt](../requirements.txt),
[.python-version](../.python-version) y [compose.redis.yml](../compose.redis.yml).
La imagen Redis se fija también por digest. El entorno CI usa Ubuntu 24.04;
la verificación local no demuestra compatibilidad con todos los sistemas.

## Reproducir la verificación completa

Abrir una terminal en la raíz del repositorio. Preparar Python, .venv y la base
según el [README](../README.md) y la [guía PostgreSQL](../database/README.md).
En una base de desarrollo ya creada, no repetir los scripts de inicialización.

Configurar .env a partir de [.env.example](../.env.example), conservando la
configuración local existente. TEST_DATABASE_NAME debe ser phrenetic_test y
distinto de DB_NAME. La clave JWT debe generarse localmente como explica la
[guía de autenticación](autenticacion.md); no publicar contraseñas ni tokens.

Con PostgreSQL y Docker Desktop en marcha, en Git Bash:

```bash
source .venv/Scripts/activate
python -m pip install -r requirements.txt
python -m pip check
docker compose -f compose.redis.yml up -d --wait
python -m app.db.prepare_tests
PHRENETIC_TEST_REAL_REDIS=1 python -m pytest app/tests -q
```

En PowerShell, con las dependencias preparadas:

```powershell
docker compose -f compose.redis.yml up -d --wait
.\.venv\Scripts\python.exe -m app.db.prepare_tests
$env:PHRENETIC_TEST_REAL_REDIS='1'
try { .\.venv\Scripts\python.exe -m pytest app/tests -q }
finally { Remove-Item Env:PHRENETIC_TEST_REAL_REDIS }
.\.venv\Scripts\python.exe -m pip check
```

El resultado esperado para esta revisión es 996 pruebas superadas sin omisiones.
Las pruebas no necesitan activar caché ni WebSocket en .env: los fixtures
sustituyen su configuración y usan cuentas, claves y tokens ficticios propios.
Sin PHRENETIC_TEST_REAL_REDIS=1, se utilizan dobles donde corresponde y se omite
la comprobación específica de caducidad real de la caché. Esa ejecución no es
equivalente a la comprobación completa que exige esta tarjeta.

Para revisar solo la evidencia avanzada sin repetir toda la suite:

```bash
PHRENETIC_TEST_REAL_REDIS=1 python -m pytest -q \
  app/tests/test_auth_login.py app/tests/test_auth_me.py app/tests/test_tokens.py \
  app/tests/test_permissions.py app/tests/test_cache.py \
  app/tests/test_websockets.py app/tests/test_websocket_client.py
```

Este subconjunto no sustituye la regresión completa de niveles anteriores.

## Qué se demuestra en cada requisito

### JWT y cuentas

POST /auth/token acepta un formulario: username es el correo de la cuenta y
password su contraseña. El registro público crea únicamente cuentas cliente;
el administrador se crea mediante el comando local documentado en usuarios.md.
Los tokens se firman con HS256, con sub, iat y exp. Se prueban firma alterada,
otra clave, algoritmo no permitido, caducidad y fechas/sujetos inválidos.
La caducidad de una sesión WebSocket ya abierta también se comprueba.

GET /auth/me vuelve a consultar la cuenta vigente; una cuenta o ficha comercial
inactiva se rechaza. Se prueban contraseñas Argon2, errores genéricos y límite
de intentos de login. Swagger documenta formulario y respuestas; no se publican
contraseñas, hashes ni tokens en las evidencias.

### Permisos y propiedad

Se prueban admin, operador y cliente en rutas internas, consultas del catálogo,
pedidos y CSV. Sin sesión válida se devuelve 401; una operación no permitida
devuelve 403. Consultar un pedido ajeno por ID devuelve el mismo 404 que uno
inexistente. Listados, totales, filtros y exportación se restringen en SQL antes
de paginar. El cliente no puede crear pedidos para otra ficha ni completar o
cancelar pedidos. Una denegación no descuenta stock ni crea pedidos.

El rol se lee de PostgreSQL y no de un campo enviado por el cliente. Los cambios
de rol y desactivaciones se aplican a tokens ya emitidos. La matriz completa
y los códigos se mantienen en [permisos.md](permisos.md).

### Caché e invalidación

GET /productos cachea por usuario, rol, filtros efectivos y página. Las claves
no comparten respuestas entre identidades. Se mantiene una consulta de
autenticación en cada petición. La prueba HTTP con un catálogo con variantes
comprueba **4 SELECT en el primer acceso y 1 al acertar en caché**; no es una
promesa de latencia ni evita consultar PostgreSQL al comprar.

Se comprueban TTL real en Redis, aciertos, expiración, generación perdida,
invalidación compartida y una carga concurrente con cambio de generación.
Producto, precio, variante, reposición, ajuste, compra y cancelación invalidan
solo después de commit. Rechazos y commits fallidos no invalidan. La prueba
de cambios consulta después el listado y verifica que la respuesta cambió.
Errores de lectura/escritura Redis usan PostgreSQL y no revierten una compra
ya confirmada. Los límites de consistencia están en [cache.md](cache.md).

### Avisos en tiempo real

La suscripción usa Redis Pub/Sub, con dos conexiones reales en la prueba de
difusión. Se autentica el primer mensaje, se valida el origen y no se permite
token por URL. Se prueban pedidos propios/ajenos, cuenta o ficha inactiva,
cambio de rol, caducidad, mensajes inválidos, límites, lentitud y errores.

Una compra emite stock.actualizado, catalogo.actualizado y pedido.creado;
cancelar devuelve stock y emite pedido.estado_actualizado; completar solo
emite cambio de estado. Rechazos y commit fallido no emiten. Se comprueba la
liberación de conexiones y suscripciones. El cliente de terminal autentica
con entrada oculta, reintenta de forma limitada y recupera estado por HTTP.

Además de las pruebas automatizadas, antes de esta tarjeta se comprobó una
conexión TCP WebSocket autenticada al servidor local, un aviso de catálogo
recibido mediante Redis y la recuperación de catálogo/pedidos por HTTP.
No se modificaron pedidos ni stock y no se conservan credenciales en esta guía.
No se vuelve a usar aquel token como parte de esta verificación reproducible.

## Recorrido manual opcional

El recorrido modifica datos si se crean clientes, productos o pedidos. Utilizar
una base local preparada para demostraciones y registros ficticios identificables.
No borrar ni reinicializar una base existente para repetirlo. Las pruebas
automatizadas anteriores demuestran los casos sin tocar los datos de desarrollo.

1. Arrancar Redis. Activar CACHE_ENABLED=true y WS_ENABLED=true en .env;
   mantener los orígenes exactos y la separación de Redis de pruebas.
2. Reiniciar la API con `python -m uvicorn app.main:app --reload --port 8011 --ws-max-size 4096`.
3. Abrir http://127.0.0.1:8011/docs. Ejecutar POST /auth/token y configurar
   Authorize con una cuenta propia. GET /auth/me debe devolver 200.
4. Consultar dos veces GET /productos con los mismos filtros dentro del TTL.
   Las respuestas pueden coincidir; Swagger no muestra una etiqueta de caché.
   La reducción de consultas se demuestra con el test de medida, no por el
   tiempo visual del navegador. Esperar más de 30 segundos fuerza caducidad.
5. Ejecutar `python -m app.commands.escuchar_eventos` en otra terminal y pegar
   el token en la entrada oculta. Debe confirmar conexión y recuperar el estado.
6. Como personal, anotar stock de una variante ficticia y hacer una reposición
   de una unidad una sola vez. Deben llegar stock.actualizado y catalogo.actualizado.
   Consultar el catálogo: debe reflejar el cambio tras la invalidación.
7. Si se desea devolver el ejemplo al estado previo, hacer un ajuste de -1
   una sola vez, comprobando antes que no ha habido otras compras o ajustes.
8. Con cuenta cliente, consultar pedidos propios y comprobar que un ID ajeno
   devuelve 404; no intentar cambiar los pedidos de otras personas.
9. Para probar caducidad sin esperar una sesión real, ejecutar las pruebas
   específicas: usan tokens ficticios caducados y una sesión WebSocket corta.
10. Ctrl+C cierra la escucha. Mantener tokens y contraseñas fuera de capturas,
    commits y archivos de evidencia. Un cierre local no revoca el JWT en el servidor.

## Conservación de los niveles esencial y medio

| Requisito anterior | Evidencia conservada |
|---|---|
| Tablas relacionadas y ER | Seis tablas, cinco relaciones; scripts versionados en database y [diagrama/diccionario](modelo-datos/README.md) |
| CRUD básico | Clientes, productos y variantes; bajas lógicas para conservar historia; pruebas test_clientes.py, test_productos.py y test_variantes.py |
| Pruebas por endpoints y reglas | Suite app/tests, incluido recorrido de las 26 operaciones HTTP y concurrencia de stock/pedidos |
| Markdown y Swagger | README, docs/api.md, guías de dominio y /docs; OpenAPI en /openapi.json |
| Variables sensibles | .env.example sin secretos y .env excluido de Git; tests de configuración y errores sin datos privados |
| Logging y excepciones | test_logging.py, test_exceptions.py y filtro de registros WebSocket; códigos HTTP documentados |
| CSV, filtros y paginación | test_pedidos.py, test_clientes.py, test_productos.py y permisos de exportación en test_permissions.py |
| Kanban e historias | [Tablero](https://github.com/users/ivanmartinezsanchez/projects/3), tarjetas y PR enlazadas; el tablero organiza el trabajo, no es una prueba automática de todos los acuerdos Scrum |

Una suite verde conserva las comprobaciones existentes; no sustituye una
revisión funcional externa ni la comprobación final de todos los entregables.

## Limpieza comprobada

Después de la suite, phrenetic_test conserva sus seis tablas con cero registros
en clientes, productos, variantes, pedidos, detalles_pedido y usuarios. No quedan
bases temporales con prefijo phrenetic_users_check_. Los casos Redis usan claves
o canales UUID en el puerto exclusivo de pruebas y liberan sus recursos.
La comprobación de canales y claves se realiza sobre redis-test, sin vaciar Redis
entero ni reinicializar PostgreSQL. Los comandos de verificación no crean ni
modifican registros comerciales en la base de desarrollo.

## Límites y trabajo pendiente

- La caducidad JWT no equivale a revocación por logout. La desactivación de
  cuenta sí se comprueba; no hay refresh token ni API de administración de cuentas.
- El límite de login es por proceso. No se ha medido carga o disponibilidad
  de un despliegue público con varios workers.
- Si falla una invalidación Redis tras commit, otros procesos pueden conservar
  un listado hasta el TTL. Cambios por SQL externo o procesos con caché desactivada
  tampoco invalidan inmediatamente. La compra valida PostgreSQL siempre.
- Pub/Sub no es un historial durable: puede perder avisos entre commit y
  publicación o durante caídas. Se recupera estado por HTTP; no hay outbox.
- El cliente de terminal sirve para demostración, no es la interfaz web del
  nivel experto. Redis en Docker tampoco contiene por sí solo toda la aplicación.
- Interfaz (#38–#39), notificaciones externas (#40–#41), contenedorización completa
  (#42–#43), nube (#44–#45), pruebas E2E (#46), manuales expertos (#47) y cierre
  global (#48) siguen en el backlog consultado en esta revisión.

La tarjeta #37 puede pasar a revisión con esta evidencia; se cierra al revisar
e integrar su PR. Este documento no declara terminados el nivel experto ni
todos los entregables del proyecto.
