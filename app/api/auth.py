from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, get_db, get_jwt_settings, get_login_limiter
from app.config.settings import JWTSettings
from app.modelos import Usuario
from app.schemas.auth import RegistroCreate, TokenRead, MFAChallengeRead, MFAVerify
from app.schemas.usuario import UsuarioRead
from app.services.auth import InvalidCredentialsError, login_user, register_customer
from app.utils.logger import log_http_error
from app.utils.rate_limit import LoginRateLimiter

router = APIRouter(prefix="/auth", tags=["Autenticación"])


@router.post(
    "/registro",
    response_model=UsuarioRead,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar una cuenta temporal de tres horas",
    description=(
        "Permite elegir cliente, operador o administrador; todos los registros públicos caducan a las tres horas. "
        "Solo el rol cliente crea una ficha comercial. No permite vincular fichas existentes por ID. "
        "No devuelve contraseña, hash ni token; no inicia sesión automáticamente."
    ),
    responses={
        409: {"description": "No se puede completar el registro con esos datos."},
        422: {"description": "Datos inválidos o campos adicionales."},
    },
)
def register_account(
    data: RegistroCreate,
    session: Annotated[Session, Depends(get_db)],
) -> Usuario:
    return register_customer(session, data)


def check_login_rate_limit(
    request: Request,
    limiter: Annotated[LoginRateLimiter, Depends(get_login_limiter)],
) -> None:
    address = request.client.host if request.client else "unknown"
    retry_after = limiter.retry_after(address)
    if retry_after is not None:
        log_http_error(request, 429, "Límite de autenticación")
        raise HTTPException(
            status_code=429, detail="Demasiados intentos. Inténtalo más tarde",
            headers={"Retry-After": str(retry_after)},
        )


@router.post(
    "/token",
    response_model=TokenRead | MFAChallengeRead,
    dependencies=[Depends(check_login_rate_limit)],
    summary="Iniciar sesión y obtener un token",
    description=(
        "Enviar formulario: username contiene el correo y password la contraseña exacta. "
        "No es un cuerpo JSON. Administradores reciben un desafío de código por correo antes del token. "
        "Las demás cuentas reciben un token temporal limitado por su caducidad. "
        "Límite de cinco solicitudes por minuto e IP, incluidos los éxitos. "
        "El límite es local a un proceso y se reinicia con el servidor."
    ),
    responses={
        401: {"description": "Credenciales incorrectas o cuenta inactiva."},
        429: {"description": "Límite alcanzado; consultar Retry-After."},
    },
)
def issue_token(
    request: Request,
    response: Response,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: Annotated[Session, Depends(get_db)],
    settings: Annotated[JWTSettings, Depends(get_jwt_settings)],
) -> TokenRead | MFAChallengeRead:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    try:
        return login_user(session, form.username, form.password, settings)
    except InvalidCredentialsError:
        log_http_error(request, 401, "Autenticación rechazada")
        raise HTTPException(
            status_code=401, detail="Credenciales no válidas",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None


@router.get(
    "/me",
    response_model=UsuarioRead,
    summary="Consultar mi cuenta autenticada",
    description=(
        "Requiere token Bearer válido. Consulta el estado y rol actuales en la base, "
        "sin devolver hash ni contraseña. Cuentas o fichas comerciales inactivas "
        "rechazan el acceso aunque el token no haya caducado."
    ),
    responses={401: {"description": "Token ausente, inválido o cuenta no disponible."}},
)
def read_my_account(
    response: Response,
    user: Annotated[Usuario, Depends(get_current_user)],
) -> Usuario:
    response.headers["Cache-Control"] = "no-store"
    return user


@router.post('/mfa/verificar',response_model=TokenRead,dependencies=[Depends(check_login_rate_limit)])
def verify_admin_code(data:MFAVerify,response:Response,session:Annotated[Session,Depends(get_db)],settings:Annotated[JWTSettings,Depends(get_jwt_settings)]):
    from app.services.mfa import verify_challenge
    from app.services.auth import token_for_user
    response.headers['Cache-Control']='no-store'
    response.headers['Pragma']='no-cache'
    user=verify_challenge(session,data.challenge_id,data.codigo.get_secret_value(),settings)
    try:
        return token_for_user(user,settings,mfa_verified=True)
    except InvalidCredentialsError:
        raise HTTPException(401,"Cuenta no disponible") from None
