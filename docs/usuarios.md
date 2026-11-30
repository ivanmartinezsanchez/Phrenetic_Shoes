# Usuarios y primer administrador

## Qué incorpora esta etapa

La tabla usuarios guarda cuentas de acceso. Es distinta de clientes, que contiene
las fichas comerciales y sus pedidos. Un cliente puede existir sin cuenta.

| Rol | Relación con clientes | Finalidad prevista |
|---|---|---|
| admin | cliente_id debe ser NULL. | Administración de cuentas y tienda. |
| operador | cliente_id debe ser NULL. | Operaciones de la tienda. |
| cliente | cliente_id obligatorio y único. | Acceso del comprador a sus propios pedidos. |

La estructura y el comando local preparan las cuentas. El registro de clientes,
el login JWT y la consulta /auth/me ya están implementados: consultar
[autenticación](autenticacion.md). Las rutas comerciales también exigen autenticación. La
autorización por rol y propiedad se aplica en las operaciones comerciales; ver
[permisos](permisos.md).

El registro público permite elegir cualquiera de los tres roles y crea cuentas
de tres horas; solo el rol cliente crea la cuenta y la ficha juntas en una transacción. Vincular una
ficha anterior requerirá otro flujo autorizado que compruebe su propiedad. Enviar un cliente_id no prueba que esa ficha pertenezca a quien se registra.
No se crean cuentas automáticamente para los clientes ya guardados.

## Campos y restricciones

| Campo | Regla |
|---|---|
| id | BIGINT autogenerado. |
| nombre | Texto obligatorio, hasta 120 caracteres, no vacío. |
| email | Texto obligatorio, hasta 254 caracteres, único en usuarios y normalizado en minúsculas sin espacios exteriores. El código valida el formato. |
| password_hash | Hash obligatorio. La contraseña original no se guarda. |
| rol | admin, operador o cliente; obligatorio y sin valor por defecto. |
| activo | true por defecto; desactivar conserva el registro. |
| fecha_creacion | Fecha con zona horaria asignada por PostgreSQL. |
| fecha_expiracion | NULL para cuentas permanentes; el registro público fija tres horas desde el alta. |
| cliente_id | Referencia única a clientes.id según el rol. No permite borrar la ficha vinculada. |

El correo es único por separado en usuarios y clientes. Una cuenta y su ficha
pueden compartir correo, pero ese parecido no establece una relación automática.
UsuarioRead devuelve los datos públicos sin password_hash. Las restricciones SQL
exigen contenido en ese campo; el código es quien genera un hash Argon2id válido.

## Instalar o actualizar el esquema

Primero actualizar las dependencias desde la raíz del proyecto:

```bash
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe -m pip check
```

Mantener la conexión local en .env y seleccionar phrenetic_dev en pgAdmin.
DB_PASSWORD es la contraseña del usuario de PostgreSQL. Es distinta de la
contraseña que se pedirá al crear una cuenta de la aplicación.

**Base nueva:** crear phrenetic_dev y ejecutar, por orden, los archivos completos:

1. database/001_esquema.sql: las cinco tablas comerciales y el trigger de SKU.
2. database/002_datos_ejemplo.sql: ejemplos ficticios, si se desea practicar con ellos.
3. database/004_usuarios.sql: añade la sexta tabla, usuarios, sin crear cuentas.

database/003_pruebas_restricciones.sql es una comprobación opcional sobre los datos
iniciales de ejemplo; no es una actualización necesaria para crear usuarios.

**Base existente con las cinco tablas:** conservar sus registros y ejecutar solo
database/004_usuarios.sql una vez. No repetir 001 ni volver a cargar 002.

Antes de ejecutar 004, abrir Query Tool desde la base correcta y comprobar:

```sql
SELECT current_database();
SELECT to_regclass('public.usuarios') AS tabla_usuarios;
```

Debe aparecer phrenetic_dev y tabla_usuarios debe ser NULL si falta la ampliación.
Si usuarios ya existe, no repetir 004: revisar su estructura. El archivo usa
CREATE TABLE deliberadamente para evitar ocultar una instalación incompatible.
Ejecutar el archivo completo; debe terminar con COMMIT. Conserva clientes,
catálogo, pedidos y stock, y añade usuarios vacía.

## Crear una cuenta administradora

Hacerlo después de aplicar 004 a la base indicada por DB_NAME en .env. Desde una
terminal interactiva en la raíz:

```bash
.venv/Scripts/python.exe -m app.commands.crear_admin
```

El comando muestra la base de destino. Debe coincidir con la instalación que
quieres administrar. Después solicita:

1. Nombre de la persona.
2. Correo de acceso que no esté ocupado en usuarios.
3. Contraseña de 15 a 128 caracteres, oculta al escribir.
4. La misma contraseña otra vez, también oculta.

La contraseña puede ser una frase; no se recortan sus espacios. No se admiten
valores formados solo por espacios ni el carácter nulo. Si las dos entradas
difieren, no se crea la cuenta. No escribir la contraseña en comandos, scripts,
documentación o mensajes: introducirla únicamente cuando la solicite la terminal.

El código genera un hash Argon2id con sal aleatoria mediante argon2-cffi. Guarda
rol=admin, activo=true y cliente_id=NULL. Confirma la transacción y muestra:

```text
Administrador creado correctamente. ID: <identificador generado>
```

La cuenta queda en la base seleccionada. El comando sirve para el alta inicial y
también permite crear otra cuenta administradora con un correo distinto. Requiere
acceso local a la configuración PostgreSQL; no es un registro público.

## Errores y comprobación

| Resultado | Qué significa y qué hacer |
|---|---|
| Correo ya ocupado | No modifica nombre, hash, rol ni estado de la cuenta existente. No sirve para recuperar contraseñas o ascender usuarios. |
| Contraseña no válida o no coincidente | No crea cuenta; corregir los datos y ejecutar de nuevo. |
| Terminal no interactiva o sin entrada oculta | Se detiene sin recurrir a una contraseña visible. Usar la terminal interactiva de VS Code. |
| Fallo de conexión o tabla ausente | Revisar .env y que 004 esté aplicado en esa base. No muestra detalles internos de conexión. |
| Interrupción | Antes de repetir, comprobar si el correo llegó a guardarse. |

Código de salida: 0 para éxito, 1 para error controlado y 130 para interrupción.
Comprobar cuentas desde pgAdmin sin consultar el hash:

```sql
SELECT id, nombre, email, rol, activo, fecha_creacion, cliente_id
FROM usuarios
ORDER BY id;
```

El comando no cambia las credenciales de PostgreSQL, no crea fichas de cliente
y no altera pedidos o existencias.

## Pruebas

```bash
.venv/Scripts/python.exe -m app.db.prepare_tests
.venv/Scripts/python.exe -m pytest -q
```

prepare_tests trabaja únicamente con phrenetic_test: crea el esquema inicial si
está vacío y añade usuarios si falta. Si ya existe, comprueba columnas y nombres
de restricciones. No actualiza phrenetic_dev. La suite utiliza cuentas ficticias
en tests, revierte los registros y elimina sus bases temporales de instalación.

Archivos relacionados: app/modelos/usuario.py, app/schemas/usuario.py,
app/utils/passwords.py y app/commands/crear_admin.py. Las pruebas están en
test_usuarios.py, test_usuarios_schema.py, test_passwords.py y test_admin_command.py,
dentro de app/tests/.

- [Instalación general](../README.md).
- [Guía SQL](../database/README.md) y [pruebas](pruebas.md).
- [Diagrama y diccionario](modelo-datos/README.md).
