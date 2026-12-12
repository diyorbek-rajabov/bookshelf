"""Pure-Python replacement for makemessages / compilemessages.

GNU gettext is often missing on Windows and slim Docker images, so this
command does the three things the project needs without it:

    python backend/manage.py translations extract   # update backend/locale/*/LC_MESSAGES/django.po
    python backend/manage.py translations compile   # write django.mo next to each .po
    python backend/manage.py translations check     # fail if any message is untranslated

Extraction understands exactly the forms used in this project:
``_()/gettext()/gettext_lazy()`` with a literal string in Python, and
``{% translate "..." %}`` / ``{% blocktranslate [trimmed] [with ...] %}`` in
templates. If gettext is installed, Django's own makemessages/compilemessages
work on the same files.
"""

from __future__ import annotations

import ast
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils.translation import trim_whitespace

GETTEXT_FUNCS = {"_", "gettext", "gettext_lazy", "gettext_noop"}
PY_DIRS = ("backend/apps", "backend/config")
TEMPLATE_DIRS = ("frontend/templates", "backend/apps")
SKIP_PARTS = {"migrations", "tests", "__pycache__", ".venv"}
PLURAL_FORMS = {
    "uz": "nplurals=2; plural=(n != 1);",
    "en": "nplurals=2; plural=(n != 1);",
    "ru": "nplurals=4; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<12 || n%100>14) ? 1 : "
    "n%10==0 || (n%10>=5 && n%10<=9) || (n%100>=11 && n%100<=14)? 2 : 3);",
}

TRANSLATE_RE = re.compile(r"""{%\s*(?:translate|trans)\s+(?P<q>["'])(?P<msg>.*?)(?P=q)[^%]*%}""")
BLOCK_RE = re.compile(
    r"{%\s*blocktrans(?:late)?(?P<args>[^%]*)%}(?P<body>.*?){%\s*endblocktrans(?:late)?\s*%}",
    re.DOTALL,
)
VAR_RE = re.compile(r"{{\s*(\w+)\s*}}")


@dataclass
class Entry:
    msgid: str
    msgstr: str = ""
    refs: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------
def _skip(path: Path) -> bool:
    return bool(SKIP_PARTS.intersection(path.parts))


def extract_python(base: Path) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for top in PY_DIRS:
        for path in sorted((base / top).rglob("*.py")):
            if _skip(path.relative_to(base)):
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Call) and node.args):
                    continue
                name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", None)
                arg = node.args[0]
                if name in GETTEXT_FUNCS and isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    ref = f"{path.relative_to(base).as_posix()}:{node.lineno}"
                    found.setdefault(arg.value, []).append(ref)
    return found


def _block_msgid(args: str, body: str) -> str:
    msgid = VAR_RE.sub(lambda m: f"%({m.group(1)})s", body)
    if "trimmed" in args.split():
        msgid = trim_whitespace(msgid)
    return msgid


def extract_templates(base: Path) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for top in TEMPLATE_DIRS:
        for path in sorted((base / top).rglob("*.html")):
            if _skip(path.relative_to(base)):
                continue
            text = path.read_text(encoding="utf-8")
            rel = path.relative_to(base).as_posix()
            for match in TRANSLATE_RE.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                found.setdefault(match.group("msg"), []).append(f"{rel}:{line}")
            for match in BLOCK_RE.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                msgid = _block_msgid(match.group("args"), match.group("body"))
                found.setdefault(msgid, []).append(f"{rel}:{line}")
    return found


def extract_all(base: Path) -> dict[str, list[str]]:
    messages = extract_templates(base)
    for msgid, refs in extract_python(base).items():
        messages.setdefault(msgid, []).extend(refs)
    return messages


# ---------------------------------------------------------------------------
# .po reading / writing
# ---------------------------------------------------------------------------
def _unquote(s: str) -> str:
    s = s.strip()
    if not (s.startswith('"') and s.endswith('"')):
        raise ValueError(f"Bad PO string: {s!r}")
    out, i, body = [], 0, s[1:-1]
    escapes = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "r": "\r"}
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            out.append(escapes.get(body[i + 1], body[i + 1]))
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _quote(s: str) -> str:
    escaped = s.replace("\\", "\\\\").replace('"', '\\"').replace("\t", "\\t").replace("\r", "\\r")
    if "\n" not in escaped:
        return f'"{escaped}"'
    parts = escaped.split("\n")
    lines = [p + "\\n" for p in parts[:-1]] + ([parts[-1]] if parts[-1] else [])
    return '""\n' + "\n".join(f'"{line}"' for line in lines)


def read_po(path: Path) -> tuple[dict[str, str], dict[str, bool]]:
    """Return ({msgid: msgstr}, {msgid: is_fuzzy}). The header has msgid ''."""
    entries: dict[str, str] = {}
    fuzzy: dict[str, bool] = {}
    if not path.exists():
        return entries, fuzzy
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8")):
        lines = [line.strip() for line in block.strip().splitlines()]
        is_fuzzy = any(line.startswith("#,") and "fuzzy" in line for line in lines)
        msgid = msgstr = None
        current = None
        for line in lines:
            if line.startswith("msgid "):
                msgid, current = _unquote(line[6:]), "msgid"
            elif line.startswith("msgstr "):
                msgstr, current = _unquote(line[7:]), "msgstr"
            elif line.startswith('"') and current == "msgid":
                msgid += _unquote(line)
            elif line.startswith('"') and current == "msgstr":
                msgstr += _unquote(line)
        if msgid is not None and msgstr is not None:
            entries[msgid] = msgstr
            fuzzy[msgid] = is_fuzzy
    return entries, fuzzy


