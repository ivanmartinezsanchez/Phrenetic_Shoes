# Ejecutar PhreneticShoes con Docker (#42)

## Qué estamos construyendo

Docker empaqueta el código y sus dependencias en una imagen. Los contenedores
ejecutan esa imagen. Compose coordina los servicios y el volumen conserva los
datos cuando se recrean los contenedores.

| Servicio | Función | Acceso desde tu ordenador |
|---|---|---|
| api | FastAPI, Swagger e interfaz HTML/CSS/JS | http://127.0.0.1:8013/app/ |
| db | PostgreSQL 18.6 y base phrenetic_container | Solo red interna de Compose |
| redis | Caché y distribución de eventos WebSocket | Solo red interna de Compose |
| schema | Preparación explícita del esquema y permisos | Comando de una sola ejecución, perfil setup |
| worker | Proceso de correos con reintentos | Opcional, perfil mail; no arranca por defecto |

El PostgreSQL nativo, phrenetic_dev y la aplicación de 8011 siguen separados.
Este stack no copia sus usuarios, contraseñas, pedidos o productos. La primera
instalación Docker empieza sin datos comerciales ni cuentas de acceso.

La decisión es continuar con Docker Compose, requerido por la tarea y adecuado
para reproducir una aplicación individual local. Conservamos Python 3.12.10,
PostgreSQL 18.6, Redis 8.10 y requirements.txt. No añadimos otro servidor para el
frontend: ya lo sirve FastAPI. Una instalación nativa sigue siendo útil para
desarrollar, pero no satisface por sí sola la reproducción de servicios de esta
tarea. Kubernetes añadiría operación y configuración innecesarias aquí; se
reconsideraría con requisitos de despliegue y escala distintos.

El coste de esta comprobación es ejecución local; no se contrata alojamiento ni
se configura ningún servicio de nube. Las imágenes oficiales se fijan por
digest para reproducir lo probado. Una actualización de versiones requiere
reconstrucción y nueva validación, no cambiar a latest sin revisar.

## Requisitos

