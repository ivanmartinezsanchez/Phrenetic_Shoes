# Registro e inicio de sesión con JWT

## Alcance

La autenticación permite registrar cuentas de cliente, iniciar sesión y consultar
la cuenta autenticada. La tabla usuarios y el alta local del administrador se
explican en [usuarios](usuarios.md).

| Ruta | Acceso | Función |
|---|---|---|
| POST /auth/registro | Público. | Crear cuenta y ficha comercial juntas. |
| POST /auth/token | Público, con límite de intentos. | Comprobar credenciales y emitir token. |
| GET /auth/me | Token Bearer válido. | Consultar la cuenta autenticada. |

Además de /auth/me, las operaciones de clientes y las altas, modificaciones y
bajas del catálogo y los cambios de stock exigen un token de administrador u
operador. Sin sesión válida devuelven 401; una cuenta de cliente recibe 403.
Las consultas del catálogo exigen sesión y limitan a los clientes a artículos
activos con existencias. Los pedidos y el CSV se limitan al propietario para clientes; completar y cancelar
requiere rol admin u operador.
Consultar [el estado de los permisos](permisos.md).

## Configuración local

Actualizar dependencias desde la raíz:

```bash
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe -m pip check
```

La base debe tener usuarios, creada mediante 004_usuarios.sql. No repetir ese
script si la tabla ya existe. En .env configurar:

```dotenv
JWT_SECRET_KEY=CAMBIAR_EN_EL_ARCHIVO_LOCAL
JWT_ACCESS_TOKEN_MINUTES=30
```

El marcador no es una clave válida. Se exige una clave de al menos 32 caracteres,
sin espacios exteriores ni carácter nulo. Generarla aleatoriamente y mantenerla
solo en la configuración privada. Es distinta de las contraseñas de PostgreSQL
y de las cuentas. La duración admite un entero entre 1 y 1440 minutos.

Para generar una clave de 32 bytes aleatorios y guardarla como 64 caracteres
hexadecimales, desde Git Bash con el entorno activado:

```bash
python - <<'PY'
from pathlib import Path
import secrets
from dotenv import dotenv_values, set_key

path = Path('.env')
if not path.is_file():
    raise SystemExit('Copia primero .env.example a .env y completa tu conexión.')
current = dotenv_values(path).get('JWT_SECRET_KEY')
if current and current != 'CAMBIAR_EN_EL_ARCHIVO_LOCAL':
    print('La clave existente se conserva; no se ha reemplazado.')
else:
    set_key(str(path), 'JWT_SECRET_KEY', secrets.token_hex(32))
    print('Clave guardada en .env sin mostrarla.')
PY
```

No ejecutar este bloque en PowerShell: usa la sintaxis de Git Bash. No escribir
una clave real en .env.example, el código, capturas o mensajes. Cambiar la clave
invalida los tokens firmados con la anterior. Para comprobar la configuración:

```bash
python -c "from app.config.settings import JWTSettings; JWTSettings(); print('Configuración JWT válida')"
```

JWTSettings es independiente de la conexión PostgreSQL. Los comandos de datos
pueden usarse sin configurarla; las peticiones de autenticación que necesitan
firmar o validar tokens requieren una configuración JWT válida.

## Registrar un cliente

En Swagger, abrir POST /auth/registro, pulsar Try it out y enviar un ejemplo
ficticio con un correo libre:

```json
{
  "nombre": "Cliente de prueba",
  "email": "cuenta.nueva@example.com",
  "telefono": null,
  "password": "Una contraseña ficticia de ejemplo"
}
```

La contraseña debe tener de 15 a 128 caracteres, no ser solo espacios ni contener
el carácter nulo. Sus espacios exteriores se conservan. Nombre y correo sí se
normalizan. El teléfono es opcional.

El servidor asigna rol=cliente y crea la ficha y la cuenta en una transacción.
El correo debe estar libre tanto en usuarios como en clientes. No acepta rol,
activo o cliente_id y no vincula automáticamente una ficha comercial anterior.
Si falla el registro, no queda una ficha huérfana. Dos registros simultáneos del
mismo correo solo pueden crear una cuenta y una ficha.

Devuelve 201 con id, nombre, email, rol, activo, fecha_creacion y cliente_id.
No devuelve contraseña, hash ni token. Una entrada inválida produce 422; un
correo ocupado produce 409 con No se puede completar el registro con esos datos,
sin indicar en cuál de las tablas está ocupado. El registro guarda datos reales
en la base configurada: para practicar usar una identidad ficticia.

## Iniciar sesión

POST /auth/token recibe un formulario application/x-www-form-urlencoded, no JSON.
En Swagger, pulsar Try it out y completar:

- username: correo de la cuenta, aunque el campo se llame username.
- password: contraseña exacta, incluidos sus espacios.
- grant_type: password si se rellena; puede omitirse con esta implementación.
- scope, client_id y client_secret: dejar vacíos; no se usan para conceder roles.

Puede acceder una cuenta activa de cualquiera de los tres roles. Si es una
cuenta cliente, su ficha comercial también debe estar activa. El correo se
normaliza; la contraseña se comprueba con Argon2id y nunca se recorta.

La respuesta 200 tiene esta forma ilustrativa:

```json
{
  "access_token": "TOKEN_GENERADO_POR_EL_SERVIDOR",
  "token_type": "bearer",
  "expires_in": 1800
}
```

