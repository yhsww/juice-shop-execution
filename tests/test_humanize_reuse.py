from application.humanize import humanize_scenario
from infrastructure.storage.humanized_store import FileHumanizedStore
from tests.fakes import CONTENT, FakeGenerator

SCENARIO = {"id": "CEN-X-01", "name": "n", "actor": "a", "flow": "f", "precondition": "p", "data": "d"}
EXECUTION = {"scenario_id": "CEN-X-01", "status": "PASSED", "steps": []}


def _seed(store, fingerprint="outro-modelo"):
    store.save("CEN-X-01", {"scenario_id": "CEN-X-01", "fingerprint": fingerprint,
                            "content": dict(CONTENT, flow="texto antigo")})


def test_existing_text_is_reused_even_if_model_changed(tmp_path):
    store, generator = FileHumanizedStore(tmp_path), FakeGenerator()
    _seed(store)
    assert humanize_scenario(SCENARIO, EXECUTION, generator, store)["flow"] == "texto antigo"
    assert generator.sent == []


def test_refresh_stale_regenerates_on_fingerprint_change(tmp_path):
    store, generator = FileHumanizedStore(tmp_path), FakeGenerator()
    _seed(store)
    humanize_scenario(SCENARIO, EXECUTION, generator, store, reuse_existing=False)
    assert len(generator.sent) == 1


def test_missing_or_corrupt_file_is_generated(tmp_path):
    (tmp_path / "CEN-X-01.json").write_text("{corrompido", encoding="utf-8")
    store, generator = FileHumanizedStore(tmp_path), FakeGenerator()
    humanize_scenario(SCENARIO, EXECUTION, generator, store)
    assert len(generator.sent) == 1
