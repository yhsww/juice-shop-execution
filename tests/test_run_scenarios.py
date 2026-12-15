import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from application.execute_scenario import RunLimits, execute_scenario
from application.run_scenarios import run_scenarios, select_scenarios
from domain.models import ActionResult
from domain.ui_state import UIState

LIMITS = RunLimits(scenario_timeout_seconds=30, action_timeout_ms=1000, max_steps=5)


class FakeSession:
    def __init__(self, text="Bem-vindo", prepared=True, error=None):
        self._text, self._prepared, self._error = text, prepared, error

    def _state(self):
        return UIState("http://app/#/home", "t", self._text, "h")

    async def prepare(self, scenario):
        return self._prepared, "" if self._prepared else "sem usuário"

    async def perform(self, action):
        return ActionResult(action=action["type"], user_action=action["type"], data="", url_before="a",
                            url_after="b", observed_result="ok", changed=True, success=not self._error,
                            error=self._error, state_after=self._state())

    async def observe(self):
        return self._state()

    async def screenshot(self, scenario_id, step):
        return f"{scenario_id}_{step}.png"

    def mark_step(self, step, began_at, ended_at):
        pass

    def save_network(self, har_path):
        return {}


class FakeStore:
    def __init__(self):
        self.saved, self.domains = [], False

    def har_path(self, scenario_id):
        return Path(f"{scenario_id}.har")

    def save(self, scenario, execution):
        self.saved.append(execution)

    def save_domain_reports(self, scenarios, executions):
        self.domains = True


def factory(session):
    @asynccontextmanager
    async def open_browser():
        yield session
    return open_browser


def scenario(**extra):
    return {"id": "CEN-X-01", "domain": "X", "actions": [{"type": "CLICK"}],
            "expected": {"text_contains": ["Bem-vindo"]}, **extra}


def run(session, sc=None):
    store = FakeStore()
    result = asyncio.run(execute_scenario(sc or scenario(), factory(session), store, LIMITS, log=lambda m: None))
    return result, store


def test_scenario_passes_when_criteria_are_met():
    result, store = run(FakeSession())
    assert result["status"] == "PASSED" and len(result["steps"]) == 1
    assert store.saved == [result]


def test_scenario_fails_when_text_is_missing():
    assert run(FakeSession(text="outra coisa"))[0]["status"] == "FAILED"


def test_action_error_is_automation_error():
    assert run(FakeSession(error="elemento não encontrado"))[0]["status"] == "AUTOMATION_ERROR"


def test_failed_precondition_is_automation_error_without_running_actions():
    result, _ = run(FakeSession(prepared=False))
    assert result["status"] == "AUTOMATION_ERROR" and result["steps"] == []


def test_selection_rejects_unknown_ids_and_domains():
    catalog = [{"id": "CEN-CAR-01", "domain": "CAR"}, {"id": "CEN-CAT-01", "domain": "CAT"}]
    assert [s["id"] for s in select_scenarios(catalog, domains={"car"})] == ["CEN-CAR-01"]
    with pytest.raises(ValueError):
        select_scenarios(catalog, ids={"CEN-ZZZ-99"})
    with pytest.raises(ValueError):
        select_scenarios(catalog, domains={"ZZZ"})


def test_domain_reports_only_after_a_fully_passing_run():
    class Repo:
        def load_all(self):
            return [scenario()]

    store = FakeStore()
    asyncio.run(run_scenarios(Repo(), factory(FakeSession()), store, LIMITS, log=lambda m: None))
    assert store.domains is True

    store = FakeStore()
    asyncio.run(run_scenarios(Repo(), factory(FakeSession(text="x")), store, LIMITS, log=lambda m: None))
    assert store.domains is False
