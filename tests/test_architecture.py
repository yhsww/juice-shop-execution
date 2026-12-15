"""Garante a direção das dependências entre as camadas."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAYERS = {"domain", "application", "infrastructure", "interfaces", "config"}

# camada -> camadas que ela pode importar
ALLOWED = {
    "domain": set(),
    "application": {"domain"},
    "infrastructure": {"domain", "config"},
}


def _imported_layers(file: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        names = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module]
        found |= {name.split(".")[0] for name in names} & LAYERS
    return found


def test_layers_only_depend_on_allowed_layers():
    for layer, allowed in ALLOWED.items():
        for file in (ROOT / layer).rglob("*.py"):
            illegal = _imported_layers(file) - allowed - {layer}
            assert not illegal, f"{file.relative_to(ROOT)} importa {sorted(illegal)}"
