# Comprobar Docker en GitHub Actions (#43)

## Qué comprueba cada workflow

`Tests` conserva la suite completa con PostgreSQL y Redis exclusivos del runner.
`Contenedores` añade el check **Docker y recorrido integrado**, independiente de
la instalación de tu ordenador. Se ejecutan en PR hacia main, al integrar en main
y mediante Run workflow. No publican imágenes ni despliegan servicios en nube.

El segundo workflow no necesita credenciales de Gmail, Resend o PostgreSQL reales
ni secretos del repositorio. Genera credenciales efímeras para su propio Compose.
La suite habitual conserva su configuración CI existente.

## Recorrido automático

1. Descarga el código y prepara Python 3.12.10 y requirements.txt.
2. Copia solo los archivos de construcción, app, frontend y database a un directorio temporal; no copia .env ni .docker del usuario.
3. Genera una configuración ficticia y un nombre de proyecto, imagen y volumen únicos para la ejecución.
4. Construye la imagen y registra su ID, el commit del checkout y la revisión del evento de GitHub. En PR, el checkout predeterminado prueba la combinación preparada por GitHub con la rama base.
5. Arranca PostgreSQL y Redis, prepara explícitamente el esquema y espera los healthchecks, incluido MFA.
6. Ejecuta scripts/docker_smoke.py dentro de la imagen: usuario sin root, rol SQL limitado, ausencia de archivos privados, interfaz, Swagger, operaciones de tienda y WebSocket.
7. Prueba registro temporal y doble factor con SMTP sustituido. No se envían correos reales ni se consultan buzones.
8. Quita y recrea sus contenedores conservando su volumen. Comprueba los datos y repite la preparación sin perderlos.
9. En un bloque finally elimina únicamente su proyecto UUID, su volumen y su etiqueta de imagen. No actúa sobre phrenetic-shoes ni sus datos locales.
10. Escribe resultado.json. Un fallo devuelve un código distinto de cero y deja el check rojo; se guardan diagnósticos con secretos y JWT ocultos.

No se ejecuta la suite pytest completa dentro de la imagen de aplicación: los
tests no forman parte de esa imagen. La suite va en el workflow Tests; el
recorrido de integración verifica el artefacto Docker construido.

## Ver el resultado en GitHub

1. Abrir la PR y consultar Checks. Deben pasar **PostgreSQL y pytest** y **Docker y recorrido integrado**.
2. Si falla Docker, abrir Details y localizar la primera etapa fallida.
3. En Actions, abrir la ejecución de Contenedores y descargar el artefacto `contenedores-<ejecución>-<intento>`.
4. Leer resultado.json: status, checks terminados, revisión e imagen y resultado de limpieza. Si existe, diagnostico.log contiene las últimas líneas de los servicios.
5. Corregir el fallo antes de aprobar la PR. No se activa auto-merge ni se cambian las reglas de protección de main mediante este workflow.

Los informes se conservan siete días. No incluyen .env, secretos montados ni
volúmenes de datos. Una cancelación forzada o el agotamiento del tiempo del job
puede impedir finally; GitHub elimina la máquina temporal de la ejecución.
En una interrupción forzada local, consultar el nombre phrenetic-ci-UUID del
informe y revisar sus recursos antes de limpiarlos; no utilizar comandos globales
de borrado ni Docker prune para resolver una ejecución concreta.

## Ejecutarlo tú en local

Desde la raíz, con el entorno del proyecto activado y Docker funcionando:

```bash
python scripts/check_docker.py
```

Por defecto el informe queda en `.docker/ci-results/resultado.json`, ignorado
por Git. La ejecución usa otra base y volumen; no copia tu administrador ni
modifica la tienda de 8013 o PostgreSQL nativo. Necesita espacio para la imagen
y los datos temporales, y acceso a los registros de imágenes y dependencias.

Para escoger la carpeta de resultados:

```bash
python scripts/check_docker.py --output .docker/otra-comprobacion
```

