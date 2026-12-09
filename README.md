# Phrenetic Shoes

**Demo académica: utiliza únicamente datos ficticios.** Las cuentas nuevas duran tres horas; después se eliminan con sus datos vinculados. El catálogo compartido y las cuentas permanentes se conservan. La elección de roles sirve para demostrar las funcionalidades.

Proyecto individual de **Iván Martínez Sánchez**, inspirado en el proyecto grupal
del Bootcamp de Inteligencia Artificial. API FastAPI e interfaz web para gestionar
clientes, catálogo, variantes, existencias y pedidos.

## Por dónde empezar

| Quiero… | Guía |
|---|---|
| Usar la tienda publicada | [Abrir Phrenetic Shoes](https://phrenetic-shoes.onrender.com/app/) · [Manual de uso](docs/manual-uso.md) |
| Instalar en Windows con PostgreSQL local | [Instalación local](#instalación-local-en-windows) |
| Ejecutar API, PostgreSQL y Redis con Docker | [Manual de Docker](docs/docker.md) |
| Conocer las operaciones y permisos | [Swagger y API](docs/api.md) · [Matriz de permisos](docs/permisos.md) |
| Ejecutar las pruebas | [Pruebas de API](docs/pruebas.md) · [Pruebas de navegador](e2e/README.md) |
| Consultar el despliegue y sus comprobaciones | [Guía de despliegue](docs/despliegue.md) · [Evidencias](docs/despliegue-evidencias.md) |
| Consultar el trabajo y los requisitos | [Tablero Kanban](https://github.com/users/ivanmartinezsanchez/projects/3) · [Enunciado](Enunciado/README.md) |

## Funciones disponibles

- Registro, acceso JWT, roles y doble factor del administrador. Las cuentas nuevas
  caducan a las tres horas y se eliminan con sus datos vinculados; las cuentas
  permanentes existentes se conservan.
- Clientes: consulta, alta, edición, desactivación y reactivación. Solo el
  administrador puede confirmar el borrado definitivo de una ficha, sus pedidos
  y su cuenta de rol cliente vinculada. Se protege la cuenta IvanMS.
- Catálogo y variantes: consulta, filtros, paginación, SKU automático, altas,
  edición de modelos y desactivación/reactivación según permisos.
- Existencias: reposiciones y ajustes con confirmación y stock no negativo.
- Pedidos: varias variantes, cantidad y precio histórico por línea, subtotales
  y total calculados; completar o cancelar, devolver stock una sola vez y exportar CSV.
- Actualizaciones WebSocket, caché Redis opcional y avisos de pedidos con reintentos.
  Los avisos de correo conservan el destinatario de pruebas; no son envíos abiertos
  a cualquier comprador.

La interfaz se adapta a escritorio, tablet y móvil. La sesión se guarda en memoria:
recargar la página requiere identificarse de nuevo. Los permisos se comprueban
también en la API.

## Catálogo y datos de ejemplo

Modelos **CristianVarela**, **WaveSound** y **MonicaOsmo**; tallas enteras 36–40;
colores verde, amarillo y rojo. Cada modelo tiene un precio común a sus variantes,
en EUR con IVA incluido. Los prefijos SKU son VAR, WAVE y MON; colores VER, AMA y ROJ.

El archivo local `002_datos_ejemplo.sql` carga dos clientes ficticios, tres modelos
y seis variantes; sus precios son 49,90 €, 69,90 € y 89,90 €. La carga cloud aprobada
contiene 45 variantes y precios propios: consultar las [evidencias de esa carga](docs/despliegue-evidencias.md#catálogo-de-demostración-autorizado).
Los datos de ejemplo no se vuelven a cargar ni se restablece el stock al arrancar.

## Instalación local en Windows

Requisitos del entorno local comprobado: Git, Python **3.12.10 de 64 bits** y
PostgreSQL **18.6** iniciado. Las dependencias Python están fijadas en
[requirements.txt](requirements.txt). Para el stack completo con Redis, puede
seguirse la ruta Docker en lugar de instalar los servicios por separado.

Desde la carpeta donde se guardará el proyecto:

```powershell
git clone https://github.com/ivanmartinezsanchez/Phrenetic_Shoes.git
cd Phrenetic_Shoes
py -3.12 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe -m pip check
```

En VS Code, seleccionar `.venv/Scripts/python.exe`. No es necesario activar el
entorno si se usa esa ruta. Si ya existe una copia, guardar primero los cambios
propios y actualizar desde `main` con `git pull --ff-only`; no volver a clonarla
en la misma carpeta.

### Configuración privada

Crear `.env` solo si aún no existe:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Completar allí DB_HOST, DB_PORT, DB_NAME=phrenetic_dev, DB_USER y DB_PASSWORD;
TEST_DATABASE_NAME debe ser phrenetic_test. Generar JWT_SECRET_KEY siguiendo la
[guía de autenticación](docs/autenticacion.md); el marcador de ejemplo no es válido.
No publicar contraseñas ni claves. Redis y los avisos se configuran según sus guías;
no conectar las pruebas a las bases o servicios publicados.

### Esquema y primera cuenta

La versión completa contiene **ocho tablas**: clientes, productos, variantes,
pedidos, detalles_pedido, usuarios, notificaciones y desafios_mfa.

Para una base nueva `phrenetic_dev`, el orden de preparación es:

1. `database/001_esquema.sql`: cinco tablas comerciales y SKU.
2. `database/002_datos_ejemplo.sql`: opcional, datos ficticios iniciales.
3. `database/004_usuarios.sql`: cuentas.
4. `database/005_cristianvarela.sql`: nombre y mapa SKU.
5. `database/006_notificaciones.sql`: avisos persistidos.
6. `database/007_reintentos_notificaciones.sql`: entrega y reintentos.
7. `database/008_cuentas_temporales_mfa.sql`: caducidad y desafíos de acceso.

`003_pruebas_restricciones.sql` es una comprobación opcional sobre los ejemplos,
no una ampliación del esquema. Ejecutar archivos completos y comprobar el destino
y el resultado de cada uno. Arrancar FastAPI no crea las tablas ni carga datos.

**Una base existente necesita revisar qué ampliaciones tiene**, respaldarla y
aplicar solo las que falten; no repetir 001, 002 ni los scripts no repetibles.
La [guía PostgreSQL](database/README.md) contiene el procedimiento completo con
pgAdmin, la alternativa PowerShell/psql y el diagnóstico de ampliaciones. Seguir
[Mantenimiento](docs/mantenimiento.md) para respaldo, recuperación y reversión.

No se incluyen cuentas ni contraseñas iniciales. Para crear una cuenta permanente,
seguir [Usuarios y primer administrador](docs/usuarios.md). La contraseña de acceso
a la tienda es distinta de DB_PASSWORD. Con MFA activo, configurar el correo antes
del acceso administrativo: [Autenticación](docs/autenticacion.md) y [Gmail API](docs/gmail-api.md).
El registro público permite elegir cliente, operador o administrador; crea cuentas
de tres horas. Solo el rol cliente crea una ficha comercial vinculada.

### Arranque y acceso

Desde la raíz, mantener abierta la terminal:

```powershell
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8011
```

- Interfaz: http://127.0.0.1:8011/app/
- Swagger: http://127.0.0.1:8011/docs
- OpenAPI: http://127.0.0.1:8011/openapi.json
- Salud HTTP: http://127.0.0.1:8011/health → `200` y `{"status":"ok"}`.

Ctrl+C detiene el servidor. `/health` comprueba HTTP, no la conexión a PostgreSQL
ni Redis. El login usa formulario; el administrador completa además el desafío
MFA. El botón Authorize de Swagger no completa por sí solo ese segundo paso.

## Pruebas y automatización

Preparar la base exclusiva de pruebas, distinta de desarrollo, desde la raíz:

```powershell
.venv/Scripts/python.exe -m app.db.prepare_tests
.venv/Scripts/python.exe -m pytest app/tests -q
```

Consultar [Pruebas](docs/pruebas.md) para Redis, aislamiento y resultados. Las
[pruebas e2e](e2e/README.md) requieren sus dependencias y Chromium, Docker activo
y activación explícita `--run-e2e`. Usan proyectos y datos temporales propios.

GitHub Actions ejecuta tres checks en las PR hacia main y al integrar:
**PostgreSQL y pytest**, **Docker y recorrido integrado**, y **Navegador, correo
aislado y MFA**. La [guía de CI](docs/ci-contenedores.md) explica cómo ver sus
resultados y descargar informes. La [PR #96](https://github.com/ivanmartinezsanchez/Phrenetic_Shoes/pull/96)
incorpora la comprobación e2e y pasó los tres checks antes de fusionarse.

## Docker y despliegue

- **Docker local:** API/interfaz en http://127.0.0.1:8013/app/, PostgreSQL y Redis
  separados de la instalación nativa. El trabajador de correo es opcional.
  Seguir el [manual Docker](docs/docker.md), incluida la preparación explícita del esquema.
- **Publicación actualizada el 9 de diciembre de 2026:** Render ejecuta
  API/interfaz; Neon aloja PostgreSQL y Upstash aporta Redis. Ver
  [despliegue](docs/despliegue.md) y [evidencias](docs/despliegue-evidencias.md).
  El commit de GitHub no identifica por sí solo la versión publicada: el despliegue
  es manual. Los planes gratuitos tienen límites y suspensión por inactividad.
- **Correo:** el código administrativo usa Gmail API en cloud. Los avisos de
  pedidos se han probado con Resend; la programación permanece desactivada según
  la comprobación registrada. Su activación requiere una decisión independiente.
- **Cuentas temporales:** limpieza activa en la revisión 1573197 de Render y
  programador independiente habilitado cada 15 minutos, sujeto a retrasos.
  Las permanentes, incluida IvanMS, quedan excluidas; ver [evidencias](docs/despliegue-evidencias.md#limpieza-temporal-publicada--9-de-diciembre-de-2026).

## Índice de documentación

| Área | Documentos |
|---|---|
| Uso e interfaz | [Manual por roles](docs/manual-uso.md), [interfaz](docs/interfaz.md), [clientes](docs/clientes.md), [catálogo](docs/productos.md), [variantes y stock](docs/variantes.md), [pedidos y CSV](docs/pedidos.md) |
| Acceso y permisos | [Usuarios](docs/usuarios.md), [autenticación](docs/autenticacion.md), [roles](docs/permisos.md), [Gmail API](docs/gmail-api.md) |
| Base de datos | [Instalación y SQL](database/README.md), [diagrama y diccionario](docs/modelo-datos/README.md) |
| API y arquitectura | [Guía técnica](docs/guia-tecnica.md), [Swagger](docs/api.md), [organización](docs/proyecto.md), [errores](docs/errores-http.md), [logging](docs/logging.md) |
| Caché, eventos y avisos | [Redis](docs/cache.md), [WebSocket](docs/websockets.md), [integración externa](docs/integracion-externa.md) |
| Verificación | [Pruebas y evidencias](docs/pruebas.md), [navegador](e2e/README.md), [nivel avanzado](docs/verificacion-avanzado.md), [revisión de todos los niveles](docs/verificacion-entrega.md), [CI](docs/ci-contenedores.md) |
| Aprendizaje y cierre | [Retrospectiva del autor](docs/retrospectiva.md), [guía de entrega v1.0.0](docs/entrega.md) |
| Operación | [Mantenimiento y recuperación](docs/mantenimiento.md), [Docker](docs/docker.md), [despliegue](docs/despliegue.md), [evidencias cloud](docs/despliegue-evidencias.md) |

El [diagrama y diccionario](docs/modelo-datos/README.md) representan las ocho tablas,
siete relaciones y 59 campos, incluidos avisos y desafíos MFA. El borrado de cuentas
temporales se describe en [su guía](docs/limpieza-temporales.md); no elimina datos
compartidos ni cuentas permanentes. La programación de limpieza cloud está activada en esta publicación; en otras
instalaciones se prepara por separado, además de publicar el código.

## Procedencia

Adaptado del trabajo de Carmen, Iván, Octavio y Valentina en
[proyect-crud-equipo3](https://github.com/carmenlareo/proyect-crud-equipo3).
El [enunciado de referencia](Enunciado/README.md) procede de Factoría F5 Madrid.
El desarrollo y el [tablero individual](https://github.com/users/ivanmartinezsanchez/projects/3)
corresponden a Iván Martínez Sánchez.
