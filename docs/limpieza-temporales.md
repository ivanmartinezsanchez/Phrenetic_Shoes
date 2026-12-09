# Borrado automático de cuentas temporales

## Alcance acordado

Al llegar fecha_expiracion se bloquea el acceso. La limpieza elimina después
las cuentas temporales vencidas y sus desafíos MFA. Si el rol cliente tiene
ficha vinculada, elimina esa ficha, pedidos, detalles y avisos, devolviendo solo
el stock de pedidos pendientes. Los productos, variantes y datos compartidos
se conservan, incluso si un operador o administrador temporal los creó o editó.
No se deshacen sus modificaciones a datos compartidos.

Las cuentas con fecha_expiracion=NULL son permanentes y quedan excluidas;
IvanMS conserva esa condición. No se eliminan cuentas por coincidencia de nombre
o correo. La limpieza consulta y vuelve a comprobar la caducidad bajo bloqueo.
Cada cuenta y sus dependencias se eliminan en una transacción.

No se borra lo que ya salió de la aplicación: correos recibidos, respaldos privados
y archivos descargados pueden seguir existiendo. Esta operación no puede retirar
un mensaje de la bandeja del destinatario.

## Ejecución en la API

CLEANUP_ENABLED=true activa el proceso al iniciar la API y en cada intervalo de
CLEANUP_INTERVAL_SECONDS (60 por defecto), con lotes de CLEANUP_BATCH_SIZE (100).
El trabajo SQL corre fuera del bucle de peticiones. El cierre solicita detenerlo
antes de empezar otra cuenta; una transacción abierta se completa o revierte.

No equivale a borrar exactamente en el segundo de las tres horas: la API tiene
que estar ejecutándose, la base disponible y los datos deben permitir completar
la transacción. Render dormido no ejecuta este proceso. Un aviso con reserva
vigente aplaza el borrado; al vencer la reserva puede limpiarse. Un error o un
stock que no admita devolución deja esa cuenta para revisar/reintentar, sin
borrar parcialmente. Los registros de limpieza muestran recuentos, no contraseñas.

## Consultar o ejecutar desde terminal

Con la configuración y destino ya comprobados:

```powershell
.venv/Scripts/python.exe -m app.cleanup_temporary
# La orden anterior solo consulta. Revisar la base antes de autorizar el borrado.
.venv/Scripts/python.exe -m app.cleanup_temporary --apply --limit 100
```

La primera orden informa del lote sin borrar. --apply confirma el borrado de las
cuentas ya vencidas de la base configurada, no de las permanentes. No sustituir
el destino por una base real para practicar. Para probar, usar PostgreSQL aislado.

## Programación cloud cuando Render duerme

El workflow Limpieza de cuentas temporales permite consulta manual, ejecución
manual con apply y una programación cada 15 minutos. Se habilita al
configurar CLOUD_CLEANUP_ENABLED=true y sus secretos. No depende de activar los
correos ni necesita claves de Gmail, Resend o JWT. El programador de GitHub puede
retrasarse: no garantiza un plazo exacto. Los lotes limitan el tiempo de ejecución.

Preparación de una instalación publicada:

1. Crear una cuenta PostgreSQL dedicada, sin privilegios administrativos, con
   contraseña privada. No reutilizar el propietario ni ampliar el trabajador de correo.
2. Conceder CONNECT a phrenetic_cloud y USAGE a public. Necesita SELECT en clientes,
   usuarios, pedidos, detalles_pedido, variantes, notificaciones y desafios_mfa;
   DELETE en esas tablas excepto variantes; UPDATE(stock) en variantes;
   UPDATE(activo) en clientes/usuarios y UPDATE(estado) en pedidos/notificaciones
   para los bloqueos FOR UPDATE. No necesita INSERT, DDL ni acceso a productos.
3. Guardar CLOUD_CLEANUP_DB_USER y CLOUD_CLEANUP_DB_PASSWORD como secretos de Actions.
   CLOUD_DB_HOST identifica el mismo servidor; el destino usa TLS verify-full.
4. Ejecutar manualmente sin apply, comprobar destino y recuentos; probar primero
   con cuentas ficticias vencidas en un entorno autorizado.
5. Tras revisión y despliegue, activar CLOUD_CLEANUP_ENABLED=true. Mantener el
   programador de notificaciones independiente. Para parar futuros barridos,
   desactivar esa variable y CLEANUP_ENABLED en la API si corresponde; no confiar
   en que una variable cancele una ejecución que ya está activa.

## Verificación

Las pruebas comprueban cuentas admin/operador, ficha cliente, códigos, pedidos,
stock devuelto una vez, datos ajenos conservados, cuentas permanentes, cambio de
caducidad después de seleccionar, avisos reservados y reversión si hay conflicto.
El ensayo de la API utiliza una expiración controlada y comprueba el borrado real
por el proceso periódico. Las evidencias están en [Pruebas](pruebas.md).


## Estado de la publicación — 9 de diciembre de 2026

La configuración descrita ya se aplicó a la publicación: workflow active,
CLOUD_CLEANUP_ENABLED=true y credenciales limitadas preparadas. La primera pasada
manual eliminó cuatro cuentas vencidas sin fallos y conservó las permanentes.
Render sirve la revisión 1573197, con el proceso periódico de API incluido.
Las comprobaciones y sus límites están en [evidencias cloud](despliegue-evidencias.md#limpieza-temporal-publicada--9-de-diciembre-de-2026).


También se verificó un ensayo autorizado de cuenta cliente y pedido ficticios en
la publicación: al adelantar solo su caducidad, la limpieza automática eliminó
sus registros y devolvió el stock; las permanentes no cambiaron. Se observó una
[ejecución correcta por calendario](https://github.com/ivanmartinezsanchez/Phrenetic_Shoes/actions/runs/48256402493).
Los detalles y límites están en las evidencias enlazadas; no se garantiza la
puntualidad de todas las ejecuciones.
