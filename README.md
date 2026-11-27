# Zapatería Phrenetic

Proyecto individual de **Iván Martínez Sánchez** para el Bootcamp de Inteligencia Artificial.

API de clientes, catálogo, variantes por talla y color, pedidos y existencias.
El punto de partida incluye esquema SQL, ejemplos, pruebas de restricciones y diagrama.
La API está pendiente de implementación.

## Catálogo

- Modelos Varela, WaveSound y MonicaOsmo.
- Tallas 36, 37, 38, 39 y 40.
- Colores verde, amarillo y rojo.
- Precio común a todas las variantes de un modelo, en EUR con IVA incluido.
- SKU automático con códigos VAR, WAVE, MON y colores VER, AMA, ROJ.

Los precios de ejemplo son 49,90 €, 69,90 € y 89,90 € respectivamente.
La carga contiene dos clientes ficticios, tres modelos y seis variantes.

## Preparar el entorno en Windows

Python 3.12.10 de 64 bits y PostgreSQL 18.6.
Desde la raíz ejecutar, en orden:

    py -3.12 -m venv .venv
    .venv/Scripts/python.exe -m pip install -r requirements.txt
    .venv/Scripts/python.exe -m pip check

En VS Code seleccionar el intérprete .venv/Scripts/python.exe.
La configuración de ejemplo está en .env.example. Copiarla a .env y completar valores locales.

## Documentación

- [Crear la base y comprobar restricciones](database/README.md).
- [Diagrama y diccionario](docs/modelo-datos/README.md).
- [Diagrama SVG](docs/modelo-datos/diagrama-zapateria.svg).
- [HTML responsive](docs/modelo-datos/modelo-zapateria.html).
- [Tecnologías y organización individual](docs/proyecto.md).
- [Enunciado de referencia](Enunciado/README.md).

Las bases independientes se llamarán phrenetic_dev y phrenetic_test.
Para crearlas en pgAdmin, seguir la guía SQL.

## Procedencia

Adaptado del trabajo del Equipo 3, Carmen, Iván, Octavio y Valentina,
en [proyect-crud-equipo3](https://github.com/carmenlareo/proyect-crud-equipo3).
El enunciado procede de [Factoria F5 Madrid](https://github.com/Factoria-F5-madrid/IA-Project-CRUD).

## Tablero individual

[Kanban de Phrenetic](https://github.com/users/ivanmartinezsanchez/projects/3).

## Comprobaciones iniciales

Esquema, ejemplos y ocho pruebas de restricciones comprobados en PostgreSQL 18.6 temporal. Recuentos 2/3/6/0/0 y SKU VAR, WAVE y MON verificados. La creación en tu servidor local se realiza desde pgAdmin siguiendo database/README.md.
