"""These use the real browser, against the real service on a real port."""

import asyncio
import base64
import os
import socket
import threading
import time
from collections.abc import Iterator

import httpx2
import pytest
import uvicorn

from app.config import get_settings
from app.main import create_app
from tester import browse, proxy, serve
from tests.conftest import TOKEN

AUTH = {"X-Internal-Token": TOKEN}
HEAD = '<title>Bakery</title><meta name="viewport" content="width=device-width">'


def free_port() -> int:
    with socket.socket() as one:
        one.bind(("127.0.0.1", 0))
        return one.getsockname()[1]


@pytest.fixture
def service(monkeypatch, tmp_path) -> Iterator[str]:
    port, tester_port = free_port(), free_port()
    monkeypatch.setenv("INTERNAL_TOKEN", TOKEN)
    monkeypatch.setenv("OWN_URL", f"http://127.0.0.1:{port}")
    monkeypatch.setenv("TESTER_PORT", str(tester_port))
    monkeypatch.setattr(serve, "PORT", tester_port)
    monkeypatch.setattr(serve, "_one_at_a_time", asyncio.Lock())
    get_settings.cache_clear()
    server = uvicorn.Server(uvicorn.Config(create_app(), port=port, log_level="error"))
    for target in (server.run, lambda: asyncio.run(serve.main())):
        threading.Thread(target=target, daemon=True).start()
    for one in (port, tester_port):
        for _ in range(100):
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", one)) == 0:
                    break
            time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    get_settings.cache_clear()


def run_test(service: str, **files: str) -> dict:
    kinds = {"html": "text/html", "js": "text/javascript"}
    sent = [
        {"path": path, "content": content, "content_type": kinds[path.rpartition(".")[2]]}
        for path, content in ((name.replace("_", "."), text) for name, text in files.items())
    ]
    url = f"{service}/internal/v1/tests"
    response = httpx2.post(url, json={"files": sent}, headers=AUTH, timeout=120)
    assert response.status_code == 200, response.text
    return response.json()


def found(report: dict, level: str = "problem") -> list[str]:
    return [one["message"] for one in report["problems"] if one["level"] == level]


def test_a_good_website_passes(service: str) -> None:
    report = run_test(
        service,
        index_html=f"{HEAD}<h1>Bread</h1><button onclick=\"this.after('Hello')\">Hi</button>"
        "<a href='about.html'>About</a>",
        about_html=f"{HEAD}<h1 id=top>About</h1><a href='#top'>Up</a>",
    )
    assert report["problems"] == report["skipped"] == []
    assert [page["page"] for page in report["pages"]] == ["index.html", "about.html"]
    assert report["pages"][0]["title"] == "Bakery"
    assert report["tried"] == 2  # On a computer and on a phone.
    for picture in report["pages"][0]["pictures"].values():
        assert base64.b64decode(picture).startswith(b"\xff\xd8\xff")


def test_mistakes_are_found_and_explained(service: str) -> None:
    report = run_test(
        service,
        index_html=f"{HEAD}<script src='app.js'></script><a href='#menu'>Menu</a><img src='a.png'>"
        "<div class='big' style='width:600px'>Wide</div><button onclick='order()'>Order</button>"
        "<button>Nothing</button><form><input required><button>Send</button></form>"
        "<button onclick='while(1);'>Freeze</button>",
        app_js="\nfunction order() { basket.add(1) }\nstart()",
    )
    assert sorted(found(report)) == [
        "After pressing “Freeze”: The page stopped responding.",
        "After pressing “Order”: ReferenceError: basket is not defined",
        "ReferenceError: start is not defined",
        "The link “Menu” leads to #menu, which is not on the page.",
        "The page is 218 pixels wider than a phone, because of div.big.",
        "a.png did not load.",
    ]
    assert found(report, "hint") == [
        "Pressing “Nothing” does not seem to do anything.",
        f"After pressing “Send”: {browse.NO_SERVER}",
    ]
    order = next(one for one in report["problems"] if "basket" in one["message"])
    assert (order["check"], order["path"], order["line"]) == ("controls", "app.js", 2)


def test_the_page_cannot_reach_our_network(service: str) -> None:
    secret = f"{service}/health/live"
    report = run_test(
        service,
        index_html=f"""{HEAD}<h1>Hi</h1><script>
          const urls = ['{secret}', 'https://localhost/', 'https://127.0.0.1/', 'https://10.0.0.1/']
          Promise.all(urls.map((url) => fetch(url, {{ mode: 'no-cors' }}).then(() => 1, () => 0)))
            .then((all) => {{ document.title = 'reached ' + all.join('') }})
        </script>""",
    )
    assert report["pages"][0]["title"] == "reached 0000"


@pytest.mark.parametrize(
    ("address", "public"),
    [
        ("8.8.8.8", True),
        ("127.0.0.1", False),
        ("10.1.2.3", False),
        ("169.254.169.254", False),
        ("100.64.0.1", False),
        ("224.0.0.1", False),
        ("::1", False),
        ("fd12::1", False),
    ],
)
def test_only_public_addresses_are_reachable(address: str, public: bool) -> None:
    assert proxy.is_public(address) is public


def test_without_a_test_browser_the_caller_can_try_again(client, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "tester_port", free_port())
    file = {"path": "index.html", "content": "Hi", "content_type": "text/html"}
    url = "/internal/v1/tests"
    assert client.post(url, json={"files": [file]}).status_code == 401
    assert client.post(url, json={"files": [file]}, headers=AUTH).status_code == 503
    assert len(client.app.state.sessions) == 0


def test_pages_hear_what_is_wrong_in_their_own_script_files(service: str) -> None:
    """Browsers hide this for scripts of another website, which every script is to a locked-in page.
    The project page shows these messages under the preview."""
    listen = "<script>addEventListener('error', (e) => { document.title = e.message })</script>"
    report = run_test(
        service, index_html=f"{HEAD}<h1>Hi</h1>{listen}<script src='a.js'></script>", a_js="lost()"
    )
    assert report["pages"][0]["title"] == "Uncaught ReferenceError: lost is not def"


def test_the_browsers_files_leave_the_memory(monkeypatch, tmp_path) -> None:
    (tmp_path / "chrome").mkdir()
    (tmp_path / "chrome/program").write_bytes(b"x")
    (tmp_path / "link").symlink_to(tmp_path / "nowhere")
    dropped = []
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path))
    monkeypatch.setattr(os, "POSIX_FADV_DONTNEED", 4, raising=False)
    monkeypatch.setattr(
        os,
        "posix_fadvise",
        lambda file, *rest: dropped.append((os.fstat(file).st_size, *rest)),
        raising=False,
    )
    serve.give_memory_back()
    assert dropped[0] == (1, 0, 0, 4)
    assert max(size for size, *_ in dropped) > 50_000_000  # Playwright's own Node.


def test_the_memory_in_use_is_logged(tmp_path) -> None:
    assert serve.memory_in_use(tmp_path) == "unknown"
    (tmp_path / "memory.current").write_text(f"{300 << 20}\n")
    (tmp_path / "memory.stat").write_text(f"anon 5\nfile {20 << 20}\n")
    assert serve.memory_in_use(tmp_path) == "300 MB, of which 20 MB are files"
