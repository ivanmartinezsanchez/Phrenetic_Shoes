"""Proceso explícito: consulta, una pasada o seguimiento continuo con --watch."""
import argparse
import time

from sqlalchemy import func, select
from app.config.settings import NotificationSettings
from app.db.session import get_session_factory
from app.modelos.notificacion import Notificacion
from app.services.notifications import deliver_one


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Consultar o procesar avisos de pruebas con reintentos")
    parser.add_argument("--send", action="store_true", help="Autoriza contactar con Resend; sin este indicador solo consulta")
    parser.add_argument("--limit", type=int, default=1, help="Máximo de avisos por pasada (1–20)")
    parser.add_argument("--watch", action="store_true", help="Repetir pasadas hasta Ctrl+C; requiere --send")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 20:
        parser.error("limit debe estar entre 1 y 20")
    if args.watch and not args.send:
        parser.error("--watch requiere --send")
    try:
        if not args.send:
            with get_session_factory()() as session:
                rows = session.execute(select(Notificacion.estado, func.count()).group_by(Notificacion.estado)).all()
                states = ", ".join(f"{state}: {count}" for state, count in sorted(rows)) or "sin avisos"
                print(f"Estados: {states}. No se ha enviado ningún correo.")
            return 0
        while True:
            settings = NotificationSettings()
            processed = 0
            for _ in range(args.limit):
                with get_session_factory()() as session:
                    if not deliver_one(session, settings):
                        break
                    processed += 1
            print(f"Avisos procesados: {processed}. Los futuros reintentos respetan su calendario.")
            if not args.watch:
                return 0
            time.sleep(settings.NOTIFICATIONS_POLL_SECONDS)
    except KeyboardInterrupt:
        print("Proceso detenido. El estado y el calendario permanecen en PostgreSQL.")
        return 0
    except Exception:
        print("Proceso interrumpido. Revisa configuración y estados sin reiniciar avisos manualmente.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
