# Manual de uso de Phrenetic Shoes

**Demo académica: utiliza únicamente datos ficticios.** Las cuentas nuevas duran tres horas; después se eliminan con sus datos vinculados. El catálogo compartido y las cuentas permanentes se conservan. La elección de roles sirve para demostrar las funcionalidades.

Este manual explica la interfaz. Para instalar, seguir el [README](../README.md);
para consultar operaciones HTTP, [API](api.md). Los datos usados al confirmar
operaciones se guardan en la base de esa instalación.

## 1. Abrir la tienda y entrar

Abrir la dirección de la instalación que se vaya a usar:

| Instalación | Dirección |
|---|---|
| Publicada | https://phrenetic-shoes.onrender.com/app/ |
| Local nativa, con API arrancada | http://127.0.0.1:8011/app/ |
| Docker, con API arrancada | http://127.0.0.1:8013/app/ |

Las cuentas de una instalación no se copian a las otras. En móvil o tablet,
abrir las secciones con el botón del menú de la cabecera; Escape cierra el panel.
En escritorio aparece la navegación lateral.

1. Introducir el correo de la cuenta y su contraseña; pulsar Entrar en mi espacio.
2. Si es administrador y MFA está activo, buscar el correo del código en la cuenta
   con la que se registró. Introducir los seis dígitos y pulsar Verificar y entrar.
3. Un código incorrecto no abre la tienda. El código caduca a los cinco minutos
   y no se reutiliza después de entrar. Evitar pedir o probar códigos repetidamente:
   hay límites de intentos y de generación.
4. Al entrar se muestran Inicio y las secciones permitidas para esa cuenta.
   Mi cuenta permite consultar sus datos y condición temporal o permanente.

Si no se tiene cuenta, pulsar Crear una cuenta de 3 horas. Completar nombre,
correo, teléfono opcional, rol y contraseña repetida de 15–128 caracteres.
El proyecto permite elegir cliente, operador o administrador en el registro.
La cuenta cliente crea también su ficha comercial; el personal no la necesita.

Las tres horas cuentan desde el registro, no desde cada entrada. Al vencer se
bloquea el acceso y la limpieza borra automáticamente la cuenta y sus datos vinculados. Las cuentas permanentes ya
existentes, incluida IvanMS, no se convierten en temporales. No hay un panel
para prorrogar cuentas ni recuperar contraseñas desde la interfaz.

## 2. Qué permite cada rol

| Acción | Administrador | Operador | Cliente |
|---|---|---|---|
| Consultar catálogo autorizado | Sí | Sí | Solo activos con disponibilidad |
| Consultar y gestionar fichas de clientes | Sí | Sí | No |
| Crear/editar modelos y gestionar variantes | Sí | Sí | No |
| Reponer o ajustar stock | Sí | Sí | No |
| Crear pedidos | Para fichas activas | Para fichas activas | Solo para su ficha |
| Consultar pedidos y exportar CSV | Todos | Todos | Solo propios |
| Completar o cancelar pendientes | Sí | Sí | No |
| Borrar definitivamente un cliente y sus dependencias | Sí, con confirmación | No | No |

El servidor comprueba esos permisos aunque se intente una petición fuera de la
pantalla. Consultar [Permisos](permisos.md) para el detalle de propiedad y errores.

## 3. Clientes: administrador u operador

1. Abrir Clientes. Consultar por filtros y páginas, y elegir el estado de las fichas.
2. Crear una ficha con nombre y correo válido no ocupado. El teléfono es opcional.
3. Editar y confirmar para guardar. Un correo duplicado se rechaza; la ficha no se
   actualiza parcialmente. Una ficha comercial no crea automáticamente una cuenta.
4. Desactivar conserva la ficha y su historial. Para recuperarla, filtrar por
   Inactivos o Todos, pulsar Reactivar y confirmar. Al quedar activa puede salir
   del filtro de inactivos. Reactivar la ficha no reactiva una cuenta desactivada
   por separado.
5. Solo administrador: Borrar definitivamente abre una confirmación. Revisar la
   ficha elegida. Confirmar elimina sus pedidos, detalles, avisos y la cuenta de
   rol cliente vinculada, incluidos sus desafíos MFA si los hubiera. Un aviso
   que ya se esté enviando puede impedir la operación. Cancelar el diálogo conserva datos.

El borrado devuelve stock de pedidos pendientes, no de completados o cancelados.
Es irreversible desde la interfaz. No elimina administradores u operadores por
compartir correo; IvanMS se protege. Si la operación falla, no se confirma una
eliminación parcial. No usar Borrar para sustituir una baja temporal.

## 4. Catálogo y variantes

Todos los roles pueden consultar su catálogo autorizado. Combinar modelo, talla,
color y disponibilidad, aplicar filtros y navegar por páginas. Para cliente no
aparecen las variantes inactivas o agotadas. Los datos se recargan al cambiar filtros.

Administrador y operador pueden:

1. Crear un modelo con nombre y precio positivo. Marca y descripción son opcionales.
   El precio es el mismo para todas las variantes del modelo.
2. Crear una variante con modelo, talla 36–40, color verde/amarillo/rojo y stock
   entero no negativo. El SKU se genera en PostgreSQL; no se escribe manualmente.
3. Desactivar o reactivar modelo/variante mediante la acción y confirmación de su
   ficha. Consultar el estado adecuado si deja de aparecer tras el cambio.

