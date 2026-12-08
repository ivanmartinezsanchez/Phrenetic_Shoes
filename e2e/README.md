# Pruebas de navegador — #46

## Bloque 1: entorno aislado

Reutiliza la imagen y el esquema existentes. Cada ejecución copia solo el código
permitido a una carpeta temporal; no copia ni lee el .env ni los secretos Docker
del propietario. Genera credenciales nuevas, una imagen, proyecto Compose y
volumen exclusivos. PostgreSQL y Redis no publican puertos; la API solo escucha
en 127.0.0.1 con un puerto libre. No utiliza Neon, Upstash ni Render.

Con Docker Desktop arrancado y el entorno Python del proyecto activado, desde
la raíz del repositorio:

```powershell
python scripts/browser_environment.py
```

Comprueba HTTP, Swagger, PostgreSQL, permisos y Redis; después elimina únicamente
sus propios contenedores, volumen, imagen y carpeta temporal. El informe queda
en .docker/e2e-results/resultado.json, ignorado por Git.

Para mantener la API disponible mientras se revisa el navegador:

```powershell
python scripts/browser_environment.py --serve
```

Abre la URL local que imprime. Ctrl+C detiene la instancia y limpia sus recursos.
No se han creado cuentas ni productos automáticamente en este primer bloque.
Cualquier dato creado dentro de esa instancia será temporal y desaparecerá al
cerrarla. Un cierre forzado del proceso o de Windows puede impedir la limpieza;
el informe conserva el nombre del proyecto para revisar sus recursos, sin usar
comandos globales como docker system prune.

El MFA está desactivado SOLO en esta instancia aislada y los avisos de pedidos
están desactivados. No se proporcionan Gmail ni Resend ni se levantan trabajadores.
Esto permite preparar la interfaz sin correos reales; NO valida el recorrido MFA
ni la entrega de notificaciones. Ambos requieren un transporte de pruebas en el
siguiente bloque. El servidor publicado conserva sus controles de acceso.

## Bloque 2: primer recorrido de navegador

Instalar las dependencias adicionales y Chromium oficial desde la raíz:

```powershell
python -m pip install -r e2e/requirements.txt
python -m playwright install chromium
python -m pytest e2e --run-e2e -q --tb=short
```

La opción --run-e2e es obligatoria. El pytest normal omite estos casos y no
levanta Docker. El recorrido crea una cuenta de operador y un modelo/variante
ficticios por API solo para preparar datos. Después usa la interfaz real para
iniciar sesión, abrir y filtrar catálogo, comprobar precio/SKU y cerrar sesión.
Se repite a 1366, 768 y 375 píxeles. Otra prueba comprueba contraseña incorrecta.
Los datos viven exclusivamente en el volumen efímero y se eliminan al terminar.

Las capturas de éxito se guardan en .docker/e2e-results/catalogo-*.png; el informe
recoge resultados y limpieza. No se guardan contraseñas, tokens, sesiones,
trazas de red ni capturas del formulario con credenciales. No hay correos reales.

Se elige la biblioteca Playwright para Python 1.65.3 con fixtures pytest propias,
sin añadir el plugin ni Node: reutiliza el lenguaje y el entorno de pruebas.
TestClient sigue siendo útil para API, pero no ejecuta la interfaz JavaScript;
Selenium requeriría mantener otra integración de navegador para este alcance.
La dependencia está separada del requirements de producción y no entra en Docker.
Referencia: https://playwright.dev/python/docs/library

## Bloque 3: pedidos e importes

El mismo comando ejecuta seis casos: los cuatro anteriores y pedidos en
escritorio y móvil. La preparación crea clientes y otra variante ficticios.
La interfaz agrupa variantes repetidas, muestra subtotales/total, crea y cancela
el pedido. La API y el catálogo verifican el stock y el rechazo de una segunda
cancelación. Las capturas son pedido-detalle-1366.png y pedido-detalle-375.png.
Se respeta Retry-After: la ejecución puede tardar una ventana adicional de acceso.

## Bloque 4: stock insuficiente y permisos

El comando completo ejecuta once escenarios. Las pruebas nuevas comprueban
rechazo de cantidades excesivas y de un borrador cuyo stock cambió después,
sin pedido ni descuento parcial; el ajuste de prueba se restaura. Se comprueban
controles de interfaz y respuestas API para administrador, operador y cliente,
sin efectuar borrados. Las capturas de error son stock-rechazado-1366.png y
stock-rechazado-375.png. Los roles se prueban con MFA local desactivado; la
prueba de doble factor continúa pendiente. La suite respeta el límite real
de acceso y puede necesitar varias ventanas de espera.

## Bloque 5: paginación, filtros y CSV

El comando completo ejecuta trece escenarios. En escritorio y móvil se verifican
dos páginas, cambio de tamaño y filtros por cliente, estado y fechas. La descarga
desde la última página exporta las once coincidencias, excluyendo pedidos de
otro estado o ficha. Se comprueba BOM, cabeceras, columnas y nombre con coma.
Sin resultados se descarga solo la cabecera; limpiar filtros restaura el listado.

