from __future__ import annotations

import json
from datetime import datetime
import platform
import re
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from config.settings import ROOT
from domain.ordering import scenario_order
from infrastructure.storage.humanized_store import FileHumanizedStore

DOMAINS = {
    "ADM": "Administração",
    "CAR": "Carrinho de Compras",
    "CAT": "Catálogo",
    "CHK": "Checkout e Pedidos",
    "IDT": "Gestão de Identidade e Usuários",
    "PER": "Perfil",
}


def normalize(value: Any, limit: int | None = None) -> str:
    text = " ".join(str(value or "").split()).strip()
    if limit and len(text) > limit:
        return text[: limit - 1] + "…"
    return text


def shade(cell, fill: str = "D9EAF7") -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def repeat_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    tr_pr.append(el)


def add_table(
    doc: Document,
    headers: list[str],
    rows: list[list[str]],
    widths: list[float] | None = None,
) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    repeat_header(table.rows[0])

    for i, header in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(normalize(header))
        run.bold = True
        shade(cell)

    for row in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row):
            cells[i].text = normalize(value)
            cells[i].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP

    if widths:
        for row in table.rows:
            for i, width in enumerate(widths):
                row.cells[i].width = Inches(width)

    doc.add_paragraph()


def configure_document(doc: Document) -> None:
    section = doc.sections[0]
    section.top_margin = Inches(0.65)
    section.bottom_margin = Inches(0.65)
    section.left_margin = Inches(0.65)
    section.right_margin = Inches(0.65)

    styles = doc.styles
    styles["Normal"].font.name = "Aptos"
    styles["Normal"].font.size = Pt(10)
    for name, size in (("Heading 1", 15), ("Heading 2", 13), ("Heading 3", 11)):
        styles[name].font.name = "Aptos Display"
        styles[name].font.size = Pt(size)
        styles[name].font.bold = True


