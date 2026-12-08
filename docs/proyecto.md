# Tecnologías y organización individual

Se conserva la selección del proyecto de origen. Las versiones probadas
se fijan en requirements.txt y .python-version.

| Componente | Elección | Motivo y revisión |
|---|---|---|
| API | FastAPI y Uvicorn | Validación y Swagger del stack acordado. Flask o Django requerirían adaptar la estructura. |
| Datos | PostgreSQL 18.6 | Conserva restricciones y trigger de SKU. SQLite requeriría adaptar el SQL. |
| Acceso | SQLAlchemy 2.0 y Psycopg | Modelos y consultas sobre la base existente. |
| Pruebas | pytest y TestClient | Reglas de negocio y respuestas HTTP. |
| Configuración | Pydantic Settings y dotenv | Lectura y validación de valores locales. |
| Esquema | SQL versionado | Punto de partida sencillo. Valorar Alembic cuando aumenten los cambios de estructura. |

## Organización

Iván desarrolla todas las funcionalidades y revisa cada entrega antes de integrarla.
Flujo de Backlog a Ready, In progress, In review y Done.
Una tarjeta de implementación activa cada vez.
In review significa comprobar pruebas, instrucciones y diff antes de integrar.

Áreas de infraestructura, clientes, catálogo, variantes-stock, pedidos y entrega.
Cada historia incluye validación, endpoint, pruebas y documentación.
Commits en inglés. La rama main conserva entregas comprobadas. Crear una rama por tarjeta.

## Modelo actual

Ocho tablas y siete relaciones: cinco tablas comerciales, usuarios, notificaciones
y desafios_mfa. Usuarios mantiene el enlace opcional con clientes; notificaciones
pertenece a pedidos y desafios_mfa a usuarios. Los detalles guardan cantidad y precio histórico.
Los subtotales y el total se calculan al consultar.
El catálogo de ejemplo contiene seis variantes entre 45 combinaciones posibles.
Para ampliar a otros modelos habrá que acordar códigos de SKU y actualizar la función SQL.

Las cuentas tienen roles admin, operador y cliente. Una cuenta cliente requiere
ficha comercial única; el personal no la tiene. La estructura y el comando local
de administrador se complementan con registro, login JWT y /auth/me. La aplicación
de permisos comerciales aplica roles y propiedad; ver [permisos](permisos.md). Ver [usuarios](usuarios.md) y
[autenticación](autenticacion.md).


## Entregas y documentación

El despliegue y sus comprobaciones se entregaron en #45; los recorridos de
navegador, correo simulado y MFA, en #46 mediante la PR #96. Las evidencias cloud
y las pruebas aisladas tienen alcances distintos: consultar
[despliegue-evidencias.md](despliegue-evidencias.md) y [pruebas.md](pruebas.md).
El README es el índice de instalación, uso y operación. #47 consolida los manuales
y actualiza el diagrama a las ocho entidades del esquema actual.
