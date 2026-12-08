# Registro, sesión JWT y doble factor

## Qué permite la aplicación

El registro público permite elegir `cliente`, `operador` o `admin`. Es una
decisión expresa del proyecto: una persona que elija administrador recibe los
permisos reales de ese rol, sin aprobación posterior. El código por correo
comprueba el acceso al buzón; no acredita que esa persona sea personal de la tienda.

Todas las cuentas creadas mediante el registro duran tres horas desde el alta.
Al vencer se bloquean el inicio de sesión, las peticiones autenticadas y el canal
WebSocket. Se conservan la cuenta y su historial. Iniciar sesión de nuevo no
prolonga ese plazo. Las cuentas anteriores conservan `fecha_expiracion = NULL`
y son permanentes; desactivarlas sigue impidiendo el acceso.

| Ruta | Entrada | Resultado |
|---|---|---|
| POST /auth/registro | JSON de registro | Cuenta pública, sin contraseña ni token. |
| POST /auth/token | Formulario con username y password | JWT o desafío MFA de administrador. |
| POST /auth/mfa/verificar | JSON con challenge_id y codigo | JWT tras un código correcto. |
| GET /auth/me | Authorization: Bearer con JWT | Datos y caducidad de la cuenta actual. |

## Preparar el entorno

Desde Git Bash, en la raíz y con el entorno activado:

```bash
python -m pip install -r requirements.txt
python -m pip check
```

Mantener la conexión PostgreSQL y las claves exclusivamente en `.env`.
`JWT_SECRET_KEY` debe ser aleatoria, de al menos 32 caracteres, y distinta de
las contraseñas. `JWT_ACCESS_TOKEN_MINUTES` vale 30 por defecto (entre 1 y 1440).
No reemplazar una clave existente sin intención: invalida sus tokens anteriores.

```bash
python -c "from app.config.settings import JWTSettings; JWTSettings(); print('Configuración JWT válida')"
```

La base debe tener las actualizaciones SQL correspondientes, incluida
`database/008_cuentas_temporales_mfa.sql`. No repetir el esquema inicial para
actualizar una base existente. La API no crea ni modifica tablas al arrancar.

## Registrar una cuenta

En la web, pulsar **Crear una cuenta de 3 horas**, completar los campos y elegir
el rol. Después del registro se vuelve al acceso: todavía no hay sesión.
En Swagger también se puede ejecutar `POST /auth/registro` con datos ficticios:

```json
{
  "nombre": "Persona de prueba",
  "email": "cuenta.nueva@example.com",
  "telefono": null,
  "password": "Una contraseña ficticia de ejemplo",
  "rol": "cliente"
}
```

Si se omite `rol`, se usa `cliente`. La contraseña admite de 15 a 128 caracteres,
no solo espacios ni carácter nulo; sus espacios exteriores se conservan. El
nombre y el correo se normalizan. El teléfono es opcional. Solo el rol cliente
crea también una ficha comercial, en la misma transacción. Personal y
administradores tienen `cliente_id = NULL`.

No se permite elegir `fecha_expiracion`, `activo`, `cliente_id` ni permanencia.
No se vincula una ficha comercial anterior por coincidir su correo. Un correo
ocupado en usuarios o clientes produce 409; una entrada inválida, 422. El alta
correcta devuelve 201, con `fecha_expiracion`, sin hash, contraseña ni JWT.

## Iniciar sesión en la web

1. Abrir `http://127.0.0.1:8011/app/`.
2. Escribir el correo registrado y la contraseña.
3. Un cliente u operador obtiene la sesión directamente si su cuenta sigue disponible.
4. Un administrador, con `MFA_REQUIRED=true`, ve el formulario de código.
5. Consultar el buzón registrado en esa cuenta e introducir los seis dígitos.
6. Un código correcto abre la sesión. En **Mi cuenta** aparece si es permanente
   o hasta qué instante está disponible.

La sesión se conserva solo en memoria, sin localStorage ni sessionStorage.
Recargar la página requiere identificarse otra vez. La caducidad del JWT nunca
supera la caducidad de la cuenta. Una cuenta cliente necesita también su ficha activa.

## Flujo de API para administradores

`POST /auth/token` recibe `application/x-www-form-urlencoded`, no JSON.
`username` es el correo; los campos OAuth de cliente y scope no conceden permisos.
Con contraseña válida y MFA activo, responde sin JWT:

```json
{"mfa_required": true, "challenge_id": "IDENTIFICADOR_DEVUELTO_POR_LA_API", "expires_in": 300}
```

Enviar ese identificador real y el código recibido a `POST /auth/mfa/verificar`:

```json
{"challenge_id": "IDENTIFICADOR_DEVUELTO_POR_LA_API", "codigo": "123456"}
```

Los marcadores ilustran el flujo; el identificador válido tiene 32 caracteres
hexadecimales y el código debe ser el recibido, no el del ejemplo. La verificación
correcta devuelve `access_token`, `token_type = bearer` y `expires_in`.
Usar `Authorization: Bearer <access_token>` en las peticiones posteriores.

