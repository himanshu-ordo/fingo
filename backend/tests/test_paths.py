import pytest

from apps.projects.paths import InvalidPath, check_path, find_clash


@pytest.mark.parametrize(
    "path", ["index.html", "css/site.css", "a/b/c-1/x_2.min.js", "README.md", "img/photo.JPG"]
)
def test_ordinary_paths_pass(path) -> None:
    assert check_path(path) == path


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/etc/passwd.txt",
        "../secret.txt",
        "a/../b.txt",
        "a//b.txt",
        "./a.txt",
        "a/",
        "a\\b.txt",
        ".env",
        ".git/config.txt",
        "a./b.txt",
        "a b.txt",
        "naïve.txt",
        "a%2e.txt",
        "a\n.txt",
        "a.txt\n",
        "con.txt",
        "aux/a.txt",
        "script.php",
        "noextension",
        "folder.css/noextension",
        "x" * 200 + ".txt",
        "a/" * 8 + "x.txt",
    ],
)
def test_unsafe_or_unusable_paths_are_refused(path) -> None:
    with pytest.raises(InvalidPath):
        check_path(path)


@pytest.mark.parametrize(
    ("path", "other", "clash"),
    [
        ("Style.css", "style.css", True),
        ("img.svg/a.png", "img.svg", True),
        ("img.svg", "img.svg/a.png", True),
        ("img.svgs/a.png", "img.svg", False),
        ("css/a.css", "css/b.css", False),
    ],
)
def test_paths_that_cannot_live_together(path, other, clash) -> None:
    assert find_clash(path, [other]) == (other if clash else None)
