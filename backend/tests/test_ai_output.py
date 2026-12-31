import json

import pytest

from apps.ai.output import BadOutput, LiveReader, read_site
from apps.ai.prompts import MAX_FILES
from apps.ai.providers.base import Answer
from apps.projects import paths

PAGE = "<!doctype html><html><h1>Hi</h1></html>\n"


def answer(files, **extra) -> Answer:
    return Answer(json.dumps({"summary": "S", "plan": [], "files": files, **extra}), "m")


def file(path="index.html", content=PAGE) -> dict:
    return {"path": path, "content": content}


def test_a_good_answer() -> None:
    site = read_site(answer([file(), file("css/a.css", "h1 {}")], summary=" A \n site "), [])
    assert site.summary == "A site"
    assert site.files == {"index.html": PAGE, "css/a.css": "h1 {}"}


@pytest.mark.parametrize(
    ("files", "problem"),
    [
        ([], "at least one"),
        ("x", "at least one"),
        ([file("a.html")], "index.html is missing"),
        ([file(), file("../../etc/passwd.txt")], "letters"),
        ([file(), file("/a.css", "")], "letters"),
        ([file(), file(".env", "")], "letters"),
        ([file(), file("run.php", "")], "one of these types"),
        ([file(), file("a.png", "x")], "Only text"),
        ([file(), file("INDEX.html")], "next to index.html"),
        ([file(), file("images/logo.PNG/x.css", "")], "next to images/logo.png"),
        ([file(), {"path": "a.css"}], "both as text"),
        ([file(), {"path": 1, "content": "x"}], "both as text"),
        ([file(), None], "both as text"),
        ([file(content="Here is your site!")], "not a complete HTML"),
        ([file(), file("a.css", " <style>h1{}</style>")], "is HTML, not .css"),
        # Seen for real: valid JSON, marked as finished, but the files are not.
        ([file(content='<!doctype html><html><div class="menu" role=')], "cut off"),
        ([file(), file("a.css", "/* Combined index.html continuation and CSS */")], "no rules"),
        ([file(), file("a.css", "h1 { color: red } p { color")], "without its"),
        ([file(), file("a.js", "a\0b")], "not text"),
        ([file(), file("a.js", "\ud800")], "not text"),
        ([file(), file("a.css", "é" * (paths.MAX_TEXT_BYTES // 2 + 1))], "too large"),
        ([file(f"a{n}.html") for n in range(MAX_FILES + 1)], "at most"),
    ],
)
def test_bad_answers_are_refused_whole(files, problem) -> None:
    with pytest.raises(BadOutput, match=problem):
        read_site(answer(files), ["images/logo.png"])


@pytest.mark.parametrize("text", ["", "Sure! {", "[1]", "null", '"x"', "[" * 100_000])
def test_answers_that_are_not_the_right_json(text) -> None:
    with pytest.raises(BadOutput):
        read_site(Answer(text, "m"), [])


def test_an_answer_that_was_cut_off() -> None:
    with pytest.raises(BadOutput, match="cut off"):
        read_site(Answer(answer([file()]).text, "m", cut_off=True), [])


def test_braces_in_text_do_not_count() -> None:
    css = 'a::before { content: \'{\' } /* } */ b::after { content: "\\"}" }'
    assert read_site(answer([file(), file("a.css", css)]), []).files["a.css"] == css


def test_hostile_css_is_read_quickly() -> None:
    for piece in ("/*", '"', "'\\", "/*/", "*"):
        with pytest.raises(BadOutput):
            read_site(answer([file(), file("a.css", piece * 100_000)]), [])


def test_the_summary_is_only_decoration() -> None:
    assert read_site(answer([file()], summary=["x"]), []).summary == ""
    assert read_site(answer([file()], summary="a\0\ud800b" * 200), []).summary == ("ab" * 200)[:300]


def test_following_an_unfinished_answer() -> None:
    content = 'say \\"path\\": \\"fake.html\\"'
    text = (
        '{"summary": "S", "plan": ["Hero", "Menu \\"daily\\""], "files": ['
        f'{{"path": "index.html", "content": "{content}"}}, '
        '{"path": "css/a.css", "content": ""}]}'
    )
    reader = LiveReader()
    news = [reader.feed(letter) for letter in text]
    assert list(dict.fromkeys(item for item in news if item)) == [
        ("planning", "Hero"),
        ("planning", 'Menu \\"daily\\"'),
        ("writing", "Writing index.html"),
        ("writing", "Writing css/a.css"),
    ]
