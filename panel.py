"""Sidebar panel with the keyframe editor."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN

PANEL_URL_PATH = "surplife-led"
PANEL_COMPONENT = "surplife-led-panel"
STATIC_URL = f"/{DOMAIN}_static"

_FRONTEND_DIR = Path(__file__).parent / "frontend"
_PANEL_FILE = f"{PANEL_COMPONENT}.js"
_DATA_STATIC = f"{DOMAIN}_static_path"
_DATA_PANEL = f"{DOMAIN}_panel"


async def async_register_panel(hass: HomeAssistant) -> None:
    """Show the editor in the sidebar, unless it is there already."""
    if not hass.data.get(_DATA_STATIC):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(_FRONTEND_DIR), cache_headers=False)]
        )
        hass.data[_DATA_STATIC] = True
    if hass.data.get(_DATA_PANEL):
        return

    # The modification time makes browsers load a changed file.
    version = await hass.async_add_executor_job(
        lambda: int((_FRONTEND_DIR / _PANEL_FILE).stat().st_mtime)
    )
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        webcomponent_name=PANEL_COMPONENT,
        sidebar_title="Surplife LED",
        sidebar_icon="mdi:led-strip-variant",
        module_url=f"{STATIC_URL}/{_PANEL_FILE}?v={version}",
        require_admin=True,
    )
    hass.data[_DATA_PANEL] = True


@callback
def async_unregister_panel(hass: HomeAssistant) -> None:
    """Remove the editor from the sidebar."""
    if hass.data.pop(_DATA_PANEL, False):
        frontend.async_remove_panel(hass, PANEL_URL_PATH)
