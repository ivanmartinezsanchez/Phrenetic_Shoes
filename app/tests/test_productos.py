from decimal import Decimal
from unittest.mock import Mock

import pytest
from sqlalchemy import event, func, select

from app.modelos import Producto, Variante
from app.services import productos as product_service


@pytest.mark.parametrize(
    "price, expected",
    [
        ("49.90", "49.90"),
        (49.9, "49.90"),
        (49, "49.00"),
        ("49.900", "49.90"),
        ("0.01", "0.01"),
        ("99999999.99", "99999999.99"),
    ],
)
def test_register_product_with_exact_money(staff_client, db_session, price, expected):
    response = staff_client.post("/productos", json={"nombre": "  CristianVarela  ", "precio": price})
    assert response.status_code == 201
    data = response.json()
    assert data == {
        "id": data["id"],
        "nombre": "CristianVarela",
        "marca": None,
        "descripcion": None,
        "precio": expected,
        "activo": True,
    }
    saved = db_session.get(Producto, data["id"])
    assert saved.precio == Decimal(expected)
    assert saved.activo is True


@pytest.mark.parametrize(
    "fields, brand, description",
    [
        ({}, None, None),
        ({"marca": None, "descripcion": None}, None, None),
        (
            {"marca": "  Phrenetic  ", "descripcion": "  Texto\ncon formato  "},
            "Phrenetic",
            "  Texto\ncon formato  ",
        ),
        ({"marca": "", "descripcion": ""}, "", ""),
    ],
)
def test_optional_product_fields(staff_client, fields, brand, description):
    response = staff_client.post(
        "/productos", json={"nombre": "WaveSound", "precio": "69.90", **fields}
    )
    assert response.status_code == 201
    assert response.json()["marca"] == brand
    assert response.json()["descripcion"] == description


@pytest.mark.parametrize(
    "changes",
    [
        {"nombre": ""},
        {"nombre": "   "},
        {"nombre": "x" * 151},
        {"nombre": None},
        {"nombre": 123},
        {"nombre": "Nombre\x00invalido"},
        {"marca": "x" * 81},
        {"marca": "Marca\x00invalida"},
        {"descripcion": "Texto\x00invalido"},
        {"descripcion": 123},
        {"precio": 0},
        {"precio": -1},
        {"precio": None},
        {"precio": True},
        {"precio": "NaN"},
        {"precio": "Infinity"},
        {"precio": "-Infinity"},
        {"precio": "0.001"},
        {"precio": "49.901"},
        {"precio": "100000000.00"},
        {"precio": "abc"},
        {"id": 1},
        {"activo": False},
        {"stock": 5},
    ],
)
def test_invalid_product_does_not_insert(staff_client, db_session, changes):
    before = db_session.scalar(select(func.count()).select_from(Producto))
    response = staff_client.post(
        "/productos", json={"nombre": "MonicaOsmo", "precio": "89.90", **changes}
    )
    assert response.status_code == 422
    assert db_session.scalar(select(func.count()).select_from(Producto)) == before


@pytest.mark.parametrize("payload", [{}, {"nombre": "CristianVarela"}, {"precio": "49.90"}])
def test_product_name_and_price_are_required(staff_client, payload):
    assert staff_client.post("/productos", json=payload).status_code == 422


def test_product_accepts_text_length_boundaries(staff_client):
    response = staff_client.post(
        "/productos",
        json={"nombre": "Ñ" * 150, "precio": "49.90", "marca": "M" * 80},
    )
    assert response.status_code == 201
    assert response.json()["nombre"] == "Ñ" * 150
    assert response.json()["marca"] == "M" * 80


def test_product_name_is_not_a_database_unique_key(staff_client):
    first = staff_client.post("/productos", json={"nombre": "CristianVarela", "precio": "49.90"})
    second = staff_client.post("/productos", json={"nombre": "CristianVarela", "precio": "59.90"})
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] != second.json()["id"]


def test_additional_model_name_can_be_registered(staff_client):
    response = staff_client.post(
        "/productos", json={"nombre": "Modelo adicional", "precio": "79.90"}
    )
    assert response.status_code == 201
    assert response.json()["nombre"] == "Modelo adicional"


