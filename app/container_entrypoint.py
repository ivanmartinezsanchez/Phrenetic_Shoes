"""Leer secretos de ejecución; nunca se copian ni se imprimen en la imagen."""
import os
import sys
from pathlib import Path

SECRET_NAMES = ("DB_PASSWORD", "APP_DB_PASSWORD", "JWT_SECRET_KEY", "RESEND_API_KEY", "MFA_SMTP_PASSWORD")


def load_secrets(environ=None):
    env = os.environ if environ is None else environ
    for name in SECRET_NAMES:
        source = env.get(name + "_FILE")
        if not source:
            continue
        path = Path(source)
        value = path.read_text(encoding="utf-8").strip()
        if name == "MFA_SMTP_PASSWORD" and not value:
            env[name] = ""
            continue
        if not value or "\x00" in value or "\n" in value or "\r" in value:
            raise ValueError("Secreto vacío o inválido")
        env[name] = value


def main() -> int:
    try:
        load_secrets()
        if len(sys.argv) < 2:
            raise ValueError("Falta el comando")
        os.execvp(sys.argv[1], sys.argv[1:])
    except Exception:
        print("No se ha podido iniciar el contenedor; revisar comando y secretos locales.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
