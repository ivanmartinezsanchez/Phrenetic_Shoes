"""Evitar un check verde si faltan escenarios o no se confirmó la limpieza e2e."""
import argparse
import json
from pathlib import Path


MINIMUM_SCENARIOS = {'standard': 14, 'mail': 2}


def verify_reports(output: Path) -> int:
    total=0
    for group,minimum in MINIMUM_SCENARIOS.items():
        path=output/group/'resultado.json'
        try:
            report=json.loads(path.read_text(encoding='utf-8'))
        except (OSError,ValueError):
            raise ValueError(f'Falta un informe válido del entorno {group}') from None
        if not isinstance(report,dict) or any(report.get(key)!='passed'
                for key in ('status','browser_tests','cleanup')):
            raise ValueError(f'Pruebas o limpieza sin confirmar en {group}')
        scenarios=report.get('scenarios')
        if not isinstance(scenarios,list) or len(scenarios)<minimum:
            raise ValueError(f'Faltan escenarios ejecutados en {group}')
        names=set()
        for scenario in scenarios:
            if not isinstance(scenario,dict) or scenario.get('outcome')!='passed':
                raise ValueError(f'Hay escenarios sin superar en {group}')
            name=scenario.get('name')
            if not isinstance(name,str) or not name or name in names:
                raise ValueError(f'Escenarios no identificados o duplicados en {group}')
            names.add(name)
        total+=len(scenarios)
    return total


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args(argv)
    try:
        total=verify_reports(args.output)
    except ValueError as error:
        print('ERROR: '+str(error))
        return 1
    print(f'CORRECTO: {total} escenarios superados; limpieza confirmada en ambos entornos.')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