def test_product_registration_logs_event_only(staff_client, monkeypatch):
    logger = Mock()
    monkeypatch.setattr(product_service, "logger", logger)
    response = staff_client.post(
        "/productos",
        json={"nombre": "Modelo de prueba", "precio": "49.90", "descripcion": "Texto privado"},
    )
    assert response.status_code == 201
    logger.info.assert_called_once_with("Modelo de calzado registrado")


def test_product_registration_is_documented(staff_client):
    specification = staff_client.get("/openapi.json").json()
    operation = specification["paths"]["/productos"]["post"]
    assert {"201", "422", "500"}.issubset(operation["responses"])
    assert "MonicaOsmo" in operation["description"]
    schema = specification["components"]["schemas"]["ProductoCreate"]
    assert set(schema["required"]) == {"nombre", "precio"}
    assert schema["additionalProperties"] is False
    price_schema = specification["components"]["schemas"]["ProductoRead"]["properties"]["precio"]
    assert price_schema["type"] == "string"

@pytest.fixture
def stored_catalog(db_session):
    products = [
        Producto(nombre="CristianVarela", precio=Decimal("49.90"), marca="Phrenetic", activo=True),
        Producto(nombre="WaveSound", precio=Decimal("69.90"), activo=True),
        Producto(nombre="MonicaOsmo", precio=Decimal("89.90"), activo=False),
        Producto(nombre="Modelo sin variantes", precio=Decimal("79.90"), activo=True),
    ]
    variants = [
        Variante(producto=products[0], talla="36", color="verde", stock=5),
        Variante(producto=products[0], talla="38", color="rojo", stock=0),
        Variante(producto=products[0], talla="40", color="amarillo", stock=4, activo=False),
        Variante(producto=products[1], talla="37", color="rojo", stock=7),
        Variante(producto=products[1], talla="39", color="verde", stock=0),
        Variante(producto=products[2], talla="38", color="verde", stock=2),
    ]
    db_session.add_all(products + variants)
    db_session.commit()
    expected = []
    for product in products:
        expected.append(
            {
                "id": product.id,
                "nombre": product.nombre,
                "marca": product.marca,
                "descripcion": product.descripcion,
                "precio": f"{product.precio:.2f}",
                "activo": product.activo,
                "variantes": sorted(
                    [
                        {
                            "id": variant.id,
                            "producto_id": variant.producto_id,
                            "sku": variant.sku,
                            "talla": variant.talla,
                            "color": variant.color,
                            "stock": variant.stock,
                            "activo": variant.activo,
                        }
                        for variant in variants if variant.producto is product
                    ],
                    key=lambda item: item["id"],
                ),
            }
        )
    db_session.expunge_all()
    return sorted(expected, key=lambda item: item["id"])


def test_empty_catalog(staff_client):
    response = staff_client.get("/productos")
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "limit": 20, "offset": 0}


def test_catalog_lists_models_with_their_variants(staff_client, stored_catalog):
    response = staff_client.get("/productos")
    assert response.status_code == 200
    assert response.json() == {
        "items": stored_catalog, "total": 4, "limit": 20, "offset": 0
    }


def test_catalog_counts_models_and_paginates_in_id_order(staff_client, stored_catalog):
    first = staff_client.get("/productos", params={"limit": 2})
    second = staff_client.get("/productos", params={"limit": 2, "offset": 2})
    assert first.status_code == second.status_code == 200
    assert first.json()["items"] == stored_catalog[:2]
    assert second.json()["items"] == stored_catalog[2:]
    assert first.json()["total"] == second.json()["total"] == 4


@pytest.mark.parametrize("offset", [100, 9223372036854775807])
def test_catalog_page_beyond_last_keeps_total(staff_client, stored_catalog, offset):
    response = staff_client.get("/productos", params={"limit": 100, "offset": offset})
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 4, "limit": 100, "offset": offset}