def load_executions(
    directory: Path,
    valid_ids: set[str],
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    executions: dict[str, dict[str, Any]] = {}
    extras: list[str] = []

    if not directory.exists():
        return executions, extras

    for path in sorted(directory.glob("*.json")):
        if path.name.startswith("_"):
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue

        scenario_id = str(payload.get("scenario_id") or path.stem)
        if scenario_id not in valid_ids:
            extras.append(scenario_id)
            continue

        executions[scenario_id] = payload

    return executions, sorted(set(extras))



def _juice_shop_version(compose_path: Path) -> str:
    """Obtém a versão do Juice Shop a partir da imagem configurada no Compose."""
    try:
        content = compose_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "Não identificada"

    match = re.search(r"bkimminich/juice-shop:([^\\s]+)", content)
    return match.group(1) if match else "Não identificada"


def load_environment(path: Path, compose_path: Path) -> dict[str, str]:
    # Estrutura intencionalmente igual à Ficha de Ambiente do modelo fornecido.
    env = {
        "Avaliador e data": datetime.now().strftime("%d/%m/%Y"),
        "Versão do Juice Shop": _juice_shop_version(compose_path),
        "Sistema operacional": platform.system(),
    }

    if path.exists():
        try:
            custom = json.loads(path.read_text(encoding="utf-8"))
            if custom.get("Avaliador e data"):
                env["Avaliador e data"] = str(custom["Avaliador e data"])
            if custom.get("Versão do Juice Shop"):
                env["Versão do Juice Shop"] = str(custom["Versão do Juice Shop"])
            if custom.get("Sistema operacional"):
                env["Sistema operacional"] = str(custom["Sistema operacional"])
        except (OSError, json.JSONDecodeError):
            pass

    return env


def add_environment(doc: Document, env: dict[str, str]) -> None:
    doc.add_heading("Ficha de Ambiente", level=1)
    add_table(
        doc,
        ["Campo", "Informação"],
        [
            ["Avaliador e data", env["Avaliador e data"]],
            ["Versão do Juice Shop", env["Versão do Juice Shop"]],
            ["Sistema operacional", env["Sistema operacional"]],
        ],
        widths=[2.6, 4.7],
    )


def add_domain_header(doc: Document, domain: str) -> None:
    doc.add_heading(
        f"Guia de Domínio: {domain} — {DOMAINS.get(domain, domain)}",
        level=1,
    )


def add_scenario(
    doc: Document,
    scenario: dict[str, Any],
    execution: dict[str, Any],
    text: dict[str, Any],
) -> None:
    """Ficha e passos do cenário. A narrativa vem somente do texto da LLM;
    as capturas ficam no documento para a revisão humana."""
    doc.add_heading("Ficha de Cenário", level=2)

    domain = str(scenario.get("domain") or "")
    flow_text = text.get("flow")
    # Catálogos com "flow_type" (Principal/Alternativo/Incoerente) mostram o tipo
    # de fluxo exigido pelo template AMBOLS antes da descrição.
    if scenario.get("flow_type"):
        flow_text = f'{scenario["flow_type"]}. {flow_text}'
    rows = [
        ["ID do cenário", scenario.get("id", "")],
        ["Domínio", f"{domain} — {DOMAINS.get(domain, '')}".strip(" —")],
        ["Nome do cenário", scenario.get("name", "")],
        ["Ator", scenario.get("actor", "")],
        ["Fluxo", flow_text],
        ["Pré-condição (estado inicial)", text.get("precondition")],
        ["Resultado observado (mudança de estado)", text.get("observed_result")],
        ["Mensagens exibidas ao usuário", "\n".join(text.get("messages", []))],
        ["Dados manipulados", text.get("data")],
        ["Coerente com loja de sucos?", scenario.get("coherent", "") or "Sim"],
        ["Justificativa", scenario.get("justification", "")],
        ["Requisito candidato (opcional)", scenario.get("requirement", "")],
    ]

    add_table(
        doc,
        ["Campo", "Informação"],
        rows,
        widths=[2.6, 4.7],
    )

    # Exatamente como no modelo: tabela imediatamente vinculada à ficha.
    doc.add_heading("Passos Executados (Tabela anexa à ficha de cenário)", level=2)

    by_number = {str(item.get("number")): item for item in text.get("steps", [])}
    step_rows: list[list[str]] = []
    for step in execution.get("steps", []):
        item = by_number[str(step.get("step"))]
        step_rows.append(
            [
                str(step.get("step", "")),
                normalize(item.get("action")),
                normalize(item.get("data")) or "—",
                normalize(item.get("response")),
            ]
        )

    add_table(
        doc,
        ["#", "Ação do usuário", "Dados informados", "Resposta da interface"],
        step_rows,
        widths=[0.35, 2.55, 1.55, 2.85],
    )

    # As capturas continuam sendo preservadas, mas sem criar uma nova seção
    # ou alterar a estrutura textual do modelo.
    for step in execution.get("steps", []):
        screenshot = step.get("screenshot")
        if not screenshot:
            continue
        path = Path(str(screenshot))
        if not path.is_absolute():
            path = ROOT / path
        if path.exists():
            try:
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.add_run().add_picture(str(path), width=Inches(6.5))
            except Exception:
                pass


def load_texts(
    scenarios: list[dict[str, Any]],
    executions: dict[str, dict[str, Any]],
    store: FileHumanizedStore,
) -> dict[str, dict[str, Any]]:
    """Textos da LLM já gravados. O DOCX não chama a API nem gera texto próprio:
    se faltar execução ou texto de algum passo, para com a lista do que falta."""
    texts: dict[str, dict[str, Any]] = {}
    missing: list[str] = []
    for scenario in scenarios:
        sid = str(scenario.get("id") or "")
        execution = executions.get(sid)
        if not execution:
            missing.append(f"{sid} (sem execução)")
            continue
        cached = store.load(sid)
        if cached is None:
            missing.append(f"{sid} (sem texto)")
            continue
        content = cached["content"]
        covered = {str(item.get("number")) for item in content.get("steps", [])}
        if any(str(step.get("step")) not in covered for step in execution.get("steps", [])):
            missing.append(f"{sid} (passos sem texto)")
            continue
        texts[sid] = content
    if missing:
        raise SystemExit(
            "O DOCX usa apenas os textos da LLM. Faltam: " + ", ".join(missing)
            + ". Gere com: python -m interfaces.cli.humanize --scenario ID"
        )
    return texts


def create_document(
    scenarios: list[dict[str, Any]],
    env: dict[str, str],
    executions: dict[str, dict[str, Any]],
    humanized: dict[str, dict[str, Any]],
    out: Path,
    domains: list[str],
    filename: str,
) -> None:
    doc = Document()
    configure_document(doc)
    doc.core_properties.title = filename.rsplit(".", 1)[0]
    doc.core_properties.subject = "Relatório funcional do OWASP Juice Shop"
    doc.core_properties.author = "Juice Shop Execution"

    add_environment(doc, env)

    for index, domain in enumerate(domains):
        if index:
            doc.add_page_break()

        add_domain_header(doc, domain)

        # Ordem numérica dentro do domínio (CHK-01, CHK-02, ... CHK-44),
        # independente da ordem em que os cenários aparecem nos catálogos.
        selected = sorted(
            (
                scenario
                for scenario in scenarios
                if str(scenario.get("domain", "")).upper() == domain
            ),
            key=scenario_order,
        )

        for scenario_index, scenario in enumerate(selected):
            if scenario_index:
                doc.add_page_break()
            add_scenario(doc, scenario, executions[str(scenario.get("id"))], humanized[str(scenario.get("id"))])

    doc.save(out / filename)


def generate_docx_reports(
    scenarios: list[dict[str, Any]],
    executions: dict[str, dict[str, Any]],
    store: FileHumanizedStore,
    env: dict[str, str],
    output: Path,
) -> int:
    """Gera um DOCX por domínio e o relatório geral. Devolve a quantidade de domínios."""
    output.mkdir(parents=True, exist_ok=True)
    humanized = load_texts(scenarios, executions, store)
    domains = sorted(
        {str(item.get("domain")).upper() for item in scenarios if item.get("domain")}
    )

    for domain in domains:
        create_document(
            scenarios, env, executions, humanized, output, [domain], f"{domain}_relatorio.docx"
        )
    create_document(
        scenarios, env, executions, humanized, output, domains, "JUICE_SHOP_RELATORIO_GERAL.docx"
    )
    return len(domains)
