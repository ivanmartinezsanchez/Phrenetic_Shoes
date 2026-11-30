# Gmail API para el doble factor de Phrenetic Shoes

## Qué cambia

Render Free bloquea SMTP. La aplicación puede enviar el mismo código mediante
Gmail API sobre HTTPS, conservando el remitente y tomando el destinatario de la
cuenta administradora. No se usa un cron para los códigos de acceso.

El transporte local sigue siendo SMTP por defecto. No se han cambiado .env ni
las credenciales del Docker de 8013. Activar gmail_api solo después de disponer
de la autorización Google y comprobarla.

## Variables

```dotenv
MFA_REQUIRED=true
MFA_EMAIL_TRANSPORT=gmail_api
MFA_SMTP_USER=TU_CUENTA_REMITENTE@gmail.com
MFA_GMAIL_CLIENT_ID=
MFA_GMAIL_CLIENT_SECRET=
MFA_GMAIL_REFRESH_TOKEN=
MFA_SMTP_TIMEOUT_SECONDS=5
```

Por compatibilidad, MFA_SMTP_USER sigue siendo el nombre de la variable del
remitente también con Gmail API. La contraseña de aplicación SMTP no sustituye
client_secret ni refresh_token. Los access tokens son temporales y se renuevan
en memoria por envío; no se guardan en la base ni en archivos.

MFA_SMTP_TIMEOUT_SECONDS limita las fases de las llamadas HTTPS, igual que
limitaba la conexión SMTP. No es una garantía de duración total de ambas
peticiones. Si la renovación o el envío fallan, se rechaza el login sin JWT y
el usuario recibe un mensaje genérico, sin la respuesta privada de Google.

## Preparación guiada: pasos que requieren al propietario

Hacer estos pasos con la cuenta Google que realmente enviará los códigos. No
crear una cuenta remitente diferente ni aceptar planes de pago para esta función.
No introducir secretos en la conversación, capturas, Git o archivos de ejemplo.

1. Abrir Google Cloud Console con la cuenta remitente y preparar un proyecto
   dedicado a la autorización de Gmail. Habilitar Gmail API, no Cloud Run ni
   Cloud SQL. Esta elección no despliega servicios de alojamiento.
2. Revisar la opción oficial **Personal mode** si la consola la ofrece: solo
   el creador autoriza acceso a su propio Gmail. Los administradores de la tienda
   reciben mensajes, pero no autorizan acceso a sus buzones. El modo personal
   tiene restricciones de uso y no se puede convertir después en una app
   External/Internal; revisar esa decisión en la consola antes de aceptarla.
3. Configurar el cliente OAuth y solicitar únicamente el permiso de envío:
   `https://www.googleapis.com/auth/gmail.send`. No solicitar lectura o borrado
   de correo. El cliente y la autorización deben pertenecer al mismo proyecto.
4. Obtener una autorización offline y su refresh token siguiendo el flujo de
   Google. Podemos hacerlo juntos cuando lleguemos a la consola. La contraseña
   de Gmail no se guarda en la aplicación.
5. Si se usa **OAuth 2.0 Playground** oficial de Google como herramienta manual,
   utilizar un cliente OAuth propio compatible: tipo Web con la URI autorizada
   `https://developers.google.com/oauthplayground`; activar **Use your own OAuth
   credentials**, introducir sus datos allí y autorizar solo gmail.send desde
   la cuenta remitente. No usar credenciales predeterminadas del Playground
   como configuración permanente de Phrenetic Shoes. Comprobar el flujo exacto
   permitido por el modo del proyecto antes de cambiar sus URI.
6. Copiar client_id, client_secret y refresh_token exclusivamente a la
   configuración privada elegida. No copiar el access_token al campo de refresh.
7. Probar primero el remitente y destinatario esperados y completar un login
   administrativo con datos conocidos. Solo después configurar los secretos de
   Render con autorización del propietario y mantener MFA_REQUIRED=true.

No ejecutar estos pasos automáticamente para aceptar consentimientos, crear
credenciales o cambiar permisos. El propietario revisa y completa la
autorización de Gmail en Google. Si la consola presenta otra modalidad,
verificación o advertencia, revisar su causa antes de seguir.

## Caducidad y revocación

Google documenta que los refresh tokens de aplicaciones External en estado
Testing normalmente caducan a los siete días para permisos como Gmail. No
tratar una prueba en Testing como una autorización permanente de producción.
Si Personal mode no es aplicable, revisar el modo de publicación y los
requisitos de verificación que correspondan antes de desplegar.

Incluso con una configuración válida, el propietario puede revocar acceso y
Google puede invalidar tokens por sus políticas. Hay que volver a autorizar
si Google los rechaza, no desactivar el segundo factor ni usar SMTP como
fallback silencioso. El código de administrador sigue durando cinco minutos.

## Qué hace el código

1. app/services/mfa.py prepara el mensaje y elige smtp o gmail_api.
2. app/services/gmail_delivery.py renueva un access token en el endpoint fijo
   de OAuth de Google, con client ID, secreto y refresh token privados.
3. Codifica el MIME como base64url y lo envía a users/me/messages/send por HTTPS.
4. Valida las respuestas y oculta sus errores. No reintenta un envío incierto
   ni abre una conexión SMTP en el transporte gmail_api.

Las pruebas usan MockTransport con credenciales ficticias y cubren destinatario,
contenido, renovación, errores HTTP, respuestas inválidas, timeout y ausencia
de secretos en mensajes. No acreditan entrega real de Gmail API; esa comprobación
requiere las credenciales y la autorización del propietario.

## Fuentes

- [Envío MIME y base64url](https://developers.google.com/workspace/gmail/api/guides/sending).
- [Renovación OAuth offline](https://developers.google.com/identity/protocols/oauth2/web-server#offline).
- [Caducidad de refresh tokens](https://developers.google.com/identity/protocols/oauth2/).
- [Modo personal y excepciones de verificación](https://support.google.com/cloud/answer/13464323?hl=en).
- [Google OAuth 2.0 Playground](https://developers.google.com/oauthplayground/).
