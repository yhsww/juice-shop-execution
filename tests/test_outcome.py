from domain.models import ScenarioStatus
from domain.outcome import failure_status, final_status


def test_failed_assertion_is_a_scenario_failure():
    assert failure_status("ASSERT_TEXT") == ScenarioStatus.FAILED
    assert failure_status("click") == ScenarioStatus.AUTOMATION_ERROR


def test_final_status_precedence():
    assert final_status(timed_out=True, failed_action_status="FAILED", criteria_met=False) == "TIMEOUT"
    assert final_status(timed_out=False, failed_action_status="FAILED", criteria_met=True) == "FAILED"
    assert final_status(timed_out=False, failed_action_status=None, criteria_met=False) == "FAILED"
    assert final_status(timed_out=False, failed_action_status=None, criteria_met=True) == "PASSED"
