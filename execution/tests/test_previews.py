import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import pages, sessions
from app.sessions import Sessions, SiteFile
from tests.conftest import TOKEN

AUTH = {"X-Internal-Token": TOKEN}
PROJECT = str(uuid4())
PAGE = "<!doctype html>\n<html>\n<head><title>Hi</title></head><body>Hi</body></html>"


def text(path: str, content: str, content_type: str = "text/html") -> dict:
    return {"path": path, "content": content, "content_type": content_type}


def save(client: TestClient, *files: dict, project: str = PROJECT):
    url = f"/internal/v1/previews/{project}"
    return client.put(url, json={"files": list(files)}, headers=AUTH)


def test_a_website_is_shown_and_refreshed_under_one_address(client: TestClient) -> None:
    first = save(client, text("index.html", PAGE), text("css/a.css", "h1 {}", "text/css")).json()
    page = client.get(first["path"])
    assert page.status_code == 200
    assert page.text == PAGE.replace("<head>", '<head><script src="/frame.js"></script>')
    assert client.get(first["path"][:-1]).text == page.text
    style = client.get(first["path"] + "css/a.css")
    assert (style.text, style.headers["content-type"]) == ("h1 {}", "text/css; charset=utf-8")

    second = save(client, text("index.html", PAGE.replace("Hi", "New"))).json()
    assert (second["path"], second["revision"]) == (first["path"], 2)
    assert "New" in client.get(first["path"]).text
    assert client.get(first["path"] + "css/a.css").status_code == 404


def test_every_answer_to_a_browser_locks_the_page_in(client: TestClient) -> None:
    image = {"path": "b.png", "content_type": "image/png", "link": "https://x.test/b"}
    drawing = text("a.svg", "<svg/>", "image/svg+xml")
    path = save(client, text("index.html", PAGE), drawing, image).json()["path"]
    for address in ("", "a.svg", "b.png", "nothing.html", "../../p/wrong/", "../../frame.js"):
        response = client.get(path + address, follow_redirects=False)
        policy = response.headers["content-security-policy"]
        assert policy.startswith("sandbox allow-scripts ")
        assert "allow-same-origin" not in policy
        assert "allow-top-navigation" not in policy
        assert "frame-ancestors http://localhost:5173" in policy
        assert response.headers["referrer-policy"] == "no-referrer"
        assert response.headers["cache-control"] == "no-store"
        assert "set-cookie" not in response.headers


def test_assets_come_from_where_they_are_stored(client: TestClient) -> None:
    link = "https://storage.test/a.png?token=x"
    path = save(client, {"path": "a.png", "content_type": "image/png", "link": link}).json()["path"]
    response = client.get(path + "a.png", follow_redirects=False)
    assert (response.status_code, response.headers["location"]) == (302, link)


def test_links_from_the_root_of_the_website_work(client: TestClient) -> None:
    page = (
        "<html><head><link href=\"/a.css\"></head><a href=/about.html><img src = '/i.png'>"
        '<a href="//other.test/x"><a href="https://x.test/"><a href="b.html"> href="/text'
    )
    css = "a { background: url(/i.png) } b { background: url('/j.png') } c { x: url(//k) }"
    path = save(client, text("index.html", page), text("a.css", css, "text/css")).json()["path"]
    shown = client.get(path).text
    for expected in (f'href="{path}a.css"', f"href={path}about.html", f"src = '{path}i.png'",
                     '"//other.test/x"', '"https://x.test/"', '"b.html"'):  # fmt: skip
        assert expected in shown
    shown = client.get(path + "a.css").text
    assert f"url({path}i.png)" in shown
    assert f"url('{path}j.png')" in shown
    assert "url(//k)" in shown


@pytest.mark.parametrize(
    ("page", "start"),
    [
        ("<!DOCTYPE html><p>x", "<!DOCTYPE html><script"),
        ('<!doctype html><html lang="en"><p>x', '<!doctype html><html lang="en"><script'),
        ("<header>x</header>", "<script"),
        ("", "<script"),
    ],
)
def test_the_helper_comes_first_but_after_the_doctype(client: TestClient, page, start) -> None:
    path = save(client, text("index.html", page)).json()["path"]
    assert client.get(path).text.startswith(start)


