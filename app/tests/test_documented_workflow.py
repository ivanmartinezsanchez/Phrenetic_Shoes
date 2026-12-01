"""Recorrido de la guía usando ejemplos publicados en OpenAPI y datos aislados."""

from copy import deepcopy


def test_swagger_examples_cover_the_documented_workflow(staff_client, auth_runtime, db_session, monkeypatch):
    specification = staff_client.get("/openapi.json").json()
    schemas = specification["components"]["schemas"]
    covered = set()

    def request(method, template, expected=200, *, path=None, body=None):
        covered.add((method, template))
        kwargs = {} if body is None else {"json": body}
        response = getattr(staff_client, method)(path or template, **kwargs)
        assert response.status_code == expected, response.text
        return response

    def example(name):
        return deepcopy(schemas[name]["examples"][0])

    assert request("get", "/health").json() == {"status": "ok"}
    account = request("post", "/auth/registro", 201, body=example("RegistroCreate")).json()
    assert account["rol"] == "cliente" and account["cliente_id"] is not None
    covered.add(("post", "/auth/token"))
    credentials = example("RegistroCreate")
    login = staff_client.post("/auth/token", data={"username": credentials["email"], "password": credentials["password"]})
    assert login.status_code == 200
    assert login.json()["token_type"] == "bearer"
    covered.add(("get", "/auth/me"))
    mine = staff_client.get("/auth/me", headers={"Authorization": "Bearer " + login.json()["access_token"]})
    assert mine.status_code == 200 and mine.json()["id"] == account["id"]


    customer_body = example("ClienteCreate")
    customer = request("post", "/clientes", 201, body=customer_body).json()
    request("get", "/clientes")
    customer_path = f"/clientes/{customer['id']}"
    request("get", "/clientes/{cliente_id}", path=customer_path)
    request("put", "/clientes/{cliente_id}", path=customer_path, body=customer_body)

    product_body = example("ProductoCreate")
    product = request("post", "/productos", 201, body=product_body).json()
    request("get", "/productos")
    product_path = f"/productos/{product['id']}"
    request("get", "/productos/{producto_id}", path=product_path)
    request("put", "/productos/{producto_id}", path=product_path, body=product_body)

    variant_body = {**example("VarianteCreate"), "producto_id": product["id"]}
    variant = request("post", "/variantes", 201, body=variant_body).json()
    variant_path = f"/variantes/{variant['id']}"
    request("get", "/variantes/{variante_id}", path=variant_path)
    request("get", "/variantes/sku/{sku}", path=f"/variantes/sku/{variant['sku']}")
    replenished = request("post", "/variantes/{variante_id}/reposiciones", path=variant_path+"/reposiciones", body=example("ReposicionCreate"))
    assert replenished.json()["stock"] == 8
    adjusted = request("post", "/variantes/{variante_id}/ajustes", path=variant_path+"/ajustes", body=example("AjusteStockCreate"))
    assert adjusted.json()["stock"] == 6

    order_body = example("PedidoCreate")
    order_body["cliente_id"] = customer["id"]
    order_body["lineas"][0]["variante_id"] = variant["id"]
    first = request("post", "/pedidos", 201, body=order_body).json()
    assert first["total"] == "99.80"
    request("get", "/pedidos")
    request("get", "/pedidos/{pedido_id}", path=f"/pedidos/{first['id']}")
    request("post", "/pedidos/{pedido_id}/completar", path=f"/pedidos/{first['id']}/completar")
    second = request("post", "/pedidos", 201, body=order_body).json()
    request("post", "/pedidos/{pedido_id}/cancelar", path=f"/pedidos/{second['id']}/cancelar")
    download = request("get", "/pedidos/exportar.csv", path=f"/pedidos/exportar.csv?cliente_id={customer['id']}&estado=cancelado")
    assert b"99.80" in download.content
    assert staff_client.get(variant_path).json()["stock"] == 4

    request("delete", "/variantes/{variante_id}", path=variant_path)
    request("delete", "/productos/{producto_id}", path=product_path)
    request("delete", "/clientes/{cliente_id}", path=customer_path)
    request("post", "/clientes/{cliente_id}/reactivar", path=customer_path+"/reactivar")
    request("post", "/productos/{producto_id}/reactivar", path=product_path+"/reactivar")
    request("post", "/variantes/{variante_id}/reactivar", path=variant_path+"/reactivar")
    assert staff_client.get(f"/pedidos/{first['id']}").json()["estado"] == "completado"
    deleted = request("delete", "/clientes/{cliente_id}/definitivo",
                      path=customer_path + "/definitivo?confirmacion=true")
    assert deleted.json()["pedidos_eliminados"] == 2
    assert staff_client.get(customer_path).status_code == 404
    assert staff_client.get(f"/pedidos/{first['id']}").status_code == 404
    assert staff_client.get(variant_path).json()["stock"] == 4
    from app.modelos import Usuario
    from app.services import mfa
    from app.utils.tokens import decode_access_token
    from sqlalchemy import select
    admin_id=decode_access_token(staff_client.headers['Authorization'].split()[1],settings=auth_runtime[0])
    admin=db_session.get(Usuario,admin_id)
    codes=[]
    monkeypatch.setattr(mfa,'send_code',lambda recipient,code:codes.append(code))
    challenge=mfa.start_challenge(db_session,admin,auth_runtime[0])
    verified=request('post','/auth/mfa/verificar',body={'challenge_id':challenge.challenge_id,'codigo':codes[0]})
    assert verified.json()['token_type']=='bearer'
    expected = {(method, path) for path, operations in specification["paths"].items() for method in operations if method in {"get", "post", "put", "delete", "patch"}}
    assert covered == expected
