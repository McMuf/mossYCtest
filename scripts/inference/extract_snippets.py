"""Extract every fenced code block from the docs snapshot, byte for byte.

Writes docs_snippets/<page>/<nn>_<lang>_<title>.<ext> and docs_snippets/index.json.
Run: python -m scripts.inference.extract_snippets
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SNAP = ROOT / "docs_snapshot"
OUT = ROOT / "docs_snippets"
PAGES = {
    "quickstart": "inference_quickstart.md",
    "openai-compatibility": "inference_openai-compatibility.md",
    "streaming": "inference_streaming.md",
    "tasks": "inference_tasks.md",
}
EXT = {"bash": "sh", "python": "py", "typescript": "ts", "json": "json", "text": "txt"}
FENCE = re.compile(r"^```(\w+)([^\n]*)\n(.*?)^```", re.S | re.M)


def main():
    index = []
    for page, fname in PAGES.items():
        md = (SNAP / fname).read_text()
        (OUT / page).mkdir(parents=True, exist_ok=True)
        for n, m in enumerate(FENCE.finditer(md), 1):
            lang, info, code = m.group(1), m.group(2), m.group(3)
            title = info.replace("theme={null}", "").strip() or lang
            heading = ([h for h in re.findall(r"^(?:#+ |\*\*\d\. )(.+?)\**$", md[: m.start()], re.M)] or [""])[-1]
            slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
            path = OUT / page / f"{n:02d}_{lang}_{slug}.{EXT.get(lang, 'txt')}"
            path.write_text(code)
            index.append({"id": f"{page}#{n:02d}", "page": page, "n": n, "lang": lang, "title": title,
                          "section": heading.strip(), "path": str(path.relative_to(ROOT))})
    (OUT / "index.json").write_text(json.dumps(index, indent=2))
    for s in index:
        print(f"{s['id']:28} {s['lang']:11} {s['title']:18} {s['section']}")


if __name__ == "__main__":
    main()