def test_internal_endpoints_need_the_token_and_do_not_exist_publicly(
    client: TestClient, monkeypatch
) -> None:
    url = f"/internal/v1/previews/{PROJECT}"
    assert client.put(url, json={"files": []}).status_code == 401
    assert client.delete(url).status_code == 401
    monkeypatch.setattr(
        "app.main.get_settings", lambda: type("S", (), {"public_host": "preview.test"})
    )
    public = {**AUTH, "Host": "preview.test"}
    assert client.put(url, json={"files": []}, headers=public).status_code == 404
    assert client.put(url, json={"files": []}, headers=AUTH).status_code == 200


@pytest.mark.parametrize(
    "file",
    [
        {"path": "a", "content_type": "text/html"},
        {"path": "a", "content_type": "text/html", "content": "x", "link": "https://x.test"},
        {"path": "a", "content_type": "text/html", "link": "javascript:alert(1)"},
        {"path": "a", "content_type": "text/html\r\nX: y", "content": "x"},
        {"path": "", "content_type": "text/html", "content": "x"},
    ],
)
def test_bad_files_are_refused(client: TestClient, file: dict) -> None:
    assert save(client, file).status_code == 422


def test_large_bodies_are_refused_unread(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr("app.main.MAX_BODY_BYTES", 100)
    assert save(client, text("index.html", "x" * 100)).status_code == 413


def test_a_closed_preview_is_gone(client: TestClient) -> None:
    path = save(client, text("index.html", PAGE)).json()["path"]
    for _ in range(2):  # Closing twice is fine.
        url = f"/internal/v1/previews/{PROJECT}"
        assert client.delete(url, headers=AUTH).status_code == 204
    response = client.get(path)
    assert response.status_code == 404
    assert 'data-problem="expired"' in response.text


def test_sessions_end() -> None:
    now = 0.0
    store = Sessions(clock=lambda: now)
    files = {"index.html": SiteFile("text/html", "x")}
    idle, busy = store.save("a", files), store.save("b", files)
    assert idle.token != busy.token
    assert len(idle.token) > 40
    for _ in range(3):
        now += sessions.IDLE_SECONDS - 1
        assert store.get(busy.token)
    assert store.get(idle.token) is None
    assert store.clean() == 1
    assert len(store) == 1
    now = sessions.LONGEST_SECONDS  # Even if someone keeps looking.
    assert store.get(busy.token) is None
    assert store.save("b", files).token != busy.token


def test_the_least_used_sessions_make_room(monkeypatch) -> None:
    monkeypatch.setattr(sessions, "MAX_TOTAL_BYTES", 10)
    now = 0.0
    store = Sessions(clock=lambda: now)
    made = []
    for name in "abc":
        now += 1
        made.append(store.save(name, {"index.html": SiteFile("text/html", "12345")}))
    assert [bool(store.get(one.token)) for one in made] == [False, True, True]
    huge = store.save("d", {"index.html": SiteFile("text/html", "x" * 50)})
    assert store.get(huge.token)
    assert len(store) == 1


def test_hostile_files_are_served_quickly() -> None:
    started = time.monotonic()
    for piece in ("<head ", "<html " * 2, " href=", " href =  ", "url( ", "@import ", "\t"):
        page = piece * 80_000
        pages._ROOT_LINK.sub("", page)
        pages._ROOT_CSS_LINK.sub("", page)
        pages._with_helper(page)
    assert time.monotonic() - started < 2


@pytest.mark.parametrize(
    ("tag", "own"),
    [
        ('<script src="a.js">', True),
        ("<script defer src='/js/a.js'>", True),
        ("<SCRIPT type=module src=a.js>", True),
        ('<script src="https://cdn.test/a.js">', False),
        ('<script async src="//cdn.test/a.js">', False),
        ("<script>const src = 'a.js'</script>", False),
        ('<script data-src="a.js">', False),
    ],
)
def test_only_own_scripts_are_loaded_so_that_mistakes_show(client, tag, own) -> None:
    path = save(client, text("index.html", f"<head></head>{tag}")).json()["path"]
    assert ('crossorigin="anonymous"' in client.get(path).text) is own


def test_hostile_script_tags_are_not_slow(client: TestClient) -> None:
    path = save(client, text("index.html", "<script " * 50_000)).json()["path"]
    start = time.perf_counter()
    client.get(path)
    assert time.perf_counter() - start < 2
