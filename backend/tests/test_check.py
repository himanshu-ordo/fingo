import time

import pytest

from apps.projects.check import MAX_PROBLEMS, find_problems


def messages(**files) -> list[tuple]:
    found = find_problems(
        {name.replace("__", "/").replace("_", "."): t for name, t in files.items()}
    )
    return [(p["path"], p["line"], p["message"]) for p in found]


def test_a_correct_site_has_no_problems() -> None:
    assert not messages(
        index_html="""<!doctype html>
            <link rel="stylesheet" href="css/site.css?v=2"><script src="/js/app.js"></script>
            <a href="#menu">Menu</a> <a href="mailto:a@b.c">Mail</a> <a href="//x.org/y">Other</a>
            <a href="https://example.com/missing.html">Web</a> <a href="/">Home</a>
            <a href="./">Me</a>
            <img src="data:image/png;base64,xx"> <img src="img/a%2Db.png" alt="">""",
        css__site_css="@import 'base.css'; body { background: url( ../img/a-b.png ) }",
        css__base_css="/* url(old.png) */",
        js__app_js="",
        data_json='{"a": 1}',
        **{"img__a-b_png": ""},
    )


def test_problems_say_where_and_what() -> None:
    assert messages(
        index_html='<h1>Hi</h1>\n<img src="logo.png">\n'
        '<a href="About.html">x</a><a href="../../x">y</a>',
        about_html="",
        css__site_css="/* one\ntwo */\nbody { background: url('gone.png') }",
        data_json="{\n oops }",
    ) == [
        ("css/site.css", 3, "gone.png does not exist."),
        ("data.json", 2, "This is not valid JSON."),
        ("index.html", 2, "logo.png does not exist."),
        ("index.html", 3, "About.html is written differently from the file name, about.html."),
        ("index.html", 3, "../../x points outside the project."),
    ]


def test_a_site_needs_a_start_page() -> None:
    assert messages(about_html="")[0][2].startswith("There is no index.html")


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("css", "url(" * 120_000),
        ("css", "url(" + " " * 500_000),
        ("css", "/*" * 250_000),
        ("css", "@import " + " " * 500_000),
        ("html", "<a href='x" * 50_000),
        ("html", "<!--" * 120_000),
        ("html", "<" * 500_000),
        ("json", "[" * 500_000),
    ],
)
def test_hostile_files_are_checked_quickly(name, text) -> None:
    started = time.monotonic()
    find_problems({f"a.{name}": text})
    assert time.monotonic() - started < 5


def test_the_number_of_problems_is_limited() -> None:
    assert len(find_problems({"index.html": "<img src=x.png>" * 1000})) == MAX_PROBLEMS