El token real es una credencial temporal: no compartirlo ni añadirlo al repositorio.
La respuesta usa Cache-Control: no-store y Pragma: no-cache. El login no crea
cuentas ni modifica contraseñas, roles o datos comerciales.

Correo inexistente, contraseña incorrecta, cuenta inactiva o ficha inactiva
devuelven el mismo 401: Credenciales no válidas, con WWW-Authenticate: Bearer.
Se comprueba también un hash ficticio cuando la cuenta no existe para reducir
diferencias de trabajo en la comprobación. Campos de formulario ausentes o
inválidos producen 422; nunca se incluyen los valores enviados en esos errores.

## Autorizar Swagger y consultar mi cuenta

1. Abrir http://127.0.0.1:8011/docs y recargar si ya estaba abierto.
2. Pulsar Authorize en la parte superior y localizar AccesoJWT.
3. Introducir el correo en username y la contraseña de la cuenta en password.
   Dejar los campos de cliente OAuth vacíos.
4. Pulsar Authorize y después Close. Swagger obtiene el token mediante /auth/token.
5. Abrir GET /auth/me, pulsar Try it out y Execute.
6. Comprobar 200 y los datos de la cuenta esperada, sin contraseña ni hash.

No hace falta copiar manualmente el token si se usa Authorize: Swagger envía
`Authorization: Bearer <token>`. Se puede utilizar el administrador creado mediante
el comando local o una cuenta de cliente registrada. No enviar credenciales reales
por chat ni mostrarlas en una captura.

/auth/me utiliza exclusivamente el ID del token, no un ID elegido mediante
parámetros. Consulta el estado y rol vigentes en PostgreSQL. Desactivar o eliminar
la cuenta, o desactivar la ficha comercial, impide acceder aunque el token no
haya caducado. Una cuenta válida devuelve sus datos públicos con Cache-Control:
no-store. No cambia cuentas, pedidos ni existencias.

Si falta el token, está alterado, caducado, firmado con otra clave o algoritmo,
o apunta a una cuenta no disponible, devuelve 401 con Credenciales no válidas.
Para comprobar el rechazo sin token, pulsar Authorize > Logout > Close y repetir
/auth/me. Al caducar, iniciar sesión otra vez.

Logout en Swagger solo retira la credencial de ese navegador. No revoca un token
copiado previamente: seguirá siendo válido hasta caducar mientras la cuenta siga
habilitada. No hay refresh tokens, ruta de logout ni recuperación de contraseña
en esta etapa.

## Qué contiene el token

Se firma con HS256, fijado en el código. Solo incluye sub (ID positivo del usuario
como texto), iat (instante de emisión) y exp (caducidad), expresados como segundos
UTC donde corresponde. No incluye rol, correo, contraseña ni hash. Su contenido
está codificado, no cifrado; la firma sirve para detectar cambios.

La validación exige esos campos, el algoritmo permitido y fechas correctas. El
rol se obtiene de la base, por lo que un cambio no depende de un rol antiguo en
el token. get_current_user entrega esa identidad a los controles de rol y propiedad.

## Límite de intentos

Se admiten cinco solicitudes a /auth/token por minuto y dirección cliente. Cuentan
éxitos, contraseñas incorrectas y formularios incompletos que alcanzan la dependencia.
La sexta devuelve 429 con Demasiados intentos. Inténtalo más tarde. Retry-After
indica los segundos de espera. Los rechazos no prolongan la ventana.

El control utiliza una ventana deslizante y un bloqueo entre hilos. Mantiene como
máximo 4096 direcciones activas; si se llena, nuevas direcciones reciben 429 hasta
que expire una ventana. Usa la dirección cliente recibida por la aplicación, no
lee X-Forwarded-For directamente desde la ruta.

Es un límite en memoria por proceso. Reiniciar el servidor lo reinicia; varias
instancias no comparten contadores. Antes de usar varios procesos o desplegar
tras un proxy habrá que compartir los contadores y configurar la confianza en
las direcciones del proxy. Para la instancia local actual se usa un solo proceso.

## Pruebas y archivos

```bash
python -m app.db.prepare_tests
python -m pytest -q
```

Las pruebas JWT utilizan claves ficticias explícitas y sustituyen get_jwt_settings
y el limitador en las pruebas HTTP. No necesitan la clave local ni crear otro
secreto JWT en GitHub para ejecutar esta suite. Un servidor desplegado de la API
sí necesitará su propia clave privada de entorno.

Las cuentas se crean exclusivamente en phrenetic_test y se revierten o eliminan
al finalizar cada caso. Las pruebas cubren transacciones, registros simultáneos,
login, límites por IP, tokens inválidos, inactivos y la autorización de Swagger.

| Archivo | Responsabilidad |
|---|---|
| app/schemas/auth.py | RegistroCreate y TokenRead. |
| app/config/settings.py | Clave y duración en JWTSettings. |
| app/utils/tokens.py | Crear y validar tokens. |
| app/utils/rate_limit.py | Ventana de intentos por proceso. |
| app/services/auth.py | Registro transaccional y comprobación de credenciales. |
| app/api/auth.py | Las tres rutas de autenticación. |
| app/api/dependencies.py | Obtener cuenta vigente, configuración y limitador. |

[Referencia de API](api.md) · [Usuarios](usuarios.md) · [Pruebas](pruebas.md)


El canal opcional /ws/eventos autentica el primer mensaje y aplica permisos
por rol y propietario. No recibe tokens por URL ni aparece en Swagger.
Ver [la guía de WebSocket](websockets.md).
