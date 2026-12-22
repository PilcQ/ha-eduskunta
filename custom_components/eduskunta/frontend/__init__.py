"""Serve and register the bundled Eduskunta dashboard card."""

from __future__ import annotations

import logging
from pathlib import Path
import re

from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL, add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

CARD_FILE = "eduskunta-card.js"
CARD_URL = f"/eduskunta/{CARD_FILE}"
DATA_REGISTERED = "eduskunta_card_registered"
# hls.js (Apache-2.0, see hls.js-LICENSE.txt) for the TV card in browsers without native HLS,
# served by Home Assistant itself so no third-party CDN is contacted.
HLS_FILE = "hls.light.min.js"
HLS_URL = f"/eduskunta/{HLS_FILE}"
# Pictures of Parliament House per season, break and holiday; the card adds ?v=<version>.
PICTURES_DIR = "pictures"
PICTURES_URL = f"/eduskunta/{PICTURES_DIR}"


def card_version() -> str:
    """Version of the bundled card, read from the file itself."""
    text = (Path(__file__).parent / CARD_FILE).read_text(encoding="utf-8")
    match = re.search(r'CARD_VERSION = "([^"]+)"', text)
    return match.group(1) if match else "0"


async def async_register_card(hass: HomeAssistant) -> None:
    """Serve the card and add it to every dashboard, once per Home Assistant run."""
    if hass.data.get(DATA_REGISTERED):
        return
    if hass.http is None or DATA_EXTRA_MODULE_URL not in hass.data:
        _LOGGER.debug("Frontend not loaded; dashboard card not registered")
        return
    path = str(Path(__file__).parent / CARD_FILE)
    version = await hass.async_add_executor_job(card_version)
    hls = str(Path(__file__).parent / HLS_FILE)
    pictures = str(Path(__file__).parent / PICTURES_DIR)
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(CARD_URL, path, False),
            StaticPathConfig(HLS_URL, hls, True),
            StaticPathConfig(PICTURES_URL, pictures, True),
        ]
    )
    # The version in the query string makes browsers fetch a new card after an update.
    add_extra_js_url(hass, f"{CARD_URL}?v={version}")
    hass.data[DATA_REGISTERED] = True
