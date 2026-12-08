"""Consultar o borrar las cuentas temporales vencidas, sin contactar proveedores."""
import argparse
from app.db.session import get_session_factory
from app.services.temporary_accounts import cleanup_once,expired_ids


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true',help='Autoriza eliminar las cuentas vencidas y sus datos vinculados')
    parser.add_argument('--limit',type=int,default=100)
    args=parser.parse_args(argv)
    if not 1<=args.limit<=1000:parser.error('limit debe estar entre 1 y 1000')
    try:
        factory=get_session_factory()
        if not args.apply:
            with factory() as session:count=len(expired_ids(session,args.limit))
            print(f'Cuentas vencidas en el lote: {count}. Esta orden no ha borrado datos.')
            return 0
        result=cleanup_once(factory,args.limit)
        print('Limpieza temporal:',result)
        return 1 if result['failed'] else 0
    except Exception:
        print('No se pudo completar la limpieza; revisar configuración sin compartir secretos.')
        return 1


if __name__=='__main__':raise SystemExit(main())
