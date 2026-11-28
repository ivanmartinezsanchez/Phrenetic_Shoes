# Redis local para la caché del catálogo

## Qué se cachea

Dos servicios Redis separados, reproducibles con compose.redis.yml.
GET /productos puede guardar respuestas del listado durante 30 segundos cuando
CACHE_ENABLED=true. El resto de consultas siguen leyendo PostgreSQL directamente.
PostgreSQL sigue siendo la fuente de verdad y no se cambia con estos comandos.

| Servicio | Dirección desde Windows | Uso |
|---|---|---|
| redis-dev | 127.0.0.1:6379 | Desarrollo |
| redis-test | 127.0.0.1:6380 | Pruebas exclusivas |

No se usan volúmenes, snapshots ni registro AOF. La caché es prescindible y
puede perderse al reiniciar o recrear el contenedor. Cada proceso limita sus
datos a 64 MB y usa allkeys-lru para expulsar claves al llegar al límite.
La memoria total del contenedor se limita a 128 MB.

Los puertos solo se publican en 127.0.0.1. Esta configuración sin contraseña
es para desarrollo local en un equipo de confianza: no publicarla en Internet.
No guardar contraseñas, tokens ni datos de pedidos en estos servicios.
El despliegue requerirá configurar red y credenciales por separado.

## Arrancar, comprobar y detener

Abrir Docker Desktop y esperar a que esté funcionando con contenedores Linux.
En una terminal situada en la raíz de Zapateria_Phrenetic:

```bash
docker compose -f compose.redis.yml config --quiet
docker compose -f compose.redis.yml up -d --wait
docker compose -f compose.redis.yml ps
docker compose -f compose.redis.yml exec -T redis-dev redis-cli ping
docker compose -f compose.redis.yml exec -T redis-test redis-cli ping
```

config comprueba el archivo. up crea y arranca los servicios; -d los deja en
segundo plano y --wait espera a que estén sanos. ps muestra su estado.
Cada ping debe devolver PONG. No hace falta instalar redis-cli en Windows.

Para detener los servicios de este archivo:

```bash
docker compose -f compose.redis.yml stop
```

Para volver a iniciarlos, repetir up -d --wait. Ninguno de estos comandos
detiene PostgreSQL, modifica sus tablas ni cambia las credenciales de .env.

Si un puerto está ocupado, no detener servicios ajenos: revisar el conflicto
y acordar otro puerto antes de cambiar el archivo y la configuración de la API.

## Decisión técnica — 28 de noviembre de 2026

La #35 requiere caché compartida, TTL e invalidación. La prueba HTTP con Redis real y un catálogo con variantes ha medido cuatro
consultas SELECT en el primer acceso y una en el siguiente: se conserva la
consulta de autenticación, pero se evitan las tres del listado. Esta medida
no es una promesa de latencia ni elimina el coste de Redis y de la red.

| Componente | Elección | Alternativas | Motivo y coste | Revisión |
|---|---|---|---|---|
| Caché compartida | Redis oficial en Docker, versión 8.10-alpine fijada por digest | Memoria del proceso; Memcached | Memoria local no comparte respuestas entre procesos. Memcached sirve para claves simples, pero Redis permite operaciones atómicas útiles para invalidación. Reutiliza Docker instalado; requiere RAM y mantener imagen/configuración. No se contrata alojamiento. | Revisar tras medir consultas y definir despliegue. |
| Aislamiento | Dos contenedores | Dos bases lógicas dentro de uno | Separar instancias reduce el riesgo de que una limpieza de pruebas afecte al desarrollo. Añade consumo de memoria local. | Revisar si el equipo no tiene recursos suficientes. |

Se fija el digest para reproducir la imagen comprobada, no para impedir
actualizaciones: al actualizar Redis, verificar versión, digest y pruebas.
Los permisos siguen comprobándose en PostgreSQL antes de usar la futura caché.
La compra seguirá consultando y bloqueando el stock real en PostgreSQL.

## Fuentes oficiales

