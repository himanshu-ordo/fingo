"""Opens a website in a real browser, looks at every page and tries what can be pressed.

Reads one line of JSON, `{"url", "pages"}`, and writes one with what it found. See `Report`.
"""

import asyncio
import base64
import contextlib
import json
import sys
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, TypedDict
from urllib.parse import quote, unquote, urlsplit

from playwright.async_api import (
    Browser,
    CDPSession,
    ConsoleMessage,
    Page,
    Response,
    Route,
    async_playwright,
)
from playwright.async_api import Error as BrowserError
from playwright.async_api import Request as BrowserRequest
from playwright.async_api import TimeoutError as BrowserTimeout

from tester import proxy
from tester.sandbox import sandbox_works

NO_SERVER = "The website has no server, so sending this form does nothing."
LOOK = (Path(__file__).parent / "look.js").read_text()
SIZES: dict[str, dict[str, Any]] = {
    "computer": {"viewport": {"width": 1280, "height": 800}},
    "phone": {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True},
}
MAX_PAGES = 6
MAX_CONTROLS = 12
MAX_PROBLEMS = 60
MAX_PICTURE_HEIGHT = 2600
# After this it only finishes what it is doing. Less than what `serve` allows.
BUDGET_SECONDS = 60
LOAD_SECONDS = 15
PAGE_SECONDS = 30


class Problem(TypedDict):
    # "loading", "scripts", "phone" or "controls"
    check: str
    # A hint is worth knowing, but may be fine as it is.
    level: str
    page: str
    message: str
    path: str | None
    line: int | None


class Visit(TypedDict):
    page: str
    title: str
    pictures: dict[str, str]


class Report(TypedDict):
    pages: list[Visit]
    problems: list[Problem]
    tried: int
    skipped: list[str]


class Probe:
    """Runs `look.js` in a page, apart from the page's own scripts, which could trick it."""

    def __init__(self, session: CDPSession) -> None:
        self.session = session
        self.world: int | None = None

    async def __call__(self, code: str) -> Any:
        if self.world is not None:
            with contextlib.suppress(BrowserError):
                return await self._evaluate(code)
        # Every new document needs a new one.
        tree = await self.session.send("Page.getFrameTree")
        frame = {"frameId": tree["frameTree"]["frame"]["id"], "worldName": "fingo"}
        world = await self.session.send("Page.createIsolatedWorld", frame)
        self.world = world["executionContextId"]
        await self._evaluate(LOOK)
        return await self._evaluate(code)

    async def _evaluate(self, code: str) -> Any:
        options = {"contextId": self.world, "awaitPromise": True, "returnByValue": True}
        answer = await self.session.send("Runtime.evaluate", {"expression": code, **options})
        if details := answer.get("exceptionDetails"):
            raise RuntimeError(details.get("exception", {}).get("description", "look.js failed"))
        return answer["result"].get("value")


