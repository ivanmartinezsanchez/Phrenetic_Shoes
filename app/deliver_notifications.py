"""python -m app.deliver_notifications [--send] [--limit 1]."""
import argparse
from sqlalchemy import func, select
from app.config.settings import NotificationSettings
from app.db.session import get_session_factory
from app.modelos.notificacion import Notificacion
from app.services.notifications import deliver_one


def main() -> int:
    parser = argparse.ArgumentParser(description="Consultar o enviar avisos pendientes de pruebas")
    parser.add_argument("--send", action="store_true", help="Enviar realmente a Resend; sin este indicador solo consulta")
    parser.add_argument("--limit", type=int, default=1)
    args = parser.parse_args()
    if not 1 <= args.limit <= 20:
        parser.error("limit debe estar entre 1 y 20")
    try:
        with get_session_factory()() as session:
            if not args.send:
                count = session.scalar(select(func.count()).select_from(Notificacion).where(Notificacion.estado == "pendiente"))
                print(f"Avisos pendientes: {count}. No se ha enviado ningún correo.")
                return 0
            settings = NotificationSettings()
            processed = 0
            for _ in range(args.limit):
                if not deliver_one(session, settings):
                    break
                processed += 1
            print(f"Avisos procesados: {processed}. Consultar estado: aceptada, fallida o incierta.")
        return 0
    except Exception:
        print("No se ha completado el proceso. Revisa configuración, esquema y estados; no repetir envíos inciertos.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
