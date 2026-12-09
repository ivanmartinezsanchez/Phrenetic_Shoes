# Despliegue gratuito por servicios (#44 y #45)

## Estado actualizado — 9 de diciembre de 2026

Render confirmó Deploy succeeded | Live para el commit 1573197 (PR #97).
La limpieza temporal usa el proceso de la API y el workflow independiente,
habilitado mediante CLOUD_CLEANUP_ENABLED=true. La ejecución manual de producción
eliminó cuatro cuentas vencidas, sin aplazamientos ni fallos; las cuentas
permanentes se verificaron intactas. La web nueva, /health, OpenAPI y el rechazo
401 sin sesión se comprobaron por lectura. Ver [evidencias](despliegue-evidencias.md#limpieza-temporal-publicada--9-de-diciembre-de-2026).

El programador de avisos de pedidos sigue siendo independiente de esta limpieza.
No se ha habilitado aquí el envío periódico de correo. Después se realizó un
ensayo autorizado con una cuenta cliente y un pedido ficticios en producción:
la limpieza retiró sus datos vinculados, devolvió el stock y conservó las
cuentas permanentes. También consta una ejecución correcta del calendario.

## Comprobaciones anteriores y alcance

Las comprobaciones cloud registradas hasta el **7 de diciembre de 2026** se
completaron en #45, cerrada tras integrar la PR #92. La aplicación se publicó en
https://phrenetic-shoes.onrender.com/app/ con Render Free, Neon Free y Upstash Free.
Se verificaron Gmail API y MFA, catálogo con 45 variantes, pedidos, eventos,
reinicio con persistencia, restauración aislada en Neon y entrega real de dos
avisos de pruebas por Resend. Consultar [las evidencias y sus límites](despliegue-evidencias.md).

El despliegue es manual: fusionar una PR en main no demuestra que esa revisión
esté publicada. La revisión cloud de aquella comprobación era e3aa6cd (PR #95).
Las pruebas automatizadas #46 se entregaron en la [PR #96](https://github.com/ivanmartinezsanchez/Phrenetic_Shoes/pull/96)
y usan entornos Docker exclusivos; no sustituyen las comprobaciones cloud.

La programación de avisos permanece desactivada según la comprobación registrada.
Los avisos nuevos esperan una pasada manual; su destinatario sigue siendo solo de
pruebas. Activar el programador es una decisión pendiente, no un requisito sin
cumplir de la publicación inicial. La restauración local en PostgreSQL 18.6 no
pasó por compatibilidad; sí se verificó en una base Neon 18.7 aislada.

## Arquitectura elegida y estado

| Componente | Ruta publicada y función |
|---|---|
| Render | Docker de API e interfaz; HTTPS y WebSocket del mismo origen. |
| Neon | PostgreSQL phrenetic_cloud, observado en versión 18.7. |
| Upstash | Redis por TCP TLS para caché y eventos. |
| Gmail API | Códigos administrativos al correo de la cuenta que inicia sesión. |
| Resend y Actions | Avisos persistidos; pasadas manuales verificadas. Programación desactivada. |

La comparación siguiente conserva la evaluación de preparación del 30 de
noviembre de 2026; no acredita ofertas o cuotas vigentes. Antes de crear otra
instalación, comprobar los planes y límites del proveedor. El objetivo acordado
es evitar cargos; los créditos promocionales no garantizan coste cero.

## Configuración operativa

render.yaml describe solo el servicio web; la base y Redis son externos.
Los despliegues automáticos están desactivados en la configuración documentada.
El código admite TLS de PostgreSQL con DB_SSLMODE/DB_SSLROOTCERT y envío Gmail
API HTTPS. Las variables privadas se completan fuera del repositorio.

El workflow Avisos cloud solo usa la programación cuando
CLOUD_NOTIFICATIONS_ENABLED=true. Su ejecución manual permite consultar sin
mandar mensajes; enviar requiere seleccionar la opción correspondiente.
Los secretos cloud se configuraron y la pasada manual se comprobó en #45.
No copiar secretos locales ni activar servicios al seguir una guía sin revisar
el destino y la configuración propios.

## Comparación de plataformas — evaluación histórica del 30 de noviembre

| Componente | Candidata | Encaje | Límite o cambio necesario | Decisión |
|---|---|---|---|---|
| API e interfaz en una imagen | Koyeb Free | Admite Docker; conserva FastAPI y el frontend servido desde /app/. | Una instancia de 512 MB y 0,1 vCPU; duerme tras una hora sin tráfico; no admite worker gratuito ni volumen. El acceso Free sin pago debe comprobarse en la cuenta: la FAQ también describe altas que seleccionan Pro y cobran. | Descartada para la ruta actual; no introducir tarjeta ni aceptar Pro. |
| API e interfaz en una imagen | Render Free | Docker, URL y HTTPS administrados; permite alta gratuita. | Duerme tras inactividad y bloquea SMTP 25/465/587: el MFA actual por Gmail SMTP no funcionaría. | Elegida, con Gmail API HTTPS aprobado por el propietario. |
| PostgreSQL persistente | Neon Free | Base separada de la API; 1 GB y 100 CU-h al mes por proyecto en la oferta consultada; sin tarjeta para Free. | Autosuspensión y cuota de cómputo. Se exige TLS y probar reactivación, permisos y conexiones desde el proveedor elegido. | Elegida; conexión TLS verificada en #45, con los límites de restauración registrados. |
| PostgreSQL | Render Postgres Free | Integración sencilla con Render. | Caduca a los 30 días; no satisface la conservación esperada de la base publicada. | Descartada para este plan. |
| PostgreSQL | Koyeb Free Database | Misma plataforma que la API. | Solo cinco horas de cómputo al mes en el plan consultado. | Descartada como base principal del proyecto. |
| Caché y eventos | Upstash Redis Free | Conexión Redis TCP/TLS; evita administrar otro contenedor persistente. | 500 000 comandos mensuales y almacenamiento limitado; validar expiración, invalidación y Pub/Sub con los clientes síncrono y asíncrono del proyecto. | Elegida; conexión TLS y Pub/Sub verificados en #45. |
| Caché y eventos | Render Key Value Free | Alternativa si se elige Render; 25 MB y 50 conexiones en la oferta consultada. | Datos solo en memoria; reinicios borran caché. PostgreSQL conserva usuarios, stock, pedidos y avisos, por lo que Redis no debe ser fuente de verdad. | Alternativa a Upstash; comprobar acceso y comandos. |
| API y servicios | Google Cloud estándar | Cloud Run admite contenedores y tiene cuotas gratuitas. | La modalidad estándar requiere cuenta de facturación y cobra excesos. Los créditos no aseguran ausencia de cargos. | No elegir como opción de cero cargos garantizados. |
| API y servicios | Google Starter Tier | Oferta sin cuenta de facturación para usuarios elegibles, con cuotas que detienen el uso. | Elegibilidad y flujo gestionado de AI Studio; no se ha comprobado que permita reproducir este repositorio Docker y sus servicios sin cambios. | Mantener como alternativa por investigar, no prometer compatibilidad. |
| Todos los servicios | VM Always Free | Permitiría conservar Compose y el worker. | Administración, disponibilidad y condiciones de recursos gratuitos; el usuario prefiere servicios separados. | Fuera de la ruta elegida por el propietario. |

Los datos anteriores no son garantías de disponibilidad, rendimiento o permanencia
de las ofertas. Comprobar el plan exacto y el resumen de costes antes de crear
cada recurso. Si no existe una vía sin cobro, detener la configuración y revisar
la alternativa; no crear un plan de pago para luego intentar cancelarlo.

## Correo: dos funciones diferentes

### Código administrativo inmediato

La publicación usa Gmail API HTTPS con OAuth de envío, comprobado en #45. El
remitente acordado es la cuenta Gmail configurada; el destinatario es el correo
del administrador que inicia sesión. El desafío dura cinco minutos y se completa
desde la interfaz o mediante POST /auth/mfa/verificar. No depende del trabajador
ni del programador de avisos. Preparación: [Gmail API](gmail-api.md) y
[autenticación](autenticacion.md).

### Avisos de pedidos con reintentos

El proyecto guarda los avisos en PostgreSQL y un worker independiente los envía
con Resend. Ninguna de las instancias web gratuitas comparadas proporciona ese
worker continuo gratis.

Decisión aprobada para esta preparación: ejecutar una pasada limitada cada 30 minutos
mediante una tarea programada, con la lógica persistente de #41. Los avisos
pueden retrasarse; GitHub advierte que las ejecuciones programadas pueden
demorarse e incluso descartarse bajo carga. No ofrecer entrega inmediata o
garantizada. El comando existente --send --limit permite una pasada; no usar
--watch en un job programado que debe terminar.

Esto reduce coste y encaja en una demostración, pero cambia el tiempo de entrega
de avisos. La activación y la configuración de secretos requieren confirmación del propietario. El código
MFA no depende de esta programación. Resend continúa en el modo de pruebas
actual, con destinatario autorizado; no prometer correos a cualquier comprador
sin resolver antes remitente/dominio y restricciones del proveedor.

Los despertares periódicos también consumen cómputo de Neon. Como estimación,
una ejecución cada 30 minutos que mantenga activo el compute mínimo de 0,25 CU
durante cinco minutos supone unas 30 CU-h en 30 días, sin contar uso de la API.
No es una garantía: medir consumo real y detener la programación si compromete
la cuota. PostgreSQL es fuente de verdad; Redis no almacena la cola duradera.

## Arquitectura por servicios

La API y frontend siguen en la misma imagen, sin crear una aplicación Vercel o
Firebase separada. El navegador usa HTTPS y WebSocket seguro bajo el mismo
origen. La API accede por TLS a Neon y Redis gestionados. El worker periódico
solo necesita PostgreSQL y Resend, no el secreto de Gmail ni el JWT de la API.

No cargar compose.yaml entero en un PaaS que solo ejecuta un servicio web:
el Dockerfile corresponde a API/frontend; PostgreSQL y Redis serán externos.
La preparación del esquema y los backups serán operaciones explícitas.

## Configuración de una instalación cloud

| Configuración | Destino | Tratamiento |
|---|---|---|
| DB_HOST, DB_PORT, DB_NAME, DB_USER | API y worker | Valores de la base publicada, distintos de phrenetic_dev y phrenetic_container. |
| DB_PASSWORD | API y worker | Secreto nuevo de la base cloud; rol de aplicación limitado. |
| DB_SSLMODE y DB_SSLROOTCERT | Motor SQLAlchemy/Psycopg | Configuración implementada; usar verify-full y el almacén CA apropiado. |
| JWT_SECRET_KEY | Solo API | Clave aleatoria propia del despliegue, sin copiarla a Git ni a la imagen. |
| CACHE_REDIS_URL | API | URL Redis TLS con credencial de producción y namespace propio; verificar Pub/Sub. |
| WS_ALLOWED_ORIGINS | API | URL HTTPS exacta asignada por el proveedor. |
| MFA_REQUIRED | API | true; probar el transporte de correo elegido. |
| MFA_SMTP_USER/PASSWORD u OAuth Gmail API | Solo API | Autorizar específicamente su almacenamiento en el proveedor. No copiar automáticamente secretos locales. |
| NOTIFICATIONS_ENABLED y destinatario de pruebas | API/worker | Activar tras aceptar y probar el flujo de avisos. |
| RESEND_API_KEY | Solo worker | Autorizar su almacenamiento en el ejecutor elegido. |

TLS, orígenes HTTPS, Gmail API y las plantillas están implementados. Las
conexiones reales con Neon y Upstash, Pub/Sub y entrega Gmail API se comprobaron
en #45. Las plantillas son ejemplos sin valores privados; la configuración de una
nueva instalación y sus comprobaciones deben realizarse para ese destino.

## Esquema y datos publicados

1. Crear la base Free elegida y verificar nombre y conexión TLS.
2. Con credencial de preparación, aplicar 001, 004, 005, 006, 007 y 008 en orden
   sobre una base vacía. No aplicar 002 automáticamente ni ejecutar tests contra cloud.
3. Crear un rol de aplicación con los permisos necesarios, sin reutilizar el
   administrador del proveedor. Comprobar restricciones y generación de SKU.
4. Crear el administrador permanente de cloud con un comando interactivo que
   muestre el destino. No copiar silenciosamente usuarios o hashes de las bases locales.
5. Si se quieren datos de muestra, acordar una carga identificada y ficticia.

La API no debe crear tablas al arrancar. Para una base existente comprobar
versiones y aplicar solo las ampliaciones que falten, con respaldo previo.

## Respaldo, observación y reversión

- Conservar dumps PostgreSQL con pg_dump en formato personalizado y fecha,
  utilizando credenciales privadas. Guardarlos fuera de Git y de los artefactos
  públicos de Actions: pueden contener datos personales y hashes.
- Probar pg_restore en otra base aislada antes de confiar en el backup; no
  restaurar sobre la única base publicada como primera prueba.
- Revisar logs HTTP y fallos de conexión sin imprimir URLs con claves, códigos,
  contraseñas o JWT. Observar memoria, errores y consumo de planes Free.
- Identificar la versión desplegada por commit e imagen. Para revertir código,
  recuperar una versión compatible con el esquema y recrear únicamente la API.
  Una reversión de imagen no revierte automáticamente datos o migraciones.
- Mantener las bases locales y el stack Docker de 8013 separados del despliegue.

## Comprobaciones al cambiar de instalación o versión

- Revisar planes, cuotas y configuración antes de crear recursos o cambiar de plan.
- Comprobar la revisión realmente desplegada, HTTPS, login con MFA, base y Redis.
- Aplicar solo ampliaciones pendientes, con respaldo y destino comprobados.
- Mantener diferenciados avisos de prueba, consultas manuales y envío periódico.
  La programación permanece pendiente de decisión; no activarla por copiar la plantilla.
- Repetir las comprobaciones pertinentes cuando cambien código, esquema o proveedor.

Las evidencias existentes no equivalen a una auditoría de seguridad, una prueba
de carga ni una garantía de disponibilidad continua.

## Fuentes oficiales

- [Koyeb: instancias y limitaciones Free](https://www.koyeb.com/docs/reference/instances).
- [Koyeb: planes, tarjeta y cobros en el alta](https://www.koyeb.com/docs/faqs/pricing).
- [Koyeb: bloqueo de puertos](https://www.koyeb.com/docs/faqs/general).
- [Render: límites gratuitos](https://render.com/docs/free).
- [Render: SMTP por plan](https://render.com/articles/can-i-send-email-over-smtp-from-render).
- [Render: cuotas y costes sin método de pago](https://render.com/docs/faq).
- [Neon: precios y cuota Free](https://neon.com/pricing).
- [Upstash: cuota Redis Free](https://upstash.com/pricing/redis).
- [Upstash: protocolo Redis estándar](https://upstash.com/redis).
- [Google Cloud: Free Tier y facturación](https://docs.cloud.google.com/free/docs/free-cloud-features).
- [Google Cloud: Starter Tier y elegibilidad](https://docs.cloud.google.com/docs/starter-tier).
- [Gmail API: envío y autorización](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/send).
- [GitHub: retrasos de tareas programadas](https://docs.github.com/en/actions/how-tos/troubleshoot-workflows).


## Reproducir la preparación de Render, paso a paso

Estos pasos describen el orden de preparación de otra instalación. La primera
publicación ya está completada; no repetirlos sobre la base en uso.

1. Revisar la revisión que se publicará; comprobar Tests y Contenedores.
2. Autorizar Gmail API siguiendo [la guía de Gmail](gmail-api.md). No compartir
   client_secret o refresh_token por chat. Las nuevas credenciales no se crean
   automáticamente ni se copian al proveedor sin autorización.
3. Crear Neon Free y una base phrenetic_cloud; comprobar la versión PostgreSQL
   ofrecida, la conexión cifrada y el esquema antes de darla por compatible.
4. Aplicar los SQL con una credencial de preparación y crear roles limitados
   para API y worker. Usar conexión directa para preparar; verificar el endpoint
   que se asigne a las sesiones normales. No usar prepare_tests ni el comando
   restringido prepare_container contra la base cloud.
5. Crear Upstash Redis Free y obtener su conexión TCP TLS rediss://, no confundir
   el token REST con la contraseña Redis. Comprobar comandos y Pub/Sub. Configurar
   namespace phrenetic:render y no conectar tests a ese Redis.
6. Crear el servicio web Render Free sin tarjeta y con el Dockerfile del repo.
   Usar render.yaml como plantilla, no como una orden de contratar recursos.
   Elegir regiones próximas cuando las ofertas gratuitas lo permitan.
7. Completar secretos y variables de deploy/render.env.example. El nombre real
   de la base debe coincidir; actualizar la plantilla si Neon asigna otro.
   JWT cloud es distinto del local. No configurar RESEND_API_KEY en Render: esa
   clave corresponde al worker. Ajustar WS_ALLOWED_ORIGINS a la URL HTTPS real.
8. Probar /health, Swagger y login con MFA, y un recorrido ficticio de catálogo,
   pedidos y WebSocket. La sonda /health es de HTTP; comprobar PostgreSQL y Redis
   explícitamente en la validación. No añadir una sonda SQL periódica que mantenga
   Neon despierto continuamente y consuma su cuota gratuita.
9. Crear el administrador permanente cloud mediante comando interactivo con el
   destino comprobado. No copiar usuarios locales sin una decisión explícita.
10. Configurar únicamente con autorización los secretos CLOUD_DB_HOST,
    CLOUD_WORKER_DB_USER, CLOUD_WORKER_DB_PASSWORD, CLOUD_NOTIFICATIONS_TEST_TO y
    CLOUD_RESEND_API_KEY de Actions. El job usa phrenetic_cloud y TLS verificado.
    Primero Run workflow sin enviar; después una pasada de pruebas con envío.
11. Para producir avisos pendientes, activar NOTIFICATIONS_ENABLED y configurar
    el destinatario de pruebas en Render. Para programarlos, activar la variable
    CLOUD_NOTIFICATIONS_ENABLED=true en GitHub. Son dos controles distintos.
    Para detenerlos: desactivar la variable y cancelar una ejecución activa si
    corresponde; el historial y los avisos permanecen en PostgreSQL.
12. Verificar backup/restore en una base aislada, versión desplegada y reversión.

Las cuotas de demo no garantizan una tienda real disponible 24/7. Una pestaña
con WebSocket activo consulta identidad periódicamente y mantiene uso de base;
cerrar la demo cuando no se utilice y observar consumo. No presentar el despliegue
como gratuito ilimitado. Si un proveedor exige contratar para continuar, detener
ese paso antes de aceptarlo y revisar la situación con el propietario.