def test_model_search_is_case_insensitive(staff_client, stored_catalog):
    response = staff_client.get("/productos", params={"modelo": "wAvE"})
    assert response.status_code == 200
    assert response.json()["items"] == [stored_catalog[1]]
    assert response.json()["total"] == 1


@pytest.mark.parametrize(
    "search, name",
    [("%", "Modelo 100%"), ("_", "Modelo_A"), ("/", "Modelo/parte")],
)
def test_model_search_treats_special_characters_literally(
    staff_client, db_session, stored_catalog, search, name
):
    product = Producto(nombre=name, precio=Decimal("49.90"))
    db_session.add(product)
    db_session.commit()
    response = staff_client.get("/productos", params={"modelo": search})
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["nombre"] == name


def test_size_and_color_must_match_the_same_variant(staff_client, stored_catalog):
    response = staff_client.get("/productos", params={"talla": "36", "color": "rojo"})
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["total"] == 0


def test_matching_variants_are_projected_with_the_model(staff_client, stored_catalog):
    response = staff_client.get(
        "/productos",
        params={"modelo": "vAr", "talla": "36", "color": "verde", "disponible": "true"},
    )
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"] == [
        {**stored_catalog[0], "variantes": [stored_catalog[0]["variantes"][0]]}
    ]


def test_available_variants_require_both_active_states_and_stock(staff_client, stored_catalog):
    response = staff_client.get("/productos", params={"disponible": "true"})
    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert response.json()["items"] == [
        {**stored_catalog[0], "variantes": [stored_catalog[0]["variantes"][0]]},
        {**stored_catalog[1], "variantes": [stored_catalog[1]["variantes"][0]]},
    ]


def test_unavailable_filter_returns_matching_unavailable_variants(staff_client, stored_catalog):
    response = staff_client.get("/productos", params={"disponible": "false"})
    assert response.status_code == 200
    assert response.json()["total"] == 3
    assert response.json()["items"] == [
        {**stored_catalog[0], "variantes": stored_catalog[0]["variantes"][1:]},
        {**stored_catalog[1], "variantes": [stored_catalog[1]["variantes"][1]]},
        stored_catalog[2],
    ]


@pytest.mark.parametrize("active, indices", [(True, [0, 1, 3]), (False, [2])])
def test_product_state_filter(staff_client, stored_catalog, active, indices):
    response = staff_client.get("/productos", params={"activo": str(active).lower()})
    assert response.status_code == 200
    assert response.json()["items"] == [stored_catalog[index] for index in indices]
    assert response.json()["total"] == len(indices)


def test_inactive_product_cannot_match_available_filter(staff_client, stored_catalog):
    response = staff_client.get("/productos", params={"activo": "false", "disponible": "true"})
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["total"] == 0


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0}, {"limit": -1}, {"limit": 101}, {"limit": "abc"},
        {"offset": -1}, {"offset": 9223372036854775808}, {"offset": "abc"},
        {"talla": "41"}, {"talla": "36.5"}, {"color": "azul"}, {"color": "Verde"},
        {"disponible": "desconocido"}, {"activo": "desconocido"},
        {"modelo": ""}, {"modelo": "x" * 151}, {"modelo": "texto\x00invalido"},
    ],
)
def test_invalid_catalog_parameters(staff_client, stored_catalog, params):
    assert staff_client.get("/productos", params=params).status_code == 422


@pytest.mark.parametrize("index", [0, 2, 3])
def test_read_product_includes_all_variants(staff_client, stored_catalog, index):
    expected = stored_catalog[index]
    response = staff_client.get(f"/productos/{expected['id']}")
    assert response.status_code == 200
    assert response.json() == expected


def test_missing_product_returns_404(staff_client):
    response = staff_client.get("/productos/9223372036854775807")
    assert response.status_code == 404
    assert response.json() == {"detail": "El modelo de calzado no existe"}


@pytest.mark.parametrize("product_id", ["abc", "0", "-1", "9223372036854775808"])
def test_invalid_product_id(staff_client, product_id):
    assert staff_client.get(f"/productos/{product_id}").status_code == 422


