"""Implementação das portas de navegador usando Playwright (Chromium)."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from playwright.async_api import Page

from domain.models import ActionResult
from domain.ui_state import UIState
from infrastructure.browser.executor import execute
from infrastructure.browser.observer import safe_observe
from infrastructure.browser.placeholders import materialize_action
from infrastructure.browser.preconditions import prepare_precondition
from infrastructure.browser.session import browser_session, open_juice_shop
from infrastructure.network import recorder as network


class PlaywrightSession:
    """Uma página de navegador dedicada a um cenário."""

    def __init__(self, page: Page, recorder: network.NetworkRecorder | None, screenshot_dir: Path):
        self._page = page
        self._recorder = recorder
        self._screenshot_dir = screenshot_dir
        self._scenario: dict = {}
        self._last_state: UIState | None = None

    async def prepare(self, scenario: dict) -> tuple[bool, str]:
        self._scenario = scenario
        return await prepare_precondition(self._page, scenario)

    async def perform(self, action: dict) -> ActionResult:
        result = await execute(self._page, materialize_action(action, self._scenario))
        if result.state_after is not None:
            self._last_state = result.state_after
        return result

    async def observe(self) -> UIState:
        return await safe_observe(self._page, fallback=self._last_state)

    async def screenshot(self, scenario_id: str, step: int) -> str:
        self._screenshot_dir.mkdir(parents=True, exist_ok=True)
        path = self._screenshot_dir / f"{scenario_id}_step_{step:02d}.png"
        await self._page.screenshot(path=str(path), full_page=True)
        return str(path).replace("\\", "/")

    def mark_step(self, step: int, began_at: float, ended_at: float) -> None:
        if self._recorder is not None:
            self._recorder.mark_step(step, began_at, ended_at)

    def save_network(self, har_path: Path) -> dict[int, list] | None:
        if self._recorder is None:
            return None
        return self._recorder.save(har_path)


def playwright_browser_factory(base_url: str, screenshot_dir: Path):
    """Cria a fábrica de sessões: cada cenário abre um navegador novo e isolado."""

    @asynccontextmanager
    async def open_browser() -> AsyncIterator[PlaywrightSession]:
        async with browser_session() as (_, context, page):
            recorder = network.NetworkRecorder(base_url) if network.enabled() else None
            if recorder is not None:
                recorder.attach(context)
            await open_juice_shop(page)
            yield PlaywrightSession(page, recorder, screenshot_dir)

    return open_browser