class Tour:
    def __init__(self, url: str, pages: list[str]) -> None:
        self.url = url
        self.prefix = urlsplit(url).path
        self.origin = url.removesuffix(self.prefix)
        self.ends_at = time.monotonic() + BUDGET_SECONDS
        self.report = Report(pages=[], problems=[], tried=0, skipped=pages[MAX_PAGES:])
        self.pages = pages[:MAX_PAGES]
        # What is being pressed, to say so when it goes wrong.
        self.pressing = ""
        self.found = 0

    def add(
        self,
        check: str,
        page: str,
        message: str,
        *,
        hint: bool = False,
        path: str | None = None,
        line: int | None = None,
    ) -> None:
        """The same problem on two screen sizes or pages counts once."""
        self.found += 1
        known = {(one["check"], one["message"], one["path"]) for one in self.report["problems"]}
        if (check, message, path) in known or len(self.report["problems"]) == MAX_PROBLEMS:
            return
        self.report["problems"].append(
            Problem(
                check=check,
                level="hint" if hint else "problem",
                page=page,
                message=message[:300],
                path=path,
                line=line,
            )
        )

    def name_of(self, address: str) -> str:
        """The path of a file in the project, or the whole address of something else."""
        parts = urlsplit(address)
        if address.startswith(self.origin) and parts.path.startswith(self.prefix):
            return unquote(parts.path.removeprefix(self.prefix)) or "index.html"
        return address.split("?")[0][:200]

    async def run(self, browser: Browser) -> Report:
        for page in self.pages:
            if time.monotonic() > self.ends_at:
                self.report["skipped"].append(page)
                continue
            visit = Visit(page=page, title="", pictures={})
            self.report["pages"].append(visit)
            for size in SIZES:
                await self._visit(browser, visit, size)
        return self.report

    async def _visit(self, browser: Browser, visit: Visit, size: str) -> None:
        name = visit["page"]
        self.pressing = ""
        try:
            async with (
                asyncio.timeout(PAGE_SECONDS),
                self._window(browser, name, size) as (page, probe),
            ):
                # It has to know its phone from its computer, and to be seen before it is changed.
                if await self._open(page, name):
                    await self._look(page, probe, visit, size)
                    await self._try_controls(page, probe, name)
        except (TimeoutError, BrowserTimeout):
            self.add(self._now(), name, self._during("The page stopped responding."))
        except BrowserError as exc:
            # Such as a page that uses up its memory, or that goes away while we look at it.
            print(f"{size} {name}: {exc}", file=sys.stderr)
            self.add(self._now(), name, self._during("The page crashed."))

    def _now(self) -> str:
        return "controls" if self.pressing else "loading"

    def _during(self, message: str) -> str:
        return f"After pressing “{self.pressing}”: {message}" if self.pressing else message

    @contextlib.asynccontextmanager
    async def _window(
        self, browser: Browser, name: str, size: str
    ) -> AsyncIterator[tuple[Page, Probe]]:
        """A fresh browser profile, so nothing is left over from another page."""
        context = await browser.new_context(
            **SIZES[size],
            reduced_motion="reduce",
            locale="en-US",
            accept_downloads=False,
            service_workers="block",
        )
        try:
            context.set_default_timeout(5000)
            await context.route(f"{self.origin}/**", self._only_this_website)
            page = await context.new_page()
            session = await context.new_cdp_session(page)
            await self._listen(session, page, name)
            yield page, Probe(session)
        finally:
            # A page that hangs must not hold up the others.
            with contextlib.suppress(TimeoutError, BrowserError):
                async with asyncio.timeout(3):
                    await context.close()

    async def _only_this_website(self, route: Route) -> None:
        path = urlsplit(route.request.url).path
        if path.startswith(self.prefix) or path == "/frame.js":
            await route.continue_()
        else:
            await route.abort()

    async def _listen(self, session: CDPSession, page: Page, name: str) -> None:
        def on_error(event: dict[str, Any]) -> None:
            details = event["exceptionDetails"]
            text = details.get("exception", {}).get("description") or details.get("text", "")
            where = details.get("url")
            self.add(
                "controls" if self.pressing else "scripts",
                name,
                self._during(text.split("\n")[0].removeprefix("Uncaught ")[:200]),
                path=self.name_of(where) if where else None,
                line=details.get("lineNumber", 0) + 1 if where else None,
            )

        def on_console(message: ConsoleMessage) -> None:
            text = message.text
            if message.type != "error" or text.startswith("Failed to load resource"):
                return
            if "form-action" in text:
                self.add("controls", name, self._during(NO_SERVER), hint=True)
                return
            self.add("scripts", name, self._during(text[:200]))

        def on_response(response: Response) -> None:
            if response.status >= 400 and not response.request.is_navigation_request():
                self._did_not_load(name, response.url)

        def on_failed(request: BrowserRequest) -> None:
            # Requests are also given up when a page is left, which is fine.
            if request.failure != "net::ERR_ABORTED" and not request.is_navigation_request():
                self._did_not_load(name, request.url)

        # Playwright's own event leaves out where a mistake in the code is.
        session.on("Runtime.exceptionThrown", on_error)
        await session.send("Runtime.enable")
        page.on("console", on_console)
        page.on("response", on_response)
        page.on("requestfailed", on_failed)
        page.on("dialog", lambda dialog: asyncio.ensure_future(_accept(dialog)))
        page.on("popup", lambda popup: asyncio.ensure_future(_close(popup)))

    def _did_not_load(self, name: str, address: str) -> None:
        what = self.name_of(address)
        ours = "://" not in what
        self.add("loading", name, f"{what} did not load.", path=what if ours else None)

    async def _open(self, page: Page, name: str) -> bool:
        address = self.url + quote(name)
        try:
            response = await page.goto(address, wait_until="load", timeout=LOAD_SECONDS * 1000)
        except BrowserTimeout:
            message = f"The page was still loading after {LOAD_SECONDS} seconds."
            self.add("loading", name, message)
            return False
        if not response or not response.ok:
            self.add("loading", name, "The page did not open.")
            return False
        await page.wait_for_timeout(300)
        return True

    async def _look(self, page: Page, probe: Probe, visit: Visit, size: str) -> None:
        name = visit["page"]
        await probe("fingo.scroll()")
        seen = await probe("fingo.look()")
        visit["title"] = seen["title"]
        if seen["blank"]:
            self.add("loading", name, "The page is empty.")
        if not seen["title"]:
            self.add("loading", name, "The page has no title for the browser tab.", hint=True)
        for text, target in seen["missing"]:
            message = f"The link “{text}” leads to #{target}, which is not on the page."
            self.add("controls", name, message, path=name)
        if size == "phone":
            if not seen["viewport"]:
                message = (
                    "The page does not adapt to phones, because its viewport meta tag is missing."
                )
                self.add("phone", name, message, path=name)
            elif too := await probe("fingo.width()"):
                because = f", because of {too['name']}" if too["name"] else ""
                message = f"The page is {too['wide']:.0f} pixels wider than a phone{because}."
                self.add("phone", name, message, path=name)
        width = SIZES[size]["viewport"]["width"]
        full = await probe("document.documentElement.scrollHeight")
        height = max(1, min(full, MAX_PICTURE_HEIGHT))
        picture = await page.screenshot(
            type="jpeg",
            quality=60,
            full_page=True,
            scale="css",
            clip={
                "x": 0,
                "y": 0,
                "width": width,
                "height": height,
            },
        )
        visit["pictures"][size] = base64.b64encode(picture).decode()

    async def _try_controls(self, page: Page, probe: Probe, name: str) -> None:
        await probe("fingo.fill()")
        tried: list[str] = []
        for _ in range(MAX_CONTROLS):
            if time.monotonic() > self.ends_at:
                return
            control = await probe(f"fingo.next({json.dumps(tried)})")
            if not control:
                return
            tried.append(control["key"])
            self.pressing = control["name"]
            await self._press(page, probe, name, control)
            self.pressing = ""
            if self.name_of(page.url) != name:
                # It leads to another page, which is a way of working. Go back for the others.
                if not await self._open(page, name):
                    return
                await probe("fingo.fill()")

    async def _press(self, page: Page, probe: Probe, name: str, control: dict[str, Any]) -> None:
        before = await probe("fingo.state()")
        noticed: list[str] = []
        found = self.found
        page.once("dialog", lambda _: noticed.append("dialog"))
        page.once("popup", lambda _: noticed.append("popup"))
        target = page.locator("[data-fingo-next]").first
        try:
            if control["kind"] == "select":
                last = await target.locator("option").count() - 1
                await target.select_option(index=max(last, 0), timeout=2000)
            else:
                await target.click(timeout=2000)
        except BrowserTimeout:
            async with asyncio.timeout(2):
                await probe("1")  # Raises if the page hangs, which is something else.
            # A nicely drawn checkbox often covers the real one, and its label works instead.
            if control["kind"] == "button" and self.found == found:
                message = f"“{control['name']}” could not be pressed. Something may cover it."
                self.add("controls", name, message, hint=True)
            return
        self.report["tried"] += 1
        await page.wait_for_timeout(250)
        if self.name_of(page.url) != name or noticed or control["chosen"]:
            return
        if await probe("fingo.sent()"):
            self.add("controls", name, self._during(NO_SERVER), hint=True)
        if self.found > found:
            return  # It is clear why nothing happened.
        if await probe("fingo.state()") == before:
            message = f"Pressing “{control['name']}” does not seem to do anything."
            self.add("controls", name, message, hint=True)


async def _accept(dialog: Any) -> None:
    with contextlib.suppress(BrowserError):
        await dialog.accept()


async def _close(popup: Page) -> None:
    with contextlib.suppress(BrowserError):
        await popup.close()


async def browse(url: str, pages: list[str]) -> Report:
    internet = await proxy.start()
    port = internet.sockets[0].getsockname()[1]
    own = urlsplit(url).netloc
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            chromium_sandbox=sandbox_works(),
            proxy={"server": f"http://127.0.0.1:{port}", "bypass": f"<-loopback>,{own}"},
            args=[
                # Video calls would go around the proxy.
                "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
                "--js-flags=--max-old-space-size=192",
                "--disable-dev-shm-usage",
                "--mute-audio",
            ],
        )
        try:
            return await Tour(url, pages).run(browser)
        finally:
            with contextlib.suppress(TimeoutError, BrowserError):
                async with asyncio.timeout(5):
                    await browser.close()


def main() -> None:
    request = json.loads(sys.stdin.readline())
    json.dump(asyncio.run(browse(request["url"], request["pages"])), sys.stdout)


if __name__ == "__main__":
    main()
