"""Generar configuración Docker local sin reutilizar contraseñas del PostgreSQL nativo."""
import os
from pathlib import Path
from secrets import token_urlsafe
from dotenv import dotenv_values
from app.config.settings import MFASettings


def prepare(root: Path) -> None:
    folder = root / ".docker" / "secrets"
    folder.mkdir(parents=True, exist_ok=True)
    folder.parent.chmod(0o700)
    folder.chmod(0o700)
    for name in ("postgres_password", "app_db_password", "jwt_secret"):
        path = folder / name
        if not path.exists():
            with path.open("x", encoding="utf-8") as file:
                file.write(token_urlsafe(48) + "\n")
            # El directorio del host es privado; Docker monta cada fichero por
            # separado y el usuario no-root del contenedor necesita leerlo.
            path.chmod(0o444)
    # La credencial se monta en ejecución; no forma parte del contexto de imagen.
    local = dotenv_values(root / ".env") if (root / ".env").exists() else {}
    sender = local.get("MFA_SMTP_USER") or ""
    password = local.get("MFA_SMTP_PASSWORD") or ""
    MFASettings(MFA_SMTP_USER=sender, MFA_SMTP_PASSWORD=password, _env_file=None)
    if any(c in password for c in ("\x00", "\n", "\r")):
        raise ValueError("Credencial SMTP inválida")
    smtp_file = folder / "mfa_smtp_password"
    if not smtp_file.exists():
        smtp_file.write_text(password + "\n", encoding="utf-8")
        smtp_file.chmod(0o444)
    config = root / ".env.compose"
    if not config.exists():
        with config.open("x", encoding="utf-8") as file:
            file.write('DOCKER_HTTP_PORT=8013\nDOCKER_NOTIFICATIONS_ENABLED=false\n'
                       'DOCKER_WS_ALLOWED_ORIGINS=\'["http://127.0.0.1:8013","http://localhost:8013"]\'\n')
    current = config.read_text(encoding="utf-8")
    if not any(line.startswith("DOCKER_MFA_SMTP_USER=") for line in current.splitlines()):
        with config.open("a", encoding="utf-8") as file:
            file.write("\nDOCKER_MFA_SMTP_USER=" + sender + "\nDOCKER_MFA_REQUIRED=true\n")
    print("Configuración Docker preparada. Secretos existentes conservados; avisos de pedidos desactivados por defecto.")


if __name__ == "__main__":
    prepare(Path(__file__).resolve().parents[1])