Las pruebas rápidas del ejecutor no necesitan arrancar Docker:

```bash
python -m pytest app/tests/test_container_ci.py -q
```

## Archivos

| Archivo | Responsabilidad |
|---|---|
| .github/workflows/containers.yml | Job, instalación, ejecución e informe incluso si falla. |
| scripts/check_docker.py | Copia aislada, construcción, arranque, persistencia, diagnóstico y limpieza. |
| scripts/docker_smoke.py | Recorrido de tienda y MFA sobre la imagen construida. |
| app/tests/test_container_ci.py | Comprobaciones de exclusión de datos privados, redacción y fallos con limpieza. |

Las acciones se fijan por SHA, incluida la versión oficial v7.0.2 de
actions/upload-artifact. Las imágenes conservan los digests del Dockerfile y
Compose del proyecto. No se necesita un proveedor de pago para desplegar: esta
tarea comprueba contenedores, no realiza un despliegue. El uso de Actions queda
sujeto a las condiciones y límites vigentes de la cuenta.

## Estado de verificación

El ejecutor completo se ha probado localmente con Docker Desktop Linux: imagen,
salud de servicios, recorrido, MFA simulado, persistencia y limpieza correctos.
Las cuatro pruebas rápidas del ejecutor pasan. La primera ejecución real del nuevo workflow en GitHub también pasó en la
PR #89; su artefacto resultado.json acredita la revisión y el ID de imagen
probados y cleanup=passed. La suite habitual superó 1133 pruebas.

- [Recorrido Docker en GitHub](https://github.com/ivanmartinezsanchez/Phrenetic_Shoes/actions/runs/46527980644).
- [Suite PostgreSQL y pytest](https://github.com/ivanmartinezsanchez/Phrenetic_Shoes/actions/runs/46527980328).

Comprobar ambos checks de nuevo si la PR recibe cambios antes de integrarla.

Referencias: [orden de arranque y healthchecks de Compose](https://docs.docker.com/compose/how-tos/startup-order/),
[sintaxis de workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax),
[acción oficial de artefactos](https://github.com/actions/upload-artifact/releases/tag/v7.0.2).


## Navegador, correo aislado y MFA (#46)

Contenedores incorpora otro job con ese nombre, independiente de Docker y
recorrido integrado. Utiliza Python 3.12.10, Playwright fijado en
e2e/requirements.txt y Chromium. La instalación con --with-deps prepara las
bibliotecas necesarias en Ubuntu 24.04. Cada job tiene un límite de 20 minutos.
No se han añadido despliegues ni credenciales de servicios reales.

El job ejecuta los 16 escenarios y 17 protecciones del entorno. Las pruebas de
correo usan PostgreSQL real con un transporte simulado; no prueban proveedores
externos. El control scripts/check_browser_results.py exige ambos informes,
los mínimos de escenarios, todos superados y limpieza correcta. Los fallos no
se convierten en éxito. Las instrucciones reproducibles están en e2e/README.md.

Para consultar y descargar:

1. Abrir la PR y su pestaña Checks, o Actions → Contenedores.
2. Entrar en Navegador, correo aislado y MFA y revisar el paso que falle.
3. En el resumen de la ejecución, descargar navegador-{run_id}-{run_attempt}.
4. Consultar standard/resultado.json y mail/resultado.json, capturas y CSV ficticios.

La subida se intenta también cuando falla una prueba. Se enumeran archivos
permitidos; no se suben secretos, .env, buzones, trazas ni sesiones. Los artefactos
se solicitan por siete días. El job no depende de CI_POSTGRES_PASSWORD ni de los
secretos cloud; el workflow Tests conserva sus requisitos anteriores. Este cambio
no añade reglas de protección de main ni hace obligatorio el check por sí mismo.

Antes de integrar la PR, comprobar la ejecución en Ubuntu de GitHub: las pruebas
locales en Windows no la sustituyen. Mover #46 a Done después de la integración
y de verificar sus criterios de aceptación.
