"""Check Markdown paths under a local project root without fetching URLs."""

import argparse
from functools import lru_cache
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import sys
from urllib.parse import unquote

EXTENSIONS = {".md", ".markdown", ".mdown", ".mkd"}
EXCLUDE = {".git", ".hg", ".svn", ".venv", "venv", "node_modules", "__pycache__"}
SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def create_parser():
    # Defer imports so --help and error reports work before installation.
    from markdown_it import MarkdownIt
    from markdown_it.rules_inline import image, link

    class PathParser(MarkdownIt):
        def normalizeLink(self, url):
            # Preserve the author's Unicode spelling and percent escapes in reports.
            return url

    parser = PathParser("commonmark").enable("table")
    parser.inline.ruler.at("link", with_position(link, "link_open"))
    parser.inline.ruler.at("image", with_position(image, "image"))
    return parser


def with_position(rule, kind):
    """Keep the opening bracket's offset, including for reference-style links."""
    def parse(state, silent):
        start, first = state.pos, len(state.tokens)
        matched = rule(state, silent)
        if matched and not silent:
            # A rule may flush pending text or tokenize a nested image.
            token = next(t for t in state.tokens[first:] if t.type == kind)
            token.meta["offset"] = start
        return matched

    return parse


def destinations(parser, text):
    for block in parser.parse(text):
        if block.type != "inline" or not block.map:
            continue
        line, previous = block.map[0] + 1, 0
        for token in block.children or ():
            if "offset" not in token.meta:
                continue
            offset = token.meta["offset"]
            line += block.content.count("\n", previous, offset)
            previous = offset
            is_image = token.type == "image"
            target = token.attrs["src" if is_image else "href"]
            path = target.partition("#")[0].partition("?")[0]
            if path.startswith("//") or SCHEME.match(path):
                continue
            # An empty image source is an error. Fragment-only URLs stay out of scope.
            if path or (is_image and not target):
                yield line, target, path, is_image


@lru_cache(maxsize=256)
def names(directory):
    # Check spelling even on case-insensitive file systems.
    return set(os.listdir(directory))


def check_path(root, source, path, is_image):
    if is_image and not path.strip():
        return "empty-image-path"
    try:
        path = unquote(path, errors="strict").replace("\\", "/")
    except UnicodeDecodeError:
        return "invalid-path"
    if path.startswith("//") or SCHEME.match(path):
        return "outside-root"
    if "\0" in path or (os.name == "nt" and ":" in path):
        return "invalid-path"

    base = "." if path.startswith("/") else source.parent.as_posix()
    relative = PurePosixPath(posixpath.normpath(posixpath.join(base, path.lstrip("/"))))
    if ".." in relative.parts:
        return "outside-root"

    current = root
    for part in relative.parts:
        if not current.is_dir():
            return "not-directory"
        entries = names(current)
        if part not in entries:
            if any(name.casefold() == part.casefold() for name in entries):
                return "case-mismatch"
            return "missing"
        current = (current / part).resolve()
        if not current.is_relative_to(root):
            return "outside-root"

    if not current.exists():
        return "missing"
    if is_image and not current.is_file():
        return "image-not-file"
    if path.endswith("/") and not current.is_dir():
        return "not-directory"
    return None


def sources(root, paths, errors):
    files = set()
    for requested in paths or [root]:
        try:
            path = requested.resolve(strict=True)
            if not path.is_relative_to(root):
                errors.append(f"{requested}: outside project root")
            elif path.is_file() and path.suffix.lower() in EXTENSIONS:
                files.add(path)
            elif path.is_dir():
                for directory, dirs, filenames in os.walk(
                    path, onerror=lambda exc: errors.append(str(exc))
                ):
                    folder = Path(directory)
                    dirs[:] = [
                        d for d in dirs if d not in EXCLUDE
                        and (folder / d).resolve() == folder / d
                    ]
                    for name in filenames:
                        file = folder / name
                        if (file.suffix.lower() in EXTENSIONS
                                and not file.is_symlink() and file.is_file()):
                            files.add(file)
            else:
                errors.append(f"{requested}: expected a Markdown file or directory")
        except (OSError, RuntimeError) as exc:
            errors.append(str(exc))
    return sorted(files)


def scan(root, paths):
    result = dict(files=0, checked=0, issues=[], skipped=[], errors=[])
    if not root.is_dir():
        result["errors"].append(f"{root}: expected a project directory")
        return result

    try:
        parser = create_parser()
    except ModuleNotFoundError as exc:
        if exc.name not in {"markdown_it", "mdurl"}:
            raise
        requirements = Path(__file__).with_name("requirements.txt")
        result["errors"].append(
            f'Missing {exc.name}. Install markdown-it-py and its dependencies with '
            f'python -m pip install -r "{requirements}"'
        )
        return result
    names.cache_clear()
    for file in sources(root, paths, result["errors"]):
        source = file.relative_to(root)
        try:
            text = file.read_text(encoding="utf-8-sig")
            for line, target, path, is_image in destinations(parser, text):
                reason = check_path(root, source, path, is_image)
                if reason != "outside-root":
                    result["checked"] += 1
                if reason:
                    group = "skipped" if reason == "outside-root" else "issues"
                    result[group].append(dict(
                        file=source.as_posix(), line=line, target=target, reason=reason,
                        kind="image" if is_image else "link",
                    ))
            result["files"] += 1
        except (OSError, UnicodeError, RuntimeError) as exc:
            result["errors"].append(f"{source.as_posix()}: {exc}")
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("paths", nargs="*", type=Path, help="Markdown files or directories")
    cli.add_argument("--root", type=Path, default=Path.cwd(), help="project root (default: cwd)")
    cli.add_argument("--json", action="store_true", help="emit one JSON report")
    args = cli.parse_args()
    result = scan(args.root.resolve(), args.paths)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for key in ("issues", "skipped"):
            for item in result[key]:
                print("{file}:{line}: {reason} ({kind}) {target}".format(**item).rstrip())
        for error in result["errors"]:
            print(f"error: {error}", file=sys.stderr)
        print(f"{result['files']} files, {result['checked']} local paths, "
              f"{len(result['issues'])} issues, {len(result['skipped'])} skipped, "
              f"{len(result['errors'])} errors")
    if result["errors"]:
        return 2
    return 1 if result["issues"] else 0


if __name__ == "__main__":
    # Pipes on Windows may otherwise use an encoding that loses file names.
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(main())
