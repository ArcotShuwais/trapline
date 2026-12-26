"""Synthetic test storefronts. Fake seller details only, no real shop.

The pages exist so the browsing agent has stable, offline targets for the demo and
for the tests. Nothing here talks to the internet and no real person is shown.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

router = APIRouter(prefix="/shops", tags=["shops"])

SHOPS_DIR = Path(__file__).resolve().parents[1] / "shops"

PAGES = {
    "index": "index.html",
    "a": "shop-a.html",
    "b": "shop-b.html",
    "captcha": "captcha.html",
    "login": "login.html",
    "nocontact": "nocontact.html",
}


@router.get("")
def shop_index() -> FileResponse:
    return FileResponse(SHOPS_DIR / PAGES["index"], media_type="text/html")


@router.get("/{slug}")
def shop_page(slug: str) -> FileResponse:
    name = PAGES.get(slug)
    if name is None:
        raise HTTPException(404, "No such test shop.")
    return FileResponse(SHOPS_DIR / name, media_type="text/html")
