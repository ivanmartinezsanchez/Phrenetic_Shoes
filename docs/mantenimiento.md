# Manual de mantenimiento y recuperación

## 1. Identificar qué se va a mantener

Antes de escribir o restaurar, anotar instalación, base, versión PostgreSQL,
revisión del código y responsable. No basta con que una conexión funcione.

| Entorno | Base habitual | Configuración |
|---|---|---|
| Desarrollo local | phrenetic_dev | .env privado de la raíz |
| Tests API | phrenetic_test | Preparación exclusiva de tests |
| Docker normal | phrenetic_container | .env.compose y secretos locales de Compose |
| Cloud | phrenetic_cloud | Variables privadas de los proveedores |

En Query Tool o psql, comprobar:

```sql
SELECT current_database(), current_user, version();
```

En la raíz del código:

```powershell
git status --short --branch
git rev-parse HEAD
.venv/Scripts/python.exe --version
.venv/Scripts/python.exe -m pip check
```

requirements.txt, e2e/requirements.txt, Dockerfile y compose.yaml son las
referencias de versiones fijadas. El entorno local comprobado usa Python 3.12.10
y PostgreSQL 18.6; Neon se observó en 18.7. Una fusión en main no despliega por sí
sola en Render: verificar por separado el commit publicado.

## 2. Qué debe conservar un respaldo

Guardar el archivo fuera del repositorio y de los artefactos públicos: incluye
clientes, hashes y estados de avisos. Protegerlo como datos privados. Conservar
fecha, origen, versión de servidor/herramientas, revisión del código y suma SHA256
para identificarlo. La suma comprueba integridad del archivo, no recuperabilidad.

pg_dump en formato custom copia una base y se recupera con pg_restore. Los roles
globales no forman parte de ese respaldo; registrar aparte cómo preparar los
roles limitados. No copiar contraseñas a un documento. La configuración de JWT,
OAuth y otros proveedores también debe recuperarse por su canal privado: no está
incluida por guardar las tablas.

Un respaldo no equivale a recuperación continua ni protege por sí solo todos los
cambios posteriores. Para comparar recuentos con el origen, detener escrituras
durante la comprobación o documentar que el origen siguió cambiando.

## 3. Respaldo local con PowerShell

Estos comandos son para PostgreSQL nativo local. Ajustar la ruta del programa y
el usuario si la instalación difiere. Introducir la contraseña solo cuando la
solicite la herramienta, no como argumento ni URL.

```powershell
$pgBin = 'C:\Program Files\PostgreSQL\18\bin'
$backupDir = Join-Path $env:USERPROFILE 'PhreneticBackups'
New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$dumpPath = Join-Path $backupDir "phrenetic-dev-$stamp.dump"
& "$pgBin/pg_dump.exe" --version
& "$pgBin/pg_dump.exe" -h localhost -p 5432 -U postgres -W -d phrenetic_dev -Fc --file $dumpPath
if ($LASTEXITCODE -ne 0) { throw 'El respaldo falló; no darlo por válido.' }
Get-FileHash -LiteralPath $dumpPath -Algorithm SHA256
& "$pgBin/pg_restore.exe" --list $dumpPath
if ($LASTEXITCODE -ne 0) { throw 'No se pudo leer el archivo de respaldo.' }
```

`-Fc` elige formato custom y `--file` escribe el archivo directamente. No canalizar
la salida binaria con `>` en PowerShell. Que pg_restore pueda listar el archivo
no prueba todavía que sus datos se restauren correctamente.

En pgAdmin: seleccionar la base → Backup → elegir archivo privado y formato
Custom; incluir esquema, datos y objetos posteriores a datos. Revisar el estado
y el registro de la operación. Para este proyecto, copiar solo filas no recupera
funciones, triggers, restricciones ni secuencias.

## 4. Restaurar en otra base local

Usar las variables del apartado anterior con el respaldo elegido. El nombre se
genera para una base nueva; no usar phrenetic_dev, phrenetic_test ni phrenetic_cloud.

