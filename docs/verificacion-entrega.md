# Verificación de entrega — Phrenetic Shoes

Revisión del 9 de diciembre de 2026 para [#48](https://github.com/ivanmartinezsanchez/Phrenetic_Shoes/issues/48).
Fuente de requisitos: [enunciado conservado](../Enunciado/README.md).
Base revisada: `257aa6338afabf25130e89d3b4f039614e973cf1`.

## Resultado y alcance

Hay implementación y evidencia de los cuatro niveles técnicos. La entrega global
todavía no se declara cerrada: la [retrospectiva personal](retrospectiva.md) ya ha
sido aprobada por el autor e incorporada a esta rama; falta integrar la revisión
y publicar la versión de entrega, prevista en #29. Esta revisión tampoco sustituye una
auditoría exhaustiva de seguridad, accesibilidad ni capacidad de producción.

El proyecto es individual. Se conservan historias, prioridad, trabajo en curso,
PR y revisión del incremento en el [tablero](https://github.com/users/ivanmartinezsanchez/projects/3).
No se atribuyen al proyecto ceremonias de un equipo Scrum que no se han realizado.
El plazo de dos semanas del enunciado no se acredita solo mediante los tests;
debe contrastarse con el calendario de evaluación acordado.

## Matriz de los cuatro niveles

Las referencias #N remiten a las issues del repositorio. Los documentos enlazados
identifican implementación, comandos y casos; el estado Done por sí solo no es prueba.

| Nivel | Requisito y tarjetas | Evidencia verificable |
|---|---|---|
| Esencial | Tres tablas relacionadas; #2, #3, #6 | Ocho tablas, siete relaciones y 59 campos en [SQL](../database/README.md) y [ER/diccionario](modelo-datos/README.md). |
| Esencial | CRUD; #12–#24 | [Clientes](clientes.md), [productos](productos.md), [variantes/stock](variantes.md), [pedidos](pedidos.md); rutas y servicios en app/api y app/services. Bajas lógicas y transiciones de pedido según su contrato; borrado definitivo de clientes solo para administrador. |
| Esencial | Tests por endpoint; #9, #28 | [Suite](pruebas.md), app/tests y e2e; respuestas válidas, errores, permisos, rollback y concurrencia. Evidencia CI más abajo; no se afirma un porcentaje de cobertura no medido. |
| Esencial | Markdown y Kanban; #27 | [Índice de documentación](../README.md#índice-de-documentación), historias y PR en el tablero individual. [Retrospectiva aprobada por el autor](retrospectiva.md); cierre #29 pendiente. |
| Esencial | Variables sensibles; #5 | .env.example, app/config y [guía técnica](guia-tecnica.md); secretos reales fuera de Git. |
| Esencial | Logging y excepciones; #10, #11 | [Logging](logging.md), [errores HTTP](errores-http.md), test_logging.py y test_exceptions.py. |
| Medio | Cinco tablas o más | Ocho tablas comerciales y técnicas; [modelo](modelo-datos/README.md), app/models y pruebas de esquema. |
| Medio | Swagger; #4, #27 | [API](api.md), /docs y /openapi.json; test_main.py y test_frontend.py verifican contrato y operaciones. |
| Medio | Códigos HTTP | Validación, 401/403, inexistencia, conflictos y errores controlados en [errores](errores-http.md) y tests de cada recurso. |
| Medio | CSV; #26 | [Pedidos](pedidos.md), test_pedidos.py y recorrido de exportación en e2e; CSV filtrado y con todas las páginas. |
| Medio | Filtros/paginación; #13, #16, #25 | Contratos de clientes, catálogo y pedidos, pruebas API y navegador. |
| Avanzado | JWT; #32, #33 | [Autenticación](autenticacion.md), tests de login, tokens, caducidad y MFA. |
| Avanzado | Roles/permisos; #34 | [Permisos](permisos.md), test_permissions.py y recorridos de perfiles distintos. |
| Avanzado | Caché; #35 | [Redis](cache.md), test_cache.py con Redis real; invalidación tras escrituras. |
| Avanzado | WebSocket; #36, #37 | [Eventos](websockets.md), tests de autorización/origen y dos sesiones independientes de navegador. |
| Experto | Docker; #42, #43 | [Docker](docker.md), Dockerfile, compose.yaml y [CI](ci-contenedores.md); comprobación real en Actions. |
| Experto | Nube; #44, #45 | Render + Neon + Upstash: [despliegue](despliegue.md) y [evidencias](despliegue-evidencias.md). |
| Experto | Servicio externo; #40, #41 | [Avisos](integracion-externa.md), Gmail API para MFA y Resend para pedidos; recepción real y simulación aislada diferenciadas. |
| Experto | Interfaz; #38, #39 | [Interfaz](interfaz.md), frontend y 16 recorridos e2e de login, roles, gestión y errores. |

## Los seis entregables

| Entregable | Estado de esta revisión |
|---|---|
| ER | HTML responsive, SVG y diccionario en docs/modelo-datos; ocho entidades actuales. |
| Código | Repositorio GitHub con ramas, PR e historial; revisión base indicada arriba. |
| Swagger | [Publicado](https://phrenetic-shoes.onrender.com/docs) y comprobado también en entorno aislado. |
| Suite completa | API y navegadores en jobs distintos; resultados y omisiones explicados abajo. |
| Retrospectiva | [Documento del autor](retrospectiva.md), aprobado e incorporado a esta rama; pendiente de integración. El cierre de #29 sigue pendiente. |
| Kanban con historias | [Proyecto 3](https://github.com/users/ivanmartinezsanchez/projects/3); #48 en revisión y cierre #29 pendiente. |

## Evidencia por revisión

- [Tests de main: 48296065259](https://github.com/ivanmartinezsanchez/Phrenetic_Shoes/actions/runs/48296065259): éxito sobre `257aa6338afabf25130e89d3b4f039614e973cf1`; 1199 passed, 6 skipped en 28,42 s. No se convierte una omisión en prueba superada. El navegador se ejecuta por separado con --run-e2e.
- [Contenedores de main: 48296065286](https://github.com/ivanmartinezsanchez/Phrenetic_Shoes/actions/runs/48296065286): Docker y navegador correctos sobre la misma revisión `257aa6338afabf25130e89d3b4f039614e973cf1`; validación de resultados y limpieza correcta.
- [Contenedores de la PR #99: 48295077859](https://github.com/ivanmartinezsanchez/Phrenetic_Shoes/actions/runs/48295077859): Docker y navegador correctos sobre `3ca75f9416d45c6e209bb4806944c78e34bda323`, integrado mediante #99. El control de navegador exige 16 escenarios y limpieza correcta de los dos entornos.
- [Evidencias cloud](despliegue-evidencias.md): Render observado en `157319735c298df69cd7cf8006da17193e791b10`, PR #97; posteriores PR #98 y #99 son documentales. No se presenta la rama main como desplegada automáticamente.
- [Limpieza programada 48256402493](https://github.com/ivanmartinezsanchez/Phrenetic_Shoes/actions/runs/48256402493): ejecución schedule correcta. El ensayo autorizado de cuenta cliente y pedido comprobó rechazo tras caducar, borrado vinculado, devolución del stock y conservación de permanentes.
- [Pruebas](pruebas.md): instalación SQL nueva, respaldo/restauración aislados, restricciones, diagrama a diferentes anchos y límites de cada ensayo. Los resultados históricos conservan su fecha y tamaño de suite.

Los artefactos de Actions caducan según la retención del workflow. Los enlaces a
ejecuciones y comandos no garantizan conservación indefinida de capturas; para una
entrega académica se deben descargar únicamente los artefactos ficticios necesarios.

## Reproducir la demostración

1. Seguir la [guía técnica](guia-tecnica.md) con Python 3.12.10 y las dependencias fijadas. No copiar secretos de otra instalación.
2. Para una instalación nueva, seguir [database/README](../database/README.md); nunca ejecutar preparadores de tests ni restauraciones sobre desarrollo o cloud.
3. Seguir [Docker](docker.md) para arrancar una instalación propia. Comprobar /health, /docs y /app/.
4. Ejecutar los comandos de [pruebas](pruebas.md) contra su base exclusiva. Para la reproducción íntegra de navegador, instalar sus dependencias y seguir [e2e/README](../e2e/README.md), con --run-e2e. Este recorrido usa datos ficticios y limpia sus recursos.
5. En la web publicada, consultar catálogo y probar únicamente datos ficticios autorizados. Para operaciones destructivas o correos reales, acordar antes el caso y su limpieza; no lanzar toda la suite contra Render.
6. Contrastar el historial de Render con el commit que se quiere mostrar. Comprobar correo real por separado del buzón simulado, sin publicar códigos ni credenciales.

## Límites que debe conocer quien evalúa

- Los planes gratuitos pueden suspenderse o limitarse. El servicio web, PostgreSQL y Redis están separados; no hay garantía de disponibilidad continua.
- Resend está validado con destinatario de pruebas. El trabajador programado de avisos de pedidos sigue desactivado; la limpieza temporal usa otro programador, que sí está activo.
- Las cuentas nuevas duran tres horas y después se borran sus datos vinculados; las permanentes se conservan. El borrado periódico puede retrasarse.
- La elección pública de cualquier rol es una decisión expresa del propietario. Permite crear administradores temporales con amplios permisos; no equivale a una política comercial restrictiva.
- Precios compartidos por modelo; importes históricos por línea. Subtotal y total se calculan, no son columnas persistidas. No se han añadido pagos, transporte ni facturación fiscal.
- La restauración Neon 18.7 a PostgreSQL local 18.6 no quedó validada. Sí se comprobó en un destino Neon 18.7 aislado; roles y permisos se preparan aparte.

## Qué falta para cerrar

1. Revisar e integrar esta PR de #48 y enlazar su ejecución correcta. Hasta entonces esta revisión es trabajo en curso.
2. Integrar la retrospectiva aprobada junto con esta revisión. La preparación del documento de #29 se ha adelantado para verificar los seis entregables; el cierre de esa tarjeta y la publicación final van después de integrar #48.
3. Corregir el seguimiento #49: no dar por terminada la retrospectiva mediante una casilla conjunta de documentación y Kanban. Actualizar cada requisito con evidencia, no solo con tarjetas cerradas.
4. Publicar la versión de entrega con sus instrucciones y revisión exacta. Solo entonces declarar completa la entrega global.