La variante queda identificada por modelo+talla+color; no se transforma editando
esa combinación o su SKU. Para otra combinación se crea otra variante. El mapa
SKU reconoce CristianVarela, WaveSound y MonicaOsmo; ampliar nombres requiere
preparar su código en SQL. No existe subida de imágenes de producto en este flujo.

## 5. Existencias: administrador u operador

1. Abrir Existencias y buscar por SKU o ID. Revisar modelo, variante y stock actual.
2. Para una entrada, elegir reposición e introducir unidades positivas.
3. Para una corrección, introducir el ajuste: positivo suma y negativo resta.
   El resultado nunca puede ser menor que cero.
4. Revisar el resumen antes de confirmar. Cancelar no cambia el stock.
5. Confirmar y comprobar el nuevo valor. Si cambia mientras se prepara la operación,
   actualizar los datos y revisar la intención antes de confirmar otra vez.

Si se pierde la respuesta de una escritura, consultar primero el stock: repetir
una reposición puede sumar dos veces. No hay historial completo de movimientos.

## 6. Crear un pedido

1. Abrir Pedidos y pulsar Nuevo pedido.
2. El personal escribe el ID de una ficha activa y pulsa Comprobar cliente. El
   cliente usa su ficha vinculada; no puede crear pedidos para otra persona.
3. Introducir SKU y Unidades; pulsar Añadir línea. Repetir para otras variantes.
   Dos adiciones de la misma variante se agrupan en una línea con la cantidad total.
4. Revisar líneas e importe. Ejemplo: 2 × 49,90 = 99,80 EUR y 3 × 49,90 = 149,70 EUR;
   el total es 249,50 EUR. El servidor obtiene los precios, no acepta un total
   decidido por el navegador. El importe del borrador es una estimación.
5. Pulsar Confirmar pedido. El servidor vuelve a validar cliente, catálogo y stock.
   Si una línea no tiene unidades suficientes, rechaza todo el pedido sin descontar
   las demás. Corregir el borrador y consultar existencias antes de reintentar.
6. Comprobar el aviso de creación y abrir Ver #ID. Ese detalle conserva el precio
   histórico aunque después cambie el precio del modelo.

Si se pierde la respuesta al crear, consultar los pedidos antes de repetir: no
se garantiza idempotencia de creación y podría haberse guardado el primero.

## 7. Completar, cancelar, filtrar y exportar

Solo personal, sobre un pedido pendiente:

- **Completar:** confirmar la entrega/cierre. No descuenta stock otra vez.
- **Cancelar:** revisar y confirmar. Devuelve cada unidad una vez. No permite
  completar un cancelado ni cancelar un completado.

El cliente consulta sus pedidos, pero no puede completar ni cancelar desde la
aplicación. El borrado definitivo de la ficha por administrador es otro flujo.

En el listado, combinar cliente (personal), estado y fechas; aplicar y navegar.
Los filtros temporales siguen el contrato UTC de [Pedidos](pedidos.md).
Exportar CSV descarga todas las coincidencias autorizadas, no solo la página
visible. Sin coincidencias, se descarga la cabecera. Comprobar filtros y carpeta
Descargas antes de asumir que el archivo contiene todos los pedidos.

## 8. Tiempo real, correo y cierre

Un estado conectado indica que hay canal WebSocket. Los cambios recibidos pueden
recargar las vistas; no sobrescriben un formulario o una confirmación abierta.
Si aparece aviso de datos pendientes, terminar o descartar el borrador y usar
Actualizar datos. Con problemas de conexión, las operaciones HTTP pueden seguir
funcionando; consultar el estado antes de repetir una escritura.

Los avisos de alta/cancelación se guardan con el pedido y los envía otro proceso.
Un error de correo no elimina el pedido. La publicación documentada usa un único
destinatario de pruebas y pasadas manuales; crear un pedido no garantiza recibir
un correo inmediato. El código MFA es un envío separado y necesario para entrar.

Cerrar sesión al terminar. Recargar, caducar la sesión o vencer la cuenta exige
volver a identificarse; un borrador no enviado puede perderse. No compartir
capturas con códigos, contraseñas ni datos personales de otras personas.

## 9. Resolver errores frecuentes

| Mensaje o situación | Cómo continuar |
|---|---|
| Credenciales incorrectas / sesión no válida | Revisar correo e instalación; entrar de nuevo. Una cuenta vencida no se recupera repitiendo el login. |
| Código rechazado o caducado | Revisar el correo de esa cuenta y el desafío actual; volver al acceso y respetar los tiempos de espera. |
| Demasiados intentos | Esperar el plazo indicado; no insistir con envíos continuos. |
| No permitido (403) | Esa cuenta no tiene permiso; no se soluciona recargando el botón. |
| No encontrado (404) | Revisar ID/filtros; un cliente no ve fichas o pedidos ajenos. |
| Duplicado o stock insuficiente (409) | Revisar correo, combinación de variante o existencias y corregir antes de reenviar. |
| Dato no válido (422) | Corregir el campo indicado, talla, color, importe o cantidad. |
| Error de red o servidor | Consultar si se guardó la operación antes de repetir; comunicar la hora y la acción sin incluir secretos. |

La reproducción automatizada de estos recorridos y sus límites se documenta en
[Pruebas](pruebas.md) y [e2e](../e2e/README.md).


La frecuencia y el alcance del borrado se explican en [Limpieza temporal](limpieza-temporales.md).