```powershell
$restoreName = 'phrenetic_restore_' + [guid]::NewGuid().ToString('N').Substring(0,12)
& "$pgBin/createdb.exe" -h localhost -p 5432 -U postgres -W --template=template0 $restoreName
if ($LASTEXITCODE -ne 0) { throw 'No se creó la base aislada; detener.' }
& "$pgBin/pg_restore.exe" -h localhost -p 5432 -U postgres -W --dbname $restoreName --no-owner --no-acl --single-transaction --exit-on-error $dumpPath
if ($LASTEXITCODE -ne 0) { throw 'La restauración falló; no conectar la aplicación.' }
& "$pgBin/psql.exe" -X -W -h localhost -p 5432 -U postgres -d $restoreName -c 'SELECT current_database(), version();'
```

--single-transaction revierte esa restauración si falla, no borra la base creada.
No se usa --create, porque podría elegir el nombre guardado en el archivo, ni
--clean, porque esta recuperación se dirige a una base nueva. --no-owner y
--no-acl omiten propietarios y permisos originales: preparar y comprobar los
roles antes de convertir una recuperación en destino de la aplicación.

En pgAdmin, crear primero una base nueva con template0 y abrir Restore desde esa
base. Elegir el archivo Custom, comprobar el destino y habilitar transacción
única/salida ante error, sin restaurar propietarios o privilegios cuando se
quieran preparar aparte. Si la interfaz no expone esas opciones, usar el comando
explícito anterior. No ensayar sobre la única copia en uso.

## 5. Respaldo y restauración en el Docker del proyecto

Desde la raíz, con el Compose normal y su db arrancada. No usar estos comandos
para Neon ni para un proyecto e2e UUID. Mantener el servicio db; detener API y
worker si se quiere una comparación sin escrituras. No ejecutar down --volumes.

```powershell
$backupDir = Join-Path $env:USERPROFILE 'PhreneticBackups'
New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
$dumpName = 'phrenetic-docker-' + [guid]::NewGuid().ToString('N') + '.dump'
$containerDump = '/tmp/' + $dumpName
$dumpPath = Join-Path $backupDir $dumpName
docker compose --env-file .env.compose exec -T db pg_dump -U postgres -d phrenetic_container -Fc --file $containerDump
if ($LASTEXITCODE -ne 0) { throw 'Falló el respaldo Docker.' }
docker compose --env-file .env.compose cp "db:$containerDump" $dumpPath
if ($LASTEXITCODE -ne 0) { throw 'No se copió el respaldo privado al equipo.' }
Get-FileHash -LiteralPath $dumpPath -Algorithm SHA256
$restoreName = 'phrenetic_restore_' + [guid]::NewGuid().ToString('N').Substring(0,12)
docker compose --env-file .env.compose exec -T db createdb -U postgres --template=template0 $restoreName
if ($LASTEXITCODE -ne 0) { throw 'No se creó la base de comprobación.' }
docker compose --env-file .env.compose exec -T db pg_restore -U postgres --dbname $restoreName --no-owner --no-acl --single-transaction --exit-on-error $containerDump
if ($LASTEXITCODE -ne 0) { throw 'La restauración Docker falló.' }
docker compose --env-file .env.compose exec -T db psql -X -U postgres -d $restoreName -c 'SELECT current_database(), version();'
```

El archivo del host queda fuera del repositorio. La copia temporal del contenedor
y la base de comprobación se conservan hasta que se revisen y autorice su limpieza.
Estas instrucciones no cambian DB_NAME de la API. Restaurar no incluye volver a
conceder los permisos limitados, al usar --no-acl.

## 6. Validar la restauración

Abrir únicamente la base restaurada y comparar con la evidencia del respaldo:

1. Ocho tablas y sus recuentos, mediante la consulta de [instalación SQL](../database/README.md#instalación-completa-con-pgadmin).
2. Columnas, tipos, nulabilidad, claves, restricciones e índices.
3. Funciones/triggers de SKU y preservación de mensajes; secuencias y sus valores.
4. Restricciones comerciales con datos ficticios en transacciones revertidas:
   SKU único, stock no negativo, talla, color, claves foráneas, roles y estados.
5. Acceso con el rol de ejecución limitado, no solo con el propietario del respaldo.
6. Si se ensaya API, usar una configuración separada, sin correos reales ni cambios
   en los servicios en uso. No conectar phrenetic_test a la copia de datos reales.

No arrancar un trabajador sobre una restauración sin revisar los avisos: algunos
mensajes podrían haber salido después del respaldo. Conciliar estados con el
proveedor y la ventana de idempotencia antes de permitir reenvíos.

La restauración cloud ya registrada se comprobó en Neon 18.7 aislado, pero falló
el ensayo en PostgreSQL local 18.6 por pg_attver. No se garantiza bajar esa copia
a 18.6 ni se recomienda editar el dump para ocultar el error. Usar un destino
compatible y revisar la versión de pg_dump/pg_restore. Consultar las
[evidencias concretas](despliegue-evidencias.md#respaldo-y-restauración-comprobados).
Para cloud, usar conexión directa y TLS verificado según la [guía](despliegue.md).
Los comandos localhost de este manual no son una receta de restauración en Neon.

## 7. Actualizar código y esquema

1. Guardar cambios locales y anotar commit y configuración privada actual.
2. Respaldar y probar recuperación. Planificar una parada de escrituras y correo.
3. Revisar los SQL de la entrega; aplicar solo ampliaciones faltantes siguiendo
   [actualización](../database/README.md#actualizar-una-base-existente).
4. Actualizar dependencias/imagen y arrancar la revisión compatible. En Docker,
   seguir build, schema y arranque de [su manual](docker.md); no eliminar el volumen.
5. Verificar login/MFA, catálogo, permisos y un recorrido ficticio autorizado de
   pedido/cancelación. Revisar stock, errores y datos que debían conservarse.
6. Reactivar el envío solo después de comprobar estados pendientes y configuración.
   La variable del programador y la producción de avisos en API son independientes.

## 8. Revertir una entrega

Primero decidir si falla el código o si hay datos/esquema incompatibles. Volver a
una imagen anterior no revierte SQL, pedidos ni correos enviados.

Para un commit ordinario de código, una PR de reversión conserva la trazabilidad:

```powershell
git status --short --branch
# Continuar solo con cambios propios guardados y main actualizado.
git switch -c fix/revert-release
# Sustituir COMMIT_A_REVERTIR por la revisión revisada; no ejecutar literalmente.
git revert COMMIT_A_REVERTIR
```

Para un commit de fusión, no usar esa orden sin elegir el padre correcto: revisar
el caso y preparar la reversión de la PR explícitamente. Ejecutar los checks y
revisar el diff antes de publicar o integrar. En Render, desplegar manualmente
la revisión compatible y comprobar cuál quedó publicada.

Si la estructura nueva es aditiva y el código anterior sigue siendo compatible,
puede conservarse la base. Si no lo es, preparar recuperación aislada y validar
antes de cambiar el destino. Un respaldo anterior pierde los cambios posteriores:
decidir qué recuperar y cómo conciliar pedidos, stock y correos. No existen
migraciones inversas automáticas ni una recuperación de datos sin pérdida garantizada.

## 9. Estado de validación y fuentes

Estas instrucciones se han contrastado con los archivos del proyecto y las
opciones oficiales. El ensayo aislado de #47 instaló los SQL en PostgreSQL 18.6 Docker y restauró
un respaldo custom en otra base del mismo servidor. Se contrastaron datos y
objetos y se probaron restricciones. Los ejemplos PowerShell tienen sintaxis
validada; no se han ejecutado contra PostgreSQL nativo ni contra cloud durante
esta entrega. Las evidencias cloud anteriores siguen
limitadas a lo que registra su documento.

Referencias: [pg_dump 18](https://www.postgresql.org/docs/18/app-pgdump.html),
[pg_restore 18](https://www.postgresql.org/docs/18/app-pgrestore.html),
[recuperación por dump](https://www.postgresql.org/docs/18/backup-dump.html),
[Backup de pgAdmin](https://www.pgadmin.org/docs/pgadmin4/latest/backup_dialog.html) y
[Restore de pgAdmin](https://www.pgadmin.org/docs/pgadmin4/latest/restore_dialog.html).