def write_po(path: Path, lang: str, entries: list[Entry], header: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    out = [
        "# Diyorbek's Bookshelf UI strings.",
        "# Edit msgstr values, then run: python backend/manage.py translations compile",
        "#",
        'msgid ""',
        "msgstr " + _quote(header),
        "",
    ]
    for entry in entries:
        for ref in entry.refs:
            out.append(f"#: {ref}")
        out.append(f"msgid {_quote(entry.msgid)}")
        out.append(f"msgstr {_quote(entry.msgstr)}")
        out.append("")
    path.write_text("\n".join(out), encoding="utf-8", newline="\n")


def default_header(lang: str) -> str:
    return (
        "Project-Id-Version: bookshelf 1.0\n"
        "Report-Msgid-Bugs-To: \n"
        f"Language: {lang}\n"
        "MIME-Version: 1.0\n"
        "Content-Type: text/plain; charset=UTF-8\n"
        "Content-Transfer-Encoding: 8bit\n"
        f"Plural-Forms: {PLURAL_FORMS.get(lang, PLURAL_FORMS['en'])}\n"
    )


def write_mo(path: Path, catalog: dict[str, str]) -> None:
    """Write a GNU .mo file (little-endian, no hash table)."""
    keys = sorted(catalog)
    ids = [k.encode("utf-8") for k in keys]
    strs = [catalog[k].encode("utf-8") for k in keys]
    n = len(keys)
    header_size = 7 * 4
    orig_table = header_size
    trans_table = orig_table + n * 8
    data_start = trans_table + n * 8
    offsets_ids, offsets_strs, blob = [], [], b""
    for b in ids:
        offsets_ids.append((len(b), data_start + len(blob)))
        blob += b + b"\0"
    for b in strs:
        offsets_strs.append((len(b), data_start + len(blob)))
        blob += b + b"\0"
    output = struct.pack("<7I", 0x950412DE, 0, n, orig_table, trans_table, 0, 0)
    output += b"".join(struct.pack("<2I", length, offset) for length, offset in offsets_ids)
    output += b"".join(struct.pack("<2I", length, offset) for length, offset in offsets_strs)
    output += blob
    path.write_bytes(output)


# ---------------------------------------------------------------------------
# Command
# ---------------------------------------------------------------------------
class Command(BaseCommand):
    help = "Extract, compile or check UI translations without GNU gettext."

    def add_arguments(self, parser) -> None:
        parser.add_argument("action", choices=["extract", "compile", "check"])

    def handle(self, *args, action: str, **options) -> None:
        self.base = Path(settings.BASE_DIR)
        self.locale_dir = Path(settings.LOCALE_PATHS[0])
        self.languages = [code for code, _name in settings.LANGUAGES]
        getattr(self, f"do_{action}")()

    def po_path(self, lang: str) -> Path:
        return self.locale_dir / lang / "LC_MESSAGES" / "django.po"

    def do_extract(self) -> None:
        messages = extract_all(self.base)
        for lang in self.languages:
            path = self.po_path(lang)
            existing, _fuzzy = read_po(path)
            header = existing.get("") or default_header(lang)
            entries = []
            for msgid, refs in messages.items():
                msgstr = existing.get(msgid, "")
                if not msgstr and lang == "en":
                    msgstr = msgid  # source strings are English
                entries.append(Entry(msgid=msgid, msgstr=msgstr, refs=sorted(set(refs))))
            entries.sort(key=lambda e: e.refs[0] if e.refs else "")
            write_po(path, lang, entries, header)
            missing = sum(1 for e in entries if not e.msgstr)
            dropped = len([k for k in existing if k and k not in messages])
            self.stdout.write(f"{lang}: {len(entries)} messages, {missing} untranslated, {dropped} obsolete removed")

    def do_compile(self) -> None:
        for lang in self.languages:
            path = self.po_path(lang)
            if not path.exists():
                raise CommandError(f"Missing {path}. Run 'translations extract' first.")
            entries, fuzzy = read_po(path)
            catalog = {k: v for k, v in entries.items() if (v and not fuzzy.get(k)) or k == ""}
            write_mo(path.with_suffix(".mo"), catalog)
            self.stdout.write(self.style.SUCCESS(f"{lang}: compiled {len(catalog) - 1} messages"))

    def do_check(self) -> None:
        messages = extract_all(self.base)
        problems = []
        for lang in self.languages:
            entries, fuzzy = read_po(self.po_path(lang))
            for msgid in messages:
                if not entries.get(msgid):
                    problems.append(f"{lang}: missing translation for {msgid!r}")
                elif fuzzy.get(msgid):
                    problems.append(f"{lang}: fuzzy translation for {msgid!r}")
            mo = self.po_path(lang).with_suffix(".mo")
            if not mo.exists() or mo.stat().st_mtime < self.po_path(lang).stat().st_mtime:
                problems.append(f"{lang}: django.mo is missing or older than django.po (run 'translations compile')")
        if problems:
            raise CommandError("\n".join(problems))
        languages = ", ".join(self.languages)
        self.stdout.write(self.style.SUCCESS(f"All {len(messages)} messages translated in {languages}."))