- [Redis en Docker](https://redis.io/docs/latest/operate/oss_and_stack/install/install-stack/docker/).
- [Descargas Redis](https://redis.io/downloads/).
- [Docker Compose](https://docs.docker.com/compose/gettingstarted/).


## Cliente Python y configuración

requirements.txt fija redis-py 8.2.0, compatible con Python 3.12. Se instala
con `python -m pip install -r requirements.txt`. No necesita redis-cli local.
La configuración está separada de PostgreSQL y JWT en CacheSettings.

| Variable | Valor inicial | Finalidad |
|---|---|---|
| CACHE_ENABLED | false | Activar el almacenamiento de respuestas del listado |
| CACHE_NAMESPACE | phrenetic:dev | Prefijo exclusivo del catálogo y entorno; no reutilizar entre bases distintas |
| CACHE_REDIS_URL | redis://127.0.0.1:6379/0 | Destino de desarrollo |
| TEST_CACHE_REDIS_URL | redis://127.0.0.1:6380/0 | Destino exclusivo de pruebas |
| CACHE_TIMEOUT_SECONDS | 0.2 | Límite por conexión y por operación de lectura, en segundos |
| CACHE_TTL_SECONDS | 30 | Caducidad de cada respuesta, en segundos |

Las variables figuran en .env.example. Los valores por defecto dejan la caché desactivada. Para activarla localmente,
arrancar los contenedores, añadir CACHE_ENABLED=true a .env y reiniciar Uvicorn.
Mantener CACHE_NAMESPACE exclusivo de esa base/entorno. Los secretos
existentes de PostgreSQL y JWT se conservan. No subir .env a GitHub.

Las URL se guardan como SecretStr para ocultar posibles credenciales en la
representación de configuración. Se permiten redis y rediss, con base 0–15;
se rechazan parámetros y fragmentos para impedir que la URL sobrescriba los
tiempos de espera. Las URL no se imprimen en los avisos de error.

Desarrollo y pruebas deben apuntar a destinos distintos. Se comparan host,
puerto y base ignorando las credenciales; localhost, 127.0.0.1 y ::1 se consideran
el mismo equipo. Esto detecta errores comunes de configuración; no sustituye
los contenedores separados ni detecta todos los alias DNS posibles.

create_redis_client en app/services/cache.py crea el cliente sin abrir conexiones.
El llamador debe cerrarlo al terminar. No hay reintentos automáticos y el pool
permite hasta 16 conexiones. Cada conexión y lectura tiene el límite indicado;
ese límite no es un presupuesto total para una petición con varias operaciones.
cache_is_available ejecuta PING y devuelve false ante errores Redis, con un aviso
genérico. No llama por sí misma a PostgreSQL. El listado usa get_or_load para recuperar
la respuesta de PostgreSQL cuando la caché está desactivada, vacía o falla.

## Permisos, claves e invalidación

La sesión y el estado/rol actuales se comprueban en PostgreSQL antes de leer
la caché. Los clientes mantienen la limitación a modelos y variantes activos
con stock, y no pueden pedir activo=false ni disponible=false.

Cada clave incluye una generación del catálogo y un hash de ID de usuario,
rol y todos los filtros efectivos: modelo, talla, color, activo, disponible,
limit y offset. Dos usuarios no comparten una respuesta, incluso con el mismo
rol. Se almacenan únicamente los campos públicos del catálogo, sin tokens,
contraseñas, cuentas, clientes comerciales, pedidos ni CSV. Esto reduce el
reaprovechamiento entre usuarios a cambio de una separación explícita.

Después de un commit válido se cambia la generación compartida al crear,
actualizar o desactivar productos; crear o desactivar variantes; reponer o
ajustar stock; crear pedidos o cancelarlos. Completar un pedido no modifica
el catálogo ni el stock y no invalida. Una operación rechazada o un commit
fallido no invalida. Las mutaciones usan siempre PostgreSQL, nunca la caché
para decidir stock o precios de compra.

Las respuestas antiguas dejan de ser accesibles y caducan por TTL; no se usa
FLUSHDB ni se enumeran todas las claves al modificar datos. La generación es
un identificador aleatorio: si Redis la pierde o expulsa, se crea una nueva.
Una lectura que carga datos mientras se invalida no los guarda bajo la nueva
generación. La caché no proporciona una transacción conjunta con PostgreSQL:
una petición ya en curso puede observar la instantánea anterior al cambio.

## Fallos y recuperación

Si falla la lectura o escritura Redis, el listado devuelve el resultado de
PostgreSQL. Un fallo de invalidación posterior al commit no debe convertir
una compra confirmada en error: se registra un aviso genérico y ese proceso
evita su caché durante el TTL. Otros procesos podrían seguir viendo una
respuesta anterior hasta que caduque (30 segundos con la configuración inicial).
No se garantiza invalidación inmediata durante una caída de Redis ni si otro
proceso escribe con la caché desactivada. Las modificaciones directas por SQL
tampoco ejecutan la invalidación: se reflejan al caducar la respuesta.
Para garantías más fuertes habrá que coordinar versiones o eventos persistentes
desde PostgreSQL. Esta limitación afecta al listado, no a la validación de compra.

El cliente compartido se cierra al apagar la aplicación. Al cambiar .env hay
que reiniciar Uvicorn, porque la configuración del cliente se conserva por proceso.

## Pruebas y comparación de consultas

Sin Redis, ejecutar:

```bash
python -m pytest app/tests/test_cache.py -q
```

Comprueba configuración, aciertos, expiración con reloj controlado, claves por
usuario/rol/filtros, fallos, generación perdida, carga concurrente con invalidación,
permisos HTTP, cambios confirmados, operaciones rechazadas y consultas SQL.
Un caso de expiración real se omite si no se activa el modo Redis real.

Con Redis de pruebas en 127.0.0.1:6380, desde Git Bash:

```bash
PHRENETIC_TEST_REAL_REDIS=1 python -m pytest app/tests/test_cache.py -q
```

En PowerShell:

```powershell
$env:PHRENETIC_TEST_REAL_REDIS='1'
try { python -m pytest app/tests/test_cache.py -q }
finally { Remove-Item Env:PHRENETIC_TEST_REAL_REDIS }
```

Las pruebas HTTP usan el Redis real y verifican expiración real y generación
compartida; los casos unitarios de fallos y reloj controlado conservan sus dobles.
Cada prueba real usa un prefijo UUID y elimina solo sus claves al terminar.
No se vacía Redis entero ni se usa el puerto de desarrollo. La suite normal
desactiva la caché del .env para evitar usar por accidente datos locales.
GitHub Actions configura una instancia Redis temporal exclusiva para estos casos.

## Fuentes oficiales

- [Redis en Docker](https://redis.io/docs/latest/operate/oss_and_stack/install/install-stack/docker/).
- [Cliente redis-py en PyPI](https://pypi.org/project/redis/8.2.0/).
- [Conexiones y tiempos de espera](https://redis.readthedocs.io/en/stable/connections.html).
- [SET, condiciones y caducidad](https://redis.io/docs/latest/commands/set/).