Los artefactos incluyen pedidos-filtrados-{ancho}.csv, pedidos-vacios-{ancho}.csv
y pedidos-pagina-2-{ancho}.png. El pedido pendiente de preparación se cancela
antes de retirar el volumen efímero. Los CSV contienen solo datos ficticios.

## Bloque 6: dos pantallas por WebSocket

La suite incluye catorce escenarios. Dos cuentas y contextos Chromium distintos
comprueban el mismo evento real de stock, actualización del catálogo y protección
de una confirmación abierta. El aviso pendiente permite recuperar datos al
cerrar el borrador sin enviarlo. Las reposiciones de prueba se revierten.
Capturas: websocket-emisor.png y websocket-observador.png. No se guardan frames
de autenticación ni trazas con tokens. Para ejecutar solo este caso:

```powershell
python -m pytest e2e/test_websocket_browser.py --run-e2e -q --tb=short
```

## Bloque 7: buzón temporal y doble factor

```powershell
python -m pytest e2e/test_mail_browser.py --run-e2e -q --tb=short
```

Esta ejecución crea otro proyecto Docker exclusivo, con PostgreSQL, Redis y un
buzón HTTP que conserva mensajes solo en memoria. `mail_runtime.py` se monta
únicamente en estos contenedores: no se incorpora a la imagen publicada.
Sustituye las funciones de transporte de MFA y Resend, conservando la generación
y verificación del código, las transacciones y el procesamiento de avisos reales
de la aplicación. No se cargan credenciales personales ni se contactan proveedores.
La red Docker permite acceder desde el equipo; no se presenta como una red sin
salida a Internet. El aislamiento del correo se realiza mediante los adaptadores,
el destino ficticio y las comprobaciones del entorno.

El navegador prueba el administrador con MFA obligatorio: no recibe token antes
de verificar, rechaza un código incorrecto, permite el correcto y rechaza su
reutilización. El buzón exige una credencial efímera. Los pedidos de este bloque
se crean y cancelan por HTTP; su recorrido visual está cubierto en el bloque 3.
Se verifican importe, destinatario, dos avisos distintos, devolución de stock y
una segunda pasada del trabajador sin duplicados.

No se prueban aquí SMTP, OAuth de Gmail, la API externa de Resend ni la llegada a
una bandeja real. Tampoco se reproduce en navegador la caducidad de cinco minutos;
se cubre por las pruebas existentes de MFA. No se guardan códigos ni tokens en
el informe, capturas, trazas o estado del navegador. La captura del administrador
se obtiene después de entrar. Los resultados se guardan en
`.docker/e2e-mail-results/resultado.json`, y el buzón desaparece al limpiar Docker.

## Bloque 8: ejecución preparada para GitHub Actions

El workflow Contenedores incluye el job independiente **Navegador, correo aislado
y MFA**, en Ubuntu 24.04 y Python 3.12.10. Se activa con PR hacia main, push a main
y ejecución manual. Instala e2e/requirements.txt y Chromium con sus dependencias
del sistema. Mantiene el job Docker existente y el workflow Tests de la API.

Para reproducir el recorrido desde la raíz:

```powershell
python -m pytest e2e app/tests/test_browser_environment.py app/tests/test_mail_sandbox.py app/tests/test_browser_ci_results.py app/tests/test_container_ci.py --run-e2e --e2e-output .docker/e2e-ci-results -q --tb=short
python scripts/check_browser_results.py --output .docker/e2e-ci-results
```

La opción --e2e-output coloca los resultados en standard/ y mail/. Si se omite,
se conservan las rutas locales descritas en los bloques anteriores. En Actions
se usa RUNNER_TEMP/phrenetic-browser-results, fuera del checkout y sin secretos
persistentes. El control final exige los informes de ambos entornos, al menos
14 escenarios generales y 2 de correo, todos superados y limpieza confirmada.
Una prueba omitida no cuenta como correcta. Si se reduce el alcance acordado,
hay que revisar explícitamente esos mínimos.

El job conserva siete días únicamente resultado.json, capturas PNG y CSV
ficticios, con rutas enumeradas. No sube el árbol del proyecto, .env, secretos,
trazas, grabaciones ni el buzón. La retención puede quedar limitada por la
configuración del repositorio. La limpieza normal ocurre en finally; una parada
forzada puede impedirlo y requiere consultar el informe. El runner de Actions
es temporal; no se ejecutan comandos de limpieza global.

Consultar GitHub → Actions → Contenedores → ejecución → Navegador, correo aislado
y MFA. El paquete navegador-{run_id}-{run_attempt} aparece en Artifacts. Los fallos
de instalación, tests o verificación dejan este check rojo, sin ocultarlos con
continue-on-error. Que la rama exija este check antes de fusionar depende de las
reglas de protección de GitHub, que este cambio no modifica.

Las comprobaciones locales no sustituyen la ejecución en GitHub. Antes de
fusionar la PR, verificar los checks de la API, Docker y navegador. #46 se
cierra después de integrar y verificar sus criterios.

Referencias: [Playwright en CI](https://playwright.dev/python/docs/ci),
[artefactos de Actions](https://docs.github.com/en/actions/tutorials/store-and-share-data).
