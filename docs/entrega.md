# Entrega v1.0.0 — Phrenetic Shoes

Preparación de la primera versión de entrega, 9 de diciembre de 2026 (#29).
La etiqueta y la publicación v1.0.0 están pendientes de aprobación; el contenido
de esta rama no constituye por sí solo una release publicada.

## Qué incluye

Gestión de clientes, catálogo, variantes y stock, pedidos multivariante con precio
histórico, subtotales y total calculados, cancelación con devolución única de stock,
filtros, paginación y CSV. Incluye JWT, permisos por rol, MFA administrativo,
caché Redis, WebSocket, notificaciones con reintentos, interfaz responsive,
contenedores Docker y despliegue documentado en servicios gratuitos.

Las cuentas nuevas son temporales de tres horas. La limpieza elimina sus datos
vinculados; conserva cuentas permanentes, incluida IvanMS, y datos compartidos.

## Los seis entregables

| Entregable | Dónde revisarlo |
|---|---|
| Diagrama ER | [HTML, SVG y diccionario](modelo-datos/README.md): ocho tablas, siete relaciones y 59 campos. |
| Código fuente | [Repositorio](https://github.com/ivanmartinezsanchez/Phrenetic_Shoes); la etiqueta de la release identificará el commit exacto. |
| Swagger | [Web publicada](https://phrenetic-shoes.onrender.com/docs) y [contrato documentado](api.md). |
| Pruebas | [Guía](pruebas.md), [navegador](../e2e/README.md) y resultados de referencia indicados abajo. |
| Retrospectiva | [Documento aprobado por el autor](retrospectiva.md). |
| Kanban | [Tablero individual](https://github.com/users/ivanmartinezsanchez/projects/3), con historias y PR. |

La [matriz de requisitos](verificacion-entrega.md) relaciona los cuatro niveles
con sus evidencias y registra los límites. El trabajo es individual; no se
atribuyen ceremonias Scrum de equipo ni se certifica aquí un plazo académico.

## Abrir o instalar

- Web: https://phrenetic-shoes.onrender.com/app/
- Salud: https://phrenetic-shoes.onrender.com/health
- Uso y perfiles: [manual de uso](manual-uso.md).
- Windows/Python 3.12.10: [instalación desde la raíz](../README.md#instalación-local-en-windows), dependencias fijadas en requirements.txt y [SQL](../database/README.md).
- Docker: [manual](docker.md), con preparación explícita del esquema.
- Configuración y arquitectura: [guía técnica](guia-tecnica.md).

Usar una configuración propia a partir de .env.example. No copiar credenciales
ni bases de otros entornos. Una instalación nueva no contiene la cuenta privada
IvanMS ni sus credenciales. La creación del administrador se explica en la guía
de [usuarios](usuarios.md). Nunca restaurar un respaldo ni preparar tests sobre
una base existente sin comprobar el destino.

## Demostración recomendada

1. Abrir la interfaz y consultar catálogo según el perfil; revisar los filtros de modelo, talla y color.
2. Con una cuenta autorizada, crear una ficha ficticia y un pedido con dos variantes. Comprobar cantidades, precio histórico, subtotal por línea y total.
3. Cancelar ese pedido y comprobar la devolución del stock una sola vez. No usar clientes ni pedidos reales para la demostración.
4. Consultar el pedido mediante filtros y exportar CSV; revisar los eventos de actividad entre sesiones autorizadas.
5. Para demostrar errores, roles, MFA y correo sin envíos reales, ejecutar el recorrido aislado de e2e siguiendo su guía. Los datos se eliminan al terminar.

El registro en la aplicación publicada crea cuentas temporales; sus datos
vinculados se borrarán tras caducar. El administrador puede borrar definitivamente
clientes y sus pedidos mediante confirmación. Comprender estos efectos antes de
usar datos personales o de negocio.

## Comprobaciones de referencia

Revisión integrada `bb3df5bc00f4febf7199c4714c9bafad1f86498d`, PR #100:

- [Tests 48333467766](https://github.com/ivanmartinezsanchez/Phrenetic_Shoes/actions/runs/48333467766): 1199 passed y 6 skipped en 30,16 s. Las omisiones no se cuentan como éxitos.
- [Contenedores 48333467909](https://github.com/ivanmartinezsanchez/Phrenetic_Shoes/actions/runs/48333467909): Docker correcto; job independiente con 33 comprobaciones correctas, 16 escenarios e2e y limpieza confirmada en ambos entornos.
- Evidencia de servicios reales, correo, restauración y limpieza temporal en [despliegue-evidencias.md](despliegue-evidencias.md). La simulación de correo no sustituye la recepción real registrada allí.

La rama de cierre tendrá sus propios checks antes de integrarse. Al publicar,
la release debe apuntar al commit integrado de cierre, no a una rama mutable.
Los artefactos de Actions tienen retención limitada; el código y los comandos
permiten repetir las comprobaciones en un entorno propio.

## Límites operativos de esta entrega

- Render, Neon y Upstash están separados y tienen cuotas gratuitas; puede haber suspensión por inactividad. No se garantiza disponibilidad continua.
- La revisión de Render observada es `157319735c298df69cd7cf8006da17193e791b10`. La release de GitHub no actualiza la web: el despliegue es manual.
- Gmail API sirve el MFA administrativo. Los avisos de pedidos con Resend mantienen destinatario de pruebas; su programador sigue desactivado. No se promete correo comercial a cualquier destinatario.
- La limpieza temporal está programada, pero puede retrasarse. No se garantiza el borrado en el segundo exacto de las tres horas.
- Se permite elegir públicamente cualquier rol por decisión del propietario. Esto incluye administradores temporales con amplios permisos.
- No incluye pagos, envíos ni facturación fiscal. El subtotal y el total son valores calculados, no columnas persistidas.
- No quedó validada la restauración de Neon 18.7 sobre PostgreSQL local 18.6. Sí se verificó sobre un destino Neon 18.7 aislado; los roles y permisos se preparan aparte.

## Publicación y cierre pendientes

1. Revisar e integrar los documentos de #29 con checks correctos.
2. Crear la etiqueta v1.0.0 sobre el commit integrado y publicar las notas de versión aprobadas. No adjuntar .env, volcados, cuentas ni secretos.
3. Enlazar la release y sus checks en #29 y #49; cerrar esas tarjetas solo tras comprobar la publicación.
4. Mantener separado cualquier despliegue posterior: requiere su propia revisión y verificación de Render.
