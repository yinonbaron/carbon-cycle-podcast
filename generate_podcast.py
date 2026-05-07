#!/usr/bin/env python3
"""
Generate the carbon-cycle podcast audio from script.md and emit show notes
with accurate timecodes.

Pipeline:
  1. Parse script.md for [SEGMENT: name] blocks.
  2. Synthesise each block separately with espeak-ng.
  3. Measure each WAV's real duration with ffprobe.
  4. Concatenate to a single MP3 with ffmpeg.
  5. Write show_notes.md with timecodes pointing at each paper.

espeak-ng is free, offline, and ships in Ubuntu repositories. Coqui XTTS and
Piper would produce more natural voices, but in this sandbox the model
weights from Hugging Face / GitHub are not reachable, so espeak-ng is the
fallback used here.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).parent
SCRIPT = ROOT / "script.md"
BUILD = ROOT / "build"
OUT_AUDIO = ROOT / "podcast.mp3"
OUT_NOTES = ROOT / "show_notes.md"

# espeak-ng voice configuration. en-us+f3 is a female-leaning English voice;
# slowing pace from default 175 wpm to 165 makes it more listenable.
VOICE = "en-us+f3"
WPM = 165
PITCH = 50

# Paper metadata: which segment carries which paper, the paper title shown in
# the show notes, and the link to the paper.
PAPERS = [
    ("paper1",  "Ants increase soil organic carbon storage and CO2 emissions — meta-analysis (Nature Communications, 5 May 2026)",
                "https://www.nature.com/subjects/carbon-cycle/ncomms"),
    ("paper2",  "Global hotspots of particulate organic carbon losses under climate change (Nature Communications, 2026)",
                "https://www.nature.com/articles/s41467-026-71321-2"),
    ("paper3",  "Larger black-carbon particles from wildfires missed by aircraft (Geophysical Research Letters, 5 May 2026)",
                "https://agupubs.onlinelibrary.wiley.com/journal/19448007"),
    ("paper4",  "Biases in empirical riverine gas-transfer velocity models (Geophysical Research Letters, May 2026)",
                "https://agupubs.onlinelibrary.wiley.com/doi/10.1029/2026GL121645"),
    ("paper5",  "Antarctic Intermediate Water shifts across the Mid-Brunhes Event (Science Advances, 29 April 2026)",
                "https://www.science.org/doi/10.1126/sciadv.ady4567"),
    ("paper6",  "The growing threat of extreme drought-heat to the Amazon carbon sink (AGU Advances, 2026)",
                "https://agupubs.onlinelibrary.wiley.com/doi/10.1029/2026AV002309"),
    ("paper7",  "Synthesis: herbivore- and disturbance-driven controls on tundra carbon balance (Biogeochemistry, 4 May 2026)",
                "https://link.springer.com/journal/10533"),
    ("paper8",  "Non-CO2 greenhouse gases and compound drought-tropical-cyclone interactions (Nature Climate Change, 1-4 May 2026)",
                "https://www.nature.com/nclimate/articles?year=2026"),
    ("paper9",  "AMOC collapse, Southern Ocean carbon release, and ~0.2 °C of extra warming (Communications Earth & Environment, 2026)",
                "https://www.nature.com/articles/s43247-026-03427-w"),
    ("paper10", "Old trees prioritise carbon reserves over growth (New Phytologist, 2026)",
                "https://nph.onlinelibrary.wiley.com/doi/10.1111/nph.70838"),
]


@dataclass
class Segment:
    name: str
    text: str
    wav: Path | None = None
    duration_s: float = 0.0
    start_s: float = 0.0


def need(cmd: str) -> None:
    if shutil.which(cmd) is None:
        sys.exit(f"missing required tool: {cmd}")


def parse_segments(script_text: str) -> list[Segment]:
    segments: list[Segment] = []
    pattern = re.compile(r"^\[SEGMENT:\s*(\w+)\]\s*$", re.MULTILINE)
    matches = list(pattern.finditer(script_text))
    for i, m in enumerate(matches):
        name = m.group(1)
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(script_text)
        body = script_text[start:end].strip()
        if body:
            segments.append(Segment(name=name, text=body))
    return segments


def synthesise(seg: Segment) -> None:
    seg.wav = BUILD / f"{seg.name}.wav"
    subprocess.run(
        [
            "espeak-ng",
            "-v", VOICE,
            "-s", str(WPM),
            "-p", str(PITCH),
            "-w", str(seg.wav),
            seg.text,
        ],
        check=True,
    )


def probe_duration(path: Path) -> float:
    out = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    return float(out)


def concat_to_mp3(segments: list[Segment], out: Path) -> None:
    list_file = BUILD / "concat.txt"
    list_file.write_text("".join(f"file '{s.wav.resolve()}'\n" for s in segments))
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "concat", "-safe", "0",
            "-i", str(list_file),
            "-codec:a", "libmp3lame",
            "-b:a", "96k",
            str(out),
        ],
        check=True,
    )


def fmt_ts(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 60:02d}:{s % 60:02d}"


def write_show_notes(segments: list[Segment], total: float) -> None:
    by_name = {s.name: s for s in segments}
    intro = by_name["intro"]
    outro = by_name["outro"]

    lines: list[str] = []
    lines.append("# The Carbon Cycle Weekly — Show Notes")
    lines.append("")
    lines.append("Episode for **May 7, 2026** • Coverage window: April 30 – May 6, 2026")
    lines.append("")
    lines.append(f"Total runtime: **{fmt_ts(total)}** • Audio: `podcast.mp3`")
    lines.append("")
    lines.append(f"Voice: espeak-ng `{VOICE}` at {WPM} wpm. (Coqui XTTS / Piper would sound")
    lines.append("more natural; their model weights weren't reachable from this sandbox, so")
    lines.append("espeak-ng was used as the offline free-software fallback.)")
    lines.append("")
    lines.append("## Timecodes")
    lines.append("")
    lines.append(f"- `{fmt_ts(intro.start_s)}` — Intro")
    for seg_name, title, link in PAPERS:
        seg = by_name[seg_name]
        lines.append(f"- `{fmt_ts(seg.start_s)}` — [{title}]({link})")
    lines.append(f"- `{fmt_ts(outro.start_s)}` — Outro & wrap-up")
    lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append("- Direct article-page fetches to nature.com, science.org, and")
    lines.append("  agupubs.wiley.com were blocked from this sandbox, so paper details")
    lines.append("  came from journal listings, press releases, and aggregator previews.")
    lines.append("  Verify on the publisher page before citing.")
    lines.append("- Full curated paper list, including honourable mentions, is in")
    lines.append("  `papers.md`; the spoken script is in `script.md`.")
    lines.append("")
    OUT_NOTES.write_text("\n".join(lines))


def main() -> None:
    for tool in ("espeak-ng", "ffmpeg", "ffprobe"):
        need(tool)

    BUILD.mkdir(exist_ok=True)
    segments = parse_segments(SCRIPT.read_text())
    if not segments:
        sys.exit("no [SEGMENT: ...] blocks found in script.md")

    cursor = 0.0
    for seg in segments:
        synthesise(seg)
        seg.duration_s = probe_duration(seg.wav)
        seg.start_s = cursor
        cursor += seg.duration_s
        print(f"  {seg.name:8s}  {fmt_ts(seg.start_s)}  ({seg.duration_s:5.1f}s)")

    concat_to_mp3(segments, OUT_AUDIO)
    total = probe_duration(OUT_AUDIO)
    print(f"\nwrote {OUT_AUDIO} ({fmt_ts(total)})")

    write_show_notes(segments, total)
    print(f"wrote {OUT_NOTES}")


if __name__ == "__main__":
    main()
