# Retrospectiva — Phrenetic Shoes

Iván Martínez Sánchez · 9 de diciembre de 2026.
Contenido revisado y aprobado por el autor.
Corresponde a la tarea #29. No declara cerrada ni publicada la entrega final.

## Qué he construido

He desarrollado una aplicación de gestión de una zapatería: clientes, modelos,
variantes por talla y color, existencias y pedidos. El proyecto incorpora una
API con FastAPI, una base de datos PostgreSQL y una interfaz web. También he
trabajado con autenticación, permisos, avisos por correo, actualizaciones en
tiempo real, pruebas automáticas, Docker y despliegue en la nube.

Lo he realizado con ayuda de una herramienta de inteligencia artificial, pidiendo
explicaciones y revisando el funcionamiento. Haber conseguido que funcione no
significa que domine todavía cada parte: necesito practicar para reproducir
estos pasos con más autonomía y comprender mejor el código.

## Qué he aprendido

He empezado a comprender cómo se relacionan las tres partes principales de una
aplicación. La interfaz recoge lo que hace el usuario, la API comprueba y procesa
la petición y la base de datos conserva la información. Por ejemplo, crear un
pedido requiere comprobar existencias, guardar sus líneas y descontar stock de
forma coherente; no consiste únicamente en mostrar un formulario.

También he practicado el trabajo con Git y GitHub: guardar cambios en commits,
trabajar en ramas, abrir una pull request y revisar los cambios antes de unirlos
a la rama principal. El tablero me ha ayudado a distinguir lo pendiente, lo que
está en desarrollo y lo que necesita revisión.

He aprendido a dar importancia a las comprobaciones. Ver una pantalla funcionar
es útil, pero también hay que revisar errores, permisos y casos como cancelar
dos veces un pedido o intentar descontar más stock del disponible. Las pruebas
automáticas ayudan a detectar que un cambio no estropee algo que ya funcionaba.

## Qué me ha costado más

Una de las partes más difíciles ha sido configurar los accesos y el correo:
cuentas, permisos, variables de entorno y servicios externos. He necesitado
orientación para distinguir las credenciales de cada servicio y entender dónde
se configura cada una sin publicarlas en GitHub.

También ha resultado complejo mantener coordinados el modelo de datos, los
scripts SQL, el diagrama, el código y la documentación cuando cambiaban los
requisitos. Un cambio aparentemente pequeño puede afectar a varias partes.

Otra dificultad ha sido distinguir el entorno local de la aplicación publicada.
Subir o fusionar código en GitHub no significa necesariamente que esa versión ya
esté funcionando en Render. Es necesario comprobar qué revisión está desplegada
y qué configuración utiliza cada entorno.

## Decisiones que me han ayudado

- Organizar el trabajo mediante tareas pequeñas con criterios de aceptación.
- Mantener los scripts SQL versionados y no reconstruir la base al arrancar.
- Separar los datos de pruebas de los de desarrollo y de la aplicación publicada.
- Revisar los cambios mediante PR y comprobar los resultados antes de integrarlos.
- Conservar guías de instalación, uso y mantenimiento para poder repetir los pasos.
- Diferenciar lo comprobado en un entorno simulado de lo verificado con un servicio real.

## Qué cambiaría en el próximo proyecto

Definiría antes qué debe hacer la primera versión y qué quedará para después.
Prepararía una lista corta de condiciones para dar por terminada cada tarea,
incluyendo funcionamiento, errores, permisos, pruebas y documentación.

Trabajaría en bloques más pequeños. Primero comprobaría un recorrido completo y
sencillo; después añadiría funciones. Antes de empezar otro bloque, intentaría
explicar con mis palabras qué archivos he cambiado, para qué sirve cada uno y
cómo sé que el resultado funciona.

También mantendría desde el principio una guía breve de los entornos y servicios:
qué hace cada uno, dónde se configura y cómo se comprueba. Esa guía indicaría los
nombres de las variables necesarias, nunca sus contraseñas o claves.

## Próximos pasos para ganar autonomía

1. Elegir una funcionalidad pequeña y seguir su recorrido desde la interfaz hasta la base de datos.
2. Explicar sus archivos con mis palabras y realizar un cambio sencillo con ayuda limitada.
3. Ejecutar sus pruebas y comprobar un caso correcto y un error previsto.
4. Practicar el flujo de rama, commit, PR, revisión e integración.
5. Repetir la instalación en un entorno aislado siguiendo los manuales y anotar qué instrucciones necesito aclarar.

## Evidencias y estado de entrega

La matriz de requisitos y las ejecuciones comprobadas se recogen en
[la revisión de entrega](https://github.com/ivanmartinezsanchez/Phrenetic_Shoes/pull/100).
El código y el historial están en
[Phrenetic_Shoes](https://github.com/ivanmartinezsanchez/Phrenetic_Shoes) y el trabajo
se organiza en el [tablero individual](https://github.com/users/ivanmartinezsanchez/projects/3).

La retrospectiva fue aprobada por el autor e integrada con la revisión de
requisitos #48 mediante la PR #100. La [guía de entrega](entrega.md) reúne las
instrucciones y evidencias. La publicación de la versión final y el cierre de
#29 siguen pendientes.
