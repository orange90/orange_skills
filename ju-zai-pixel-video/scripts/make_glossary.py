"""Tie a learner's glossary to the released SRT and build an offline video guide."""
import argparse
import base64
import csv
from html import escape
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import quote


def seconds(value):
    h, m, s = value.replace(",", ".").split(":")
    return 3600 * int(h) + 60 * int(m) + float(s)


def subtitles(path):
    rows = []
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig").strip()):
        _, span, *lines = block.splitlines()
        start = seconds(span.split(" --> ")[0])
        speaker, _, text = "".join(lines).partition("：")
        rows.append((start, speaker, text))
    return rows


def compact(value):
    return "".join(value.split()).casefold()


def align(spec, rows):
    """Match contiguous subtitle fragments to each original line, including clip captions."""
    shots = {}
    pos = 0
    for chapter in spec["chapters"]:
        for cue in chapter["cues"]:
            target = compact(cue["caption"] if "clip" in cue and "caption" in cue else cue.get("text", ""))
            if not target:
                continue
            speaker = cue.get("speaker", "试听")
            first, joined = pos, ""
            while joined != target and pos < len(rows):
                _, actual, line = rows[pos]
                joined += compact(line)
                if actual != speaker or not target.startswith(joined):
                    raise ValueError(f"SRT 与剧本在第 {pos + 1} 条不一致")
                pos += 1
            if joined != target:
                raise ValueError("SRT 未包含最后一段台词")
            key = cue.get("id", cue.get("shot"))
            if key:
                shots.setdefault(key, []).append((chapter["name"], rows[first:pos]))
    if pos != len(rows):
        raise ValueError("SRT 还有未匹配的字幕")
    return shots


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("episode", "film", "srt", "terms", "out"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--note", default="")
    parser.add_argument("--sources", type=Path, help="包含 title 和 url 字段的 JSON 数组")
    args = parser.parse_args()
    spec = json.loads(args.episode.read_text())
    shots = align(spec, subtitles(args.srt))
    entries = []
    with args.terms.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.reader(stream, delimiter="|"):
            if not row:
                continue
            key, term, meaning, example, distinction = row
            found = shots.get(key, [])
            if len(found) != 1:
                raise ValueError(f"术语 {term} 对应的镜头 {key} 缺失或重复，可给这句设置唯一 id")
            chapter, marks = found[0]
            start = next((t for t, _, line in marks if compact(term) in compact(line)), marks[0][0])
            entries.append(dict(term=term, meaning=meaning, example=example, distinction=distinction,
                                chapter=chapter, start=start))
    if not entries:
        raise ValueError("术语表为空")
    entries.sort(key=lambda item: item["start"])
    template = (Path(__file__).resolve().parents[1] / "assets" / "glossary.html").read_text()
    image = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(args.film), "-frames:v", "1",
                                     "-vf", "scale=768:-2", "-f", "image2pipe", "-c:v", "mjpeg", "-"])
    def relative(path):
        return quote(os.path.relpath(path.resolve(), args.out.parent.resolve()))
    sources = json.loads(args.sources.read_text()) if args.sources else []
    data = json.dumps({"entries": entries, "sources": sources, "note": args.note},
                      ensure_ascii=False).replace("<", "\\u003c")
    values = {"TITLE": escape(spec["title"].replace("\n", "")), "COUNT": str(len(entries)),
              "FILM": relative(args.film), "SRT": relative(args.srt), "PAYLOAD": data,
              "POSTER": "data:image/jpeg;base64," + base64.b64encode(image).decode("ascii")}
    page = re.sub(r"@@(\w+)@@", lambda m: values[m[1]], template)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