En Windows, Docker Desktop con motor Linux funcionando. Si no está instalado,
seguir [instalación oficial](https://docs.docker.com/desktop/setup/install/windows-install/)
y sus requisitos de WSL 2. Revisar las condiciones de Docker Desktop para el
uso correspondiente. En Linux puede utilizarse Docker Engine con Compose.

En el equipo de esta entrega se comprobó Docker Engine 29.9.2 y Compose 5.6.1.
Se usa el comando `docker compose`, sin guion. También necesitas Python para
generar la configuración local; puedes usar el .venv del proyecto. Comprobar:

```bash
docker version
docker compose version
python --version
```

Estar situado en la raíz de Phrenetic_Shoes, donde aparecen Dockerfile y
compose.yaml. No ejecutar estos comandos desde otra carpeta de proyectos.

## Primer arranque, paso a paso

### 1. Generar la configuración local

```bash
python -m app.container_setup
```

Crea `.env.compose` con el puerto y los orígenes permitidos, y tres archivos
aleatorios en `.docker/secrets/`: contraseña de PostgreSQL Docker, contraseña
del usuario de aplicación y clave JWT Docker. No reutiliza contraseñas nativas
ni sobrescribe los archivos si vuelves a ejecutar el comando.

Estos archivos se ignoran en Git y en el contexto de construcción. No enviarlos
por chat ni copiarlos al repositorio. El directorio del host se restringe donde
el sistema admite permisos POSIX; proteger también la cuenta y permisos del
ordenador. Compose monta los secretos por servicio: no es un almacén cifrado
de claves en el host. La clave real de Resend sigue únicamente en tu .env.

### 2. Comprobar y construir

```bash
docker compose --env-file .env.compose config --quiet
docker compose --env-file .env.compose build
```

El primer comando valida la configuración sin mostrarla. El segundo construye
la imagen con las versiones fijadas. La primera vez descarga imágenes y
dependencias; las siguientes pueden aprovechar la caché de Docker.

### 3. Arrancar PostgreSQL y Redis

```bash
docker compose --env-file .env.compose up -d db redis
```

`-d` los deja en segundo plano. No se publican sus puertos en el host, por lo
que no colisionan con PostgreSQL nativo ni los Redis de compose.redis.yml.
Los healthchecks esperan a que los procesos estén preparados.

### 4. Preparar el esquema expresamente

```bash
docker compose --env-file .env.compose --profile setup run --rm schema
```

Este servicio se conecta solo a db/phrenetic_container como administrador de
ese contenedor. Aplica los scripts necesarios, conserva una instalación
existente compatible y crea o configura phrenetic_app como usuario sin
administración. Concede lectura/escritura de tablas y uso de secuencias, pero
no creación de bases, roles o tablas permanentes. No ejecuta datos de ejemplo ni pruebas
de restricciones. No crea usuarios comerciales.

`--rm` elimina el contenedor de ese comando al terminar, no la base ni su
volumen. La API nunca crea tablas al arrancar. Si cambian las migraciones,
detener trabajadores, revisar los cambios y volver a preparar expresamente
antes de ejecutar la versión nueva. No dar por hecho que todas las migraciones
futuras podrán ejecutarse sin revisión.

### 5. Arrancar la aplicación

```bash
docker compose --env-file .env.compose up -d --wait api
docker compose --env-file .env.compose ps
```

La API espera servicios sanos. Su healthcheck comprueba respuesta HTTP, esquema
PostgreSQL y Redis. Abrir:

- Interfaz: http://127.0.0.1:8013/app/
- Swagger: http://127.0.0.1:8013/docs
- Liveness HTTP: http://127.0.0.1:8013/health

El endpoint /health por sí solo comprueba HTTP; la comprobación Docker es más
amplia. El puerto solo se enlaza a 127.0.0.1, no a toda la red.

### 6. Crear tu administrador en la base Docker

```bash
docker compose --env-file .env.compose run --rm api python -m app.commands.crear_admin
```

Ejecutarlo en una terminal interactiva. Introducir nombre, correo y contraseña
de 15 a 128 caracteres; se pide dos veces y se guarda solo el hash en PostgreSQL.
El comando muestra phrenetic_container como destino. No introducir la
contraseña como argumento ni en este documento. Al entrar en la interfaz, usar
la cuenta recién creada, no una cuenta del PostgreSQL nativo.

Se usa `run` para que el proceso cargue los secretos mediante el entrypoint.
`exec python ...` no ejecuta ese entrypoint: no sustituirlo sin cargar los
secretos. El comando no publica otro puerto ni arranca un segundo servidor.

Después puedes registrar clientes y modelos desde la interfaz. No se cargan
datos ficticios automáticamente en el stack que vas a utilizar.

## Reiniciar y conservar los datos

```bash
docker compose --env-file .env.compose stop
docker compose --env-file .env.compose up -d --wait db redis api
```

También puedes quitar y recrear contenedores conservando el volumen:

```bash
docker compose --env-file .env.compose down
docker compose --env-file .env.compose up -d --wait db redis api
```

Los datos están en el volumen db_data, cuyo nombre incluye el proyecto Compose.
Para PostgreSQL 18 se monta `/var/lib/postgresql`. Redis no es la fuente de
verdad y no necesita persistencia: las vistas recuperan datos mediante la API.

**No añadir `--volumes` ni `-v` a down si quieres conservar la base.** Esas
opciones eliminan el volumen y sus datos. Tampoco borrar o regenerar secretos
de una instalación existente: primero revisar un procedimiento de rotación.

La persistencia no sustituye una copia de seguridad. Conservar el volumen y
sus credenciales; un cambio de máquina requiere exportar y restaurar los datos.

## Correo opcional: no activado en esta entrega

El perfil mail no se inicia por defecto y el registro de avisos Docker también
permanece desactivado. Para probarlo conscientemente:

1. Tener RESEND_API_KEY y NOTIFICATIONS_TEST_TO en tu .env privado.
2. Cambiar DOCKER_NOTIFICATIONS_ENABLED a true en .env.compose.
3. Recrear API y arrancar worker leyendo ambos archivos:

```bash
docker compose --env-file .env --env-file .env.compose --profile mail up -d api worker
```

Este comando sí habilita correos al destinatario de pruebas. La API registra el
aviso, pero no recibe la clave Resend. Solo worker monta ese secreto, obtenido
del entorno de Compose sin copiarlo a la imagen ni a otro archivo del proyecto.
El trabajador usa el calendario, las reservas y el máximo de intentos de #41.

Para detener envíos: parar worker, poner la opción a false y recrear API. No
eliminar avisos para detenerlos. Los mensajes conservan su estado en PostgreSQL.
Consultar [la guía de correos](integracion-externa.md) antes de activarlo.

## Qué cambia cada archivo

- Dockerfile: construye ruedas de las dependencias y una imagen de ejecución
  sin herramientas de compilación añadidas. Corre con UID/GID 10001, no root.
- .dockerignore: permite únicamente el código, frontend, requirements y scripts
  de esquema necesarios; excluye tests, claves y configuración local.
- compose.yaml: define servicios, secretos, volumen, puertos y dependencias.
- app/container_setup.py: genera configuración local sin sobrescribirla.
- app/container_entrypoint.py: carga los secretos montados y ejecuta el comando;
  las señales llegan al proceso mediante exec.
- app/container_health.py: comprueba la disponibilidad real del stack.
- app/db/schema.py: preparación compartida y explícita del esquema.
- app/db/prepare_container.py: restringe el destino Docker y configura permisos.
- app/db/prepare_tests.py: mantiene la preparación exclusiva de phrenetic_test.

API y preparación se ejecutan con sistema de archivos de solo lectura y /tmp temporal.
El trabajador opcional admite escritura para que Compose materialice el secreto
de origen environment; su usuario no puede modificar el código, que pertenece a
root. No monta carpetas de trabajo del host para escritura. Todos los procesos
de aplicación se ejecutan
sin capacidades Linux adicionales y sin elevar privilegios. No se copia el
árbol de trabajo como un volumen modificable del contenedor. Para cambiar
código hay que reconstruir y recrear API; el volumen de datos permanece.

## Comprobar y resolver problemas

```bash
docker compose --env-file .env.compose ps
docker compose --env-file .env.compose logs --tail 50 api
docker compose --env-file .env.compose logs --tail 50 db
```

- Si Docker no conecta, abrir Docker Desktop y esperar al motor Linux.
- Si falta .env.compose o un secreto, ejecutar container_setup desde la raíz.
  No sobrescribir secretos existentes para intentar arreglar una contraseña.
- Si API no está sana, comprobar primero que schema terminó correctamente.
- Si 8013 está ocupado, cambiar DOCKER_HTTP_PORT y los orígenes del mismo puerto
  en DOCKER_WS_ALLOWED_ORIGINS; recrear API. Cambiar solo el puerto puede impedir
  conectar los eventos WebSocket.
- Si no puedes entrar, crear una cuenta en la base Docker. Las cuentas nativas
  pertenecen a otra base.
- No publicar logs o configuraciones que contengan datos privados.

## Fuentes y comprobaciones

Fuentes oficiales consultadas el 29 de noviembre de 2026:
[Python](https://hub.docker.com/_/python),
[PostgreSQL](https://hub.docker.com/_/postgres),
[healthchecks y dependencias](https://docs.docker.com/compose/how-tos/startup-order/),
[secretos](https://docs.docker.com/compose/how-tos/use-secrets/).

La comprobación local utiliza una copia sin .env ni secretos personales, un
nombre de proyecto Compose UUID y volumen propios. Verifica instalación,
recorrido funcional, persistencia al recrear contenedores y preparación
repetida. Los recursos de esa prueba se eliminan por su nombre exclusivo; el
stack normal y PostgreSQL nativo permanecen separados. La automatización de
contenedores en GitHub Actions corresponde a #43, no a esta entrega local.


Validación inicial anterior a la integración de MFA: **1112 pruebas superadas** con PostgreSQL y Redis
reales, sin omisiones; pip check y diff correctos. La prueba de copia limpia
construyó la imagen, preparó el esquema, verificó usuario no-root y permisos de
aplicación, login, interfaz, Swagger, cliente, catálogo, pedido, cancelación,
devolución de stock, reactivación y WebSocket con Redis. También comprobó datos
conservados tras down/up y preparación repetida. El trabajador opcional procesó
cero avisos con una clave ficticia. No se enviaron correos reales.
Los contenedores y el volumen del proyecto UUID de pruebas fueron eliminados;
el stack normal permanece disponible en 8013, sin cuentas ni datos ficticios.


## Doble factor y cuentas temporales después de #86

El esquema compartido incorpora 008: caducidad de cuentas y desafíos MFA. Volver
a ejecutar el servicio schema antes de arrancar la API nueva; es una operación
explícita sobre phrenetic_container. Las cuentas existentes de ese volumen
conservan NULL en fecha_expiracion y siguen permanentes.

container_setup prepara también .docker/secrets/mfa_smtp_password a partir del
.env local si existe. Ese archivo privado se monta solo en api, permanece fuera
de Git y de la imagen y no se sobrescribe al repetir la preparación. El remitente
se guarda en DOCKER_MFA_SMTP_USER en .env.compose. DOCKER_MFA_REQUIRED=true deja
activado el segundo factor. La API sigue ejecutándose con archivos de solo lectura.
Si falta la configuración SMTP, el resto del stack puede arrancar, pero el
acceso administrativo devuelve 503 hasta configurar el correo.

Una instalación nueva no tiene tu administrador nativo: crearlo con el comando
interactivo descrito en el paso 6. El correo de esa cuenta recibe el código.
Registrar cuentas desde la web crea usuarios de tres horas, cualquiera que sea
el rol elegido; el alta local por comando sigue siendo permanente.

Una rotación exige actualizar conscientemente el archivo montado y recrear API;
no regenerar los demás secretos ni el volumen para cambiar una credencial SMTP.
Las pruebas Docker usan credenciales ficticias y no envían correos reales.


## Verificación de Docker integrado con MFA

1128 pruebas de la suite general superadas; el caso opcional de Redis real se
ejecutó aparte y también pasó: 1129 casos comprobados en total. pip check y diff
sin errores. La copia limpia volvió a construir y preparar una base vacía, y
verificó registro administrativo temporal, desafío sin JWT, destinatario propio,
código correcto, uso único y bloqueo al caducar, con SMTP simulado. Se conservaron
los datos tras recrear contenedores y repetir schema. Los recursos UUID de esa
prueba se eliminaron. El stack local de 8013 se actualizó conservando su volumen,
con migración 008 y MFA configurado; no se copiaron cuentas ni datos nativos y
no se enviaron correos reales durante esta comprobación Docker.

Comprobación manual posterior: el propietario creó su administrador permanente en phrenetic_container y confirmó acceso desde la interfaz de 8013 con el código recibido por correo. Esta prueba real es distinta del recorrido automatizado con SMTP simulado. No se copiaron las cuentas nativas.
