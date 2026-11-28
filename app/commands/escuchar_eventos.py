"""Cliente local de demostración; el token no se guarda ni se pasa por argumentos."""

import getpass
import json
import random
import sys
import time
import urllib.error
import urllib.request
import warnings

from websockets.sync.client import connect
from websockets.exceptions import ConnectionClosed, WebSocketException, InvalidStatus

API = "http://127.0.0.1:8011"
CHANNEL = "ws://127.0.0.1:8011/ws/eventos"


def recover_state(token):
    """Consultar de nuevo el estado permitido; no reconstruir stock sumando avisos."""
    for resource in ("productos", "pedidos"):
        request = urllib.request.Request(API + "/" + resource,
            headers={"Authorization": "Bearer " + token})
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                data = json.load(response)
            print(resource + ": " + str(data["total"]) + " coincidencias accesibles")
        except urllib.error.HTTPError as error:
            print(resource + ": consulta rechazada, HTTP " + str(error.code))
        except (urllib.error.URLError, ValueError, OSError):
            print(resource + ": no se pudo recuperar el estado; consultar la API de nuevo")


def main():
    if not sys.stdin.isatty():
        print("Ejecutar en una terminal interactiva; no pasar tokens mediante tuberías.")
        return 2
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            token = getpass.getpass("Token de Swagger (entrada oculta): ")
        if not token or len(token) > 3500:
            print("Se requiere un token válido.")
            return 2
        failures = 0
        while failures < 6:
            try:
                with connect(CHANNEL, origin=API, max_size=4096, open_timeout=5, close_timeout=1) as socket:
                    socket.send(json.dumps({"tipo": "autenticar", "token": token}))
                    ready = json.loads(socket.recv(timeout=6))
                    if ready.get("tipo") != "conexion.lista":
                        print("El canal no confirmó la conexión.")
                        return 1
                    print("Conexión autenticada. Ctrl+C para terminar.")
                    recover_state(token)
                    for raw in socket:
                        event = json.loads(raw)
                        print(json.dumps(event, ensure_ascii=False))
                        if event.get("tipo") in {"catalogo.actualizado", "pedido.creado", "pedido.estado_actualizado"}:
                            recover_state(token)
            except ConnectionClosed as error:
                if error.rcvd is not None and error.rcvd.code == 1008:
                    print("Sesión rechazada o modificada. Iniciar sesión de nuevo y volver a ejecutar.")
                    return 1
                print("Canal desconectado; se intentará recuperar.")
            except InvalidStatus:
                print("Canal rechazado. Comprobar WS_ENABLED, origen y configuración del servidor.")
                return 1
            except (OSError, TimeoutError, ValueError, WebSocketException):
                print("Canal no disponible; se intentará recuperar.")
            failures += 1
            if failures < 6:
                delay = min(30, 2 ** (failures - 1) * random.uniform(0.8, 1.2))
                print("Reconectando en " + str(round(delay, 1)) + " segundos...")
                time.sleep(delay)
        print("No se recuperó el canal. La API sigue siendo el medio para consultar el estado.")
        return 1
    except (KeyboardInterrupt, EOFError):
        print("Escucha terminada.")
        return 130
    except getpass.GetPassWarning:
        print("La terminal no permite ocultar el token; operación cancelada.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
