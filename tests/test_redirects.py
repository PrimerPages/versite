from __future__ import annotations

from pathlib import Path

import pytest

from versite.redirects import render_redirect, write_redirect


def test_render_redirect_contains_href() -> None:
    content = render_redirect("../1.0/")
    assert "../1.0/" in content


def test_write_redirect(tmp_path: Path) -> None:
    target = tmp_path / "latest" / "index.html"
    write_redirect(target, "../1.0/")
    assert "../1.0/" in target.read_text(encoding="utf-8")


@pytest.mark.parametrize("target_exists", [True, False])
def test_write_redirect_replaces_symlink_without_changing_target(
    tmp_path: Path, target_exists: bool,
) -> None:
    target = tmp_path / "homepage.html"
    if target_exists:
        target.write_text("Original homepage", encoding="utf-8")
    redirect = tmp_path / "index.html"
    redirect.symlink_to(target.name)

    write_redirect(redirect, "./latest/")

    assert not redirect.is_symlink()
    assert 'href="./latest/"' in redirect.read_text(encoding="utf-8")
    if target_exists:
        assert target.read_text(encoding="utf-8") == "Original homepage"
    else:
        assert not target.exists()
