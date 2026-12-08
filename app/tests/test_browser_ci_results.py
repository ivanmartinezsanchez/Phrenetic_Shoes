"""El control de CI no puede aceptar un recorrido omitido o sin limpiar."""
import json
import pytest
from scripts.check_browser_results import verify_reports,MINIMUM_SCENARIOS


@pytest.fixture
def reports(tmp_path):
    for group,count in MINIMUM_SCENARIOS.items():
        directory=tmp_path/group;directory.mkdir()
        result={'status':'passed','browser_tests':'passed','cleanup':'passed',
                'scenarios':[{'name':f'case-{i}','outcome':'passed'} for i in range(count)]}
        (directory/'resultado.json').write_text(json.dumps(result),encoding='utf-8')
    return tmp_path


def test_complete_reports_confirm_the_run(reports):
    assert verify_reports(reports)==16


def test_missing_mail_report_cannot_pass(reports):
    (reports/'mail/resultado.json').unlink()
    with pytest.raises(ValueError,match='informe válido'):verify_reports(reports)


def test_failed_cleanup_cannot_pass(reports):
    path=reports/'mail/resultado.json'
    data=json.loads(path.read_text());data['cleanup']='failed'
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError,match='limpieza'):verify_reports(reports)


def test_skipped_scenario_cannot_pass(reports):
    path=reports/'standard/resultado.json'
    data=json.loads(path.read_text());data['scenarios'][0]['outcome']='skipped'
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError,match='sin superar'):verify_reports(reports)
