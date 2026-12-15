import json

from application.humanize import humanize_scenario
from infrastructure.storage.humanized_store import FileHumanizedStore
from tests.fakes import FakeGenerator

SCENARIO = {"id": "CEN-X-01", "name": "n", "actor": "a", "flow": "f", "precondition": "p", "data": "d"}
SECRET = "SEGREDO-NAO-PODE-SAIR-123"


def _execution(tmp_path, name="exec"):
    folder = tmp_path / name
    folder.mkdir()
    (folder / "CEN-X-01.md").write_text(f"relatório bruto com {SECRET}", encoding="utf-8")
    (folder / "CEN-X-01_step_01.png").write_bytes(b"\x89PNG")
    return {"scenario_id": "CEN-X-01", "status": "PASSED", "steps": [],
            "final_visible_text": "ok", "messages": []}


def test_raw_reports_never_reach_the_llm(tmp_path):
    generator = FakeGenerator()
    humanize_scenario(SCENARIO, _execution(tmp_path), generator,
                      FileHumanizedStore(tmp_path / "out"), force=True)
    sent = json.dumps(generator.sent[0], ensure_ascii=False)
    assert SECRET not in sent
    assert "artifacts" not in generator.sent[0]["execution"]
    assert ".png" not in sent


def test_fingerprint_does_not_depend_on_the_machine_path(tmp_path):
    saved = []
    for name in ("uma", "outra"):
        store = FileHumanizedStore(tmp_path / f"saida-{name}")
        humanize_scenario(SCENARIO, _execution(tmp_path, name), FakeGenerator(), store, force=True)
        saved.append(store.load("CEN-X-01")["fingerprint"])
    assert saved[0] == saved[1]


def test_saved_text_records_provider_and_model(tmp_path):
    store = FileHumanizedStore(tmp_path / "out")
    humanize_scenario(SCENARIO, _execution(tmp_path), FakeGenerator(), store, force=True)
    saved = store.load("CEN-X-01")
    assert saved["provider"] == "claude" and saved["model"] == "claude-teste"
    assert saved["prompt_sha"] and saved["generated_at"]