El botón OAuth **Authorize** de Swagger hace un único intercambio de contraseña
y no completa este segundo paso. Para administradores usar la interfaz web o
un cliente HTTP que permita enviar el JWT obtenido tras verificar el código.
Para clientes y operadores, **Authorize** continúa funcionando con correo y contraseña.

## Configurar Gmail para el código

En `.env`, exclusivamente local:

```dotenv
MFA_REQUIRED=true
MFA_SMTP_USER=
MFA_SMTP_PASSWORD=
MFA_SMTP_TIMEOUT_SECONDS=5
```

`MFA_SMTP_USER` es el Gmail remitente. `MFA_SMTP_PASSWORD` es una contraseña
de aplicación de Google, no la contraseña habitual. La conexión utiliza
`smtp.gmail.com:465` con TLS. El destinatario siempre es el correo de la cuenta
administradora que está entrando. Esta configuración es independiente de Resend
y de los avisos de pedidos.

1. Entrar en la cuenta Google que enviará el correo.
2. Activar la verificación en dos pasos si falta.
3. Crear una contraseña de aplicación para PhreneticShoes.
4. Copiarla solo a `MFA_SMTP_PASSWORD` del `.env` local y guardar.
5. Activar `MFA_REQUIRED=true` cuando la configuración esté preparada y reiniciar la API.
6. Probar el acceso con una cuenta administradora existente; comprobar remitente
   y destinatario y completar el código en la web.

Si la opción no aparece, comprobar las condiciones de la cuenta en la
[ayuda oficial de Google](https://support.google.com/accounts/answer/185833?hl=es).
No publicar secretos ni códigos, ni incluirlos en capturas o mensajes. El valor
`MFA_REQUIRED=false` omite el segundo factor para preparar el entorno; no equivale
a tenerlo funcionando. La plantilla lo activa por defecto.

## Límites, errores y conservación

El código dura cinco minutos, admite cinco intentos y solo se usa una vez.
Se almacena su HMAC, no el texto del código. Un desafío nuevo invalida los
anteriores; hay una espera mínima de 60 segundos entre envíos para una cuenta.
El login y la verificación tienen además límite de cinco solicitudes por minuto
y dirección cliente, en memoria por proceso. Varias instancias necesitan un
limitador compartido y configuración explícita de confianza en el proxy.

Credenciales incorrectas, cuentas caducadas o desactivadas y códigos inválidos
no conceden sesión. Los fallos SMTP devuelven 503 sin JWT ni detalles privados.
El correo no cambia el pedido, el stock ni la contraseña del administrador.
Las respuestas de sesión indican `Cache-Control: no-store`.

El JWT usa HS256 y contiene `sub`, `iat` y `exp`; tras MFA incluye la prueba
`mfa_verified`. No contiene contraseñas, correo ni rol. El servidor consulta
el rol y el estado actuales en PostgreSQL en cada autorización. El token está
firmado, no cifrado. Cerrar sesión elimina la copia del navegador; no revoca
otras copias válidas. No hay refresh tokens ni recuperación de contraseña.

## Pruebas y archivos

```bash
python -m app.db.prepare_tests
python -m pytest app/tests/test_mfa_expiry.py app/tests/test_auth.py -q
```

Las pruebas usan cuentas ficticias y sustituyen SMTP; no envían correos reales.
Se verifican roles, duración, datos preservados, códigos, reintentos, replay,
fallos de envío, JWT y bloqueo HTTP/WebSocket tras caducar.

| Archivo | Responsabilidad |
|---|---|
| app/schemas/auth.py | Entradas de registro, login y código. |
| app/services/auth.py | Registro transaccional, contraseña y emisión de sesión. |
| app/services/mfa.py | Desafíos, verificación y envío SMTP. |
| app/modelos/desafio_mfa.py | Persistencia del desafío sin código en claro. |
| app/utils/tokens.py | Firma, caducidad y prueba de MFA del JWT. |
| app/api/auth.py | Rutas de autenticación. |
| app/api/dependencies.py | Estado actual de cuenta y autorización HTTP. |
| app/services/events.py | Autenticación y caducidad del canal WebSocket. |
| frontend/js/auth.js | Sesión y desafío en memoria. |
| frontend/js/app.js | Formularios y mensajes de registro y acceso. |

[Usuarios](usuarios.md) · [Permisos](permisos.md) · [Pruebas](pruebas.md)


## Gmail por HTTPS en Render

MFA_EMAIL_TRANSPORT=smtp conserva el envío local por contraseña de aplicación.
MFA_EMAIL_TRANSPORT=gmail_api selecciona renovación OAuth y envío HTTPS, sin
fallback SMTP y sin cambiar remitente o destinatario. Render Free necesita esta
segunda opción. Configuración y autorización: [Gmail API](gmail-api.md).
Las credenciales OAuth son distintas de la contraseña de aplicación; la entrega
real por la API se comprueba después de autorizar la cuenta remitente.


## Limpieza de cuentas vencidas

Las cuentas temporales vencidas y sus datos vinculados se eliminan automáticamente;
las permanentes (fecha_expiracion=NULL), incluida IvanMS, quedan excluidas.
El bloqueo de acceso sucede al vencer; el borrado depende del proceso y sus
intervalos. Ver [alcance, configuración y límites](limpieza-temporales.md).
