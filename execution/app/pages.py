"""What browsers get to see of a preview.

Nothing here runs a website's code. It runs in the visitor's browser, and the headers below make
the browser lock it in: every page counts as its own unknown website, so it cannot read FINGO's
cookies, call FINGO as the user, or look at another preview.
"""

import re
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse

from app.config import get_settings
from app.sessions import Sessions

HELPER = (Path(__file__).parent / "static" / "frame.js").read_text()
HELPER_PATH = "/frame.js"

# The same list is in the iframe in frontend/src/features/preview/PreviewPanel.tsx.
_SANDBOX = "allow-scripts allow-forms allow-modals allow-popups allow-popups-to-escape-sandbox"
# Characters are counted, not just matched, so hostile files cannot make these slow.
_HEAD = re.compile(
    r"<head(?:\s[^>]{0,1000}+)?>|<html(?:\s[^>]{0,1000}+)?>|<!doctype[^>]{0,200}+>", re.I
)
_ROOT_LINK = re.compile(r"""(\s(?:href|src|action|poster)\s{0,10}+=\s{0,10}+["']?)/(?!/)""", re.I)
_ROOT_CSS_LINK = re.compile(r"""(url\(\s{0,10}+["']?|@import\s{1,10}+["'])/(?!/)""", re.I)

# Scripts of the website itself, which have no address of another website in front.
_OWN_SCRIPT = re.compile(
    r"""<script(?=\s[^>]{0,1000}?\ssrc\s{0,10}+=\s{0,10}+["']?(?!https?:|//|data:|["'\s>]))"""
    r"""|<script(?=\ssrc\s{0,10}+=\s{0,10}+["']?(?!https?:|//|data:|["'\s>]))""",
    re.I,
)

router = APIRouter(tags=["previews"])


def headers() -> dict[str, str]:
    return {
        "Content-Security-Policy": "; ".join(
            [
                f"sandbox {_SANDBOX}",
                "default-src 'self' https: data: blob: 'unsafe-inline' 'unsafe-eval'",
                "form-action 'none'",
                "base-uri 'none'",
                "object-src 'none'",
                f"frame-ancestors {get_settings().app_origin}",
            ]
        ),
        "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
        "Cache-Control": "no-store",
        # The address is a secret, so other websites must not see it.
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
        "X-Robots-Tag": "noindex, nofollow",
        # A locked-in page has no origin of its own, so its modules, fonts and fetch() need this.
        "Access-Control-Allow-Origin": "*",
    }


@router.get(HELPER_PATH)
async def helper() -> Response:
    return Response(HELPER, media_type="text/javascript", headers=headers())


@router.get("/p/{token}")
async def start(token: str) -> Response:
    return RedirectResponse(f"/p/{quote(token, safe='')}/", headers=headers())


@router.get("/p/{token}/{path:path}")
async def show(request: Request, token: str, path: str) -> Response:
    sessions: Sessions = request.app.state.sessions
    session = sessions.get(token)
    if not session:
        return _message("expired", "This preview is over", "Open it again in FINGO.")
    if not path or path.endswith("/"):
        path += "index.html"
    file = session.files.get(path)
    if not file:
        return _message("missing", "This page does not exist", "The website has no file there.")
    if file.link is not None:
        return RedirectResponse(file.link, status_code=302, headers=headers())
    content = file.content or ""
    if file.content_type == "text/html":
        content = _ROOT_LINK.sub(rf"\1/p/{token}/", content)
        # To a page without an origin, even its own scripts are foreign, and browsers do not tell a
        # page what went wrong in a foreign script. Unless it was loaded like this.
        content = _with_helper(_OWN_SCRIPT.sub('<script crossorigin="anonymous"', content))
    elif file.content_type == "text/css":
        content = _ROOT_CSS_LINK.sub(rf"\1/p/{token}/", content)
    return Response(content, media_type=file.content_type, headers=headers())


def _with_helper(page: str) -> str:
    """Adds the helper before any script of the page, on the same line, so that line numbers in
    error messages stay right. Never before the doctype, which would change how the page looks."""
    tag = f'<script src="{HELPER_PATH}"></script>'
    found = _first_tag(page)
    return page[:found] + tag + page[found:]


def _first_tag(page: str) -> int:
    best = 0
    for match in _HEAD.finditer(page[:5000]):
        best = match.end()
        if match[0][:5].lower() == "<head":
            break
    return best


def _message(kind: str, title: str, text: str) -> Response:
    page = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width"><title>FINGO preview</title>'
        f'<script src="{HELPER_PATH}" data-problem="{kind}"></script></head>'
        '<body style="font:1rem/1.5 system-ui;margin:20vh auto;max-width:24rem;padding:0 1.5rem;'
        f'text-align:center;color:#10333a"><h1>{title}</h1><p>{text}</p></body></html>'
    )
    return HTMLResponse(page, status_code=404, headers=headers())