def test_loaded_variant_collections_follow_each_query(staff_client, db_session, stored_catalog):
    product = db_session.get(Producto, stored_catalog[0]["id"])
    assert len(product.variantes) == 3
    filtered = staff_client.get("/productos", params={"modelo": "CristianVarela", "talla": "38"})
    assert filtered.status_code == 200
    assert filtered.json()["items"][0]["variantes"] == [stored_catalog[0]["variantes"][1]]
    complete = staff_client.get(f"/productos/{product.id}")
    assert complete.status_code == 200
    assert complete.json() == stored_catalog[0]


def test_catalog_loads_variants_without_per_product_queries(
    staff_client, test_engine, stored_catalog
):
    statements = []

    def count_queries(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(test_engine, "before_cursor_execute", count_queries)
    try:
        response = staff_client.get("/productos")
    finally:
        event.remove(test_engine, "before_cursor_execute", count_queries)

    assert response.status_code == 200
    assert response.json()["total"] == 4
    # Una consulta de autenticación y tres de catálogo, sin crecer por producto.
    assert len(statements) <= 4


def test_catalog_queries_are_documented(staff_client):
    specification = staff_client.get("/openapi.json").json()
    listing = specification["paths"]["/productos"]["get"]
    individual = specification["paths"]["/productos/{producto_id}"]["get"]
    names = {item["name"] for item in listing["parameters"]}
    assert {"limit", "offset", "modelo", "talla", "color", "disponible", "activo"} == names
    assert {"200", "404", "422"}.issubset(individual["responses"])


def test_replace_product_and_clear_optional_fields(staff_client, db_session, stored_catalog):
    original = stored_catalog[0]
    response = staff_client.put(
        f"/productos/{original['id']}",
        json={"nombre": original["nombre"], "precio": "59.9"},
    )
    assert response.status_code == 200
    assert response.json() == {
        **{k: v for k, v in original.items() if k != "variantes"},
        "precio": "59.90", "marca": None, "descripcion": None,
    }
    db_session.expunge_all()
    assert db_session.get(Producto, original["id"]).precio == Decimal("59.90")
    assert staff_client.get(f"/productos/{original['id']}").json()["variantes"] == original["variantes"]


def test_rename_model_without_variants(staff_client, stored_catalog):
    original = stored_catalog[3]
    response = staff_client.put(
        f"/productos/{original['id']}",
        json={"nombre": "  Nuevo modelo  ", "precio": "79.90", "marca": "Nueva marca", "descripcion": "Texto"},
    )
    assert response.status_code == 200
    assert response.json()["nombre"] == "Nuevo modelo"
    assert response.json()["marca"] == "Nueva marca"
    assert response.json()["descripcion"] == "Texto"


@pytest.mark.parametrize("name", ["WaveSound", "cristianvarela", "Nombre adicional"])
def test_rename_with_variants_rejects_entire_update(staff_client, stored_catalog, name):
    original = stored_catalog[0]
    response = staff_client.put(
        f"/productos/{original['id']}",
        json={"nombre": name, "precio": "99.90", "marca": "No guardar"},
    )
    assert response.status_code == 409
    assert staff_client.get(f"/productos/{original['id']}").json() == original


@pytest.mark.parametrize("payload", [
    {}, {"nombre": "CristianVarela"}, {"precio": "49.90"},
    {"nombre": "CristianVarela", "precio": 0},
    {"nombre": "CristianVarela", "precio": -1},
    {"nombre": "CristianVarela", "precio": "49.901"},
    {"nombre": "CristianVarela", "precio": "NaN"},
    {"nombre": "CristianVarela", "precio": "Infinity"},
    {"nombre": "CristianVarela", "precio": "100000000.00"},
    {"nombre": "", "precio": "49.90"},
    {"nombre": "x" * 151, "precio": "49.90"},
    {"nombre": "CristianVarela", "precio": "49.90", "marca": "x" * 81},
    {"nombre": "CristianVarela", "precio": "49.90", "descripcion": "texto\x00"},
    {"nombre": "CristianVarela", "precio": "49.90", "activo": True},
    {"nombre": "CristianVarela", "precio": "49.90", "id": 1},
])
def test_invalid_product_update_preserves_original(staff_client, stored_catalog, payload):
    original = stored_catalog[0]
    assert staff_client.put(f"/productos/{original['id']}", json=payload).status_code == 422
    assert staff_client.get(f"/productos/{original['id']}").json() == original


def test_edit_inactive_product_keeps_state(staff_client, stored_catalog):
    original = stored_catalog[2]
    response = staff_client.put(
        f"/productos/{original['id']}",
        json={"nombre": original["nombre"], "precio": "95.00"},
    )
    assert response.status_code == 200
    assert response.json()["activo"] is False


def test_product_deactivation_is_idempotent_and_removes_availability(staff_client, stored_catalog, monkeypatch):
    logger = Mock()
    monkeypatch.setattr(product_service, "logger", logger)
    original = stored_catalog[0]
    first = staff_client.delete(f"/productos/{original['id']}")
    repeated = staff_client.delete(f"/productos/{original['id']}")
    assert first.status_code == repeated.status_code == 200
    assert first.json() == repeated.json()
    assert first.json()["activo"] is False
    assert staff_client.get(f"/productos/{original['id']}").json() == {**original, "activo": False}
    available = staff_client.get("/productos", params={"modelo": "CristianVarela", "disponible": True}).json()
    assert available["total"] == 0
    logger.info.assert_called_once_with("Modelo de calzado desactivado")


def test_product_mutations_preserve_order_prices_and_stock(staff_client, db_session, stored_catalog):
    from app.modelos import Cliente, Pedido, DetallePedido

    original = stored_catalog[0]
    customer = Cliente(nombre="Prueba", email="historico@example.com")
    order = Pedido(cliente=customer)
    detail = DetallePedido(pedido=order, variante_id=original["variantes"][0]["id"], cantidad=2, precio_unitario=Decimal("49.90"))
    db_session.add(detail)
    db_session.commit()
    order_id, detail_id = order.id, detail.id
    db_session.expunge_all()
    assert staff_client.put(f"/productos/{original['id']}", json={"nombre": original["nombre"], "precio": "65.00"}).status_code == 200
    assert staff_client.delete(f"/productos/{original['id']}").status_code == 200
    db_session.expunge_all()
    saved = db_session.get(DetallePedido, detail_id)
    assert saved.precio_unitario == Decimal("49.90")
    assert saved.cantidad == 2
    assert saved.pedido_id == order_id
    assert db_session.get(Pedido, order_id).estado == "pendiente"
    for variant in original["variantes"]:
        saved_variant = db_session.get(Variante, variant["id"])
        assert saved_variant.stock == variant["stock"]
        assert saved_variant.sku == variant["sku"]
        assert saved_variant.activo == variant["activo"]


@pytest.mark.parametrize("method", ["put", "delete"])
@pytest.mark.parametrize("product_id, expected", [
    ("9223372036854775807", 404), ("abc", 422), ("0", 422),
    ("-1", 422), ("9223372036854775808", 422),
])
def test_product_mutation_invalid_or_missing_id(staff_client, method, product_id, expected):
    kwargs = {"json": {"nombre": "CristianVarela", "precio": "49.90"}} if method == "put" else {}
    assert getattr(staff_client, method)(f"/productos/{product_id}", **kwargs).status_code == expected


def test_product_update_logs_static_event(staff_client, stored_catalog, monkeypatch):
    logger = Mock()
    monkeypatch.setattr(product_service, "logger", logger)
    assert staff_client.put(f"/productos/{stored_catalog[0]['id']}", json={"nombre": "CristianVarela", "precio": "60.00"}).status_code == 200
    logger.info.assert_called_once_with("Modelo de calzado actualizado")


def test_product_mutations_documented(staff_client):
    methods = staff_client.get("/openapi.json").json()["paths"]["/productos/{producto_id}"]
    assert {"200", "404", "409", "422"}.issubset(methods["put"]["responses"])
    assert {"200", "404", "422"}.issubset(methods["delete"]["responses"])
