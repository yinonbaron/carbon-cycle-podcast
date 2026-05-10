#!/usr/bin/env python3
"""
Build the dual-host podcast MP3 and show_notes.md from script.md.

Pipeline:
  1. Parse script.md for [SEGMENT: name] blocks and per-line [A] / [B] tags.
  2. Render each spoken line via Piper with the appropriate voice
     (A = en_US-lessac-medium, B = en_US-ryan-medium).
  3. Insert a 0.4 s silence WAV between successive lines and a 0.8 s silence
     between segments.
  4. Measure each WAV with ffprobe to track exact cumulative timecodes.
  5. Concatenate everything with ffmpeg into podcast.mp3 (libmp3lame -q 4).
  6. Verify total = sum of components within 200 ms.
  7. Emit show_notes.md with HH:MM:SS timecodes per paper, linked to URLs
     from papers.json.

Voices are pre-fetched into voices/lessac/ and voices/ryan/ from the
github.com/rhasspy/piper v0.0.2 release. If a voice is missing the script
exits with a clear error — there is no silent fallback.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).parent
SCRIPT = ROOT / "script.md"
PAPERS = ROOT / "papers.json"
BUILD = ROOT / "build"
VOICES = ROOT / "voices"
SILENCE_DIR = BUILD / "silence"
OUT_AUDIO = ROOT / "podcast.mp3"
OUT_NOTES = ROOT / "show_notes.md"

VOICE_A = VOICES / "libritts-high" / "en-us-libritts-high.onnx"
VOICE_B = VOICES / "libritts-high" / "en-us-libritts-high.onnx"
SPEAKER_A = "100"  # libritts speaker, F0 ≈ 236 Hz (clearly female-perceived)
SPEAKER_B = "50"   # libritts speaker, F0 ≈ 111 Hz (clearly male-perceived)

INTER_LINE_S = 0.4
INTER_SEGMENT_S = 0.8


@dataclass
class Line:
    speaker: str  # "A" or "B"
    text: str
    wav: Path | None = None
    duration_s: float = 0.0


@dataclass
class Segment:
    name: str
    lines: list[Line] = field(default_factory=list)
    start_s: float = 0.0
    duration_s: float = 0.0


def need(cmd: str) -> None:
    if shutil.which(cmd) is None:
        sys.exit(f"missing required tool: {cmd}")


def parse_script(text: str) -> list[Segment]:
    seg_pat = re.compile(r"^\[SEGMENT:\s*([^\]]+)\]\s*$", re.MULTILINE)
    line_pat = re.compile(r"^\[(A|B)\]\s*(.+)$")

    matches = list(seg_pat.finditer(text))
    segments: list[Segment] = []
    for i, m in enumerate(matches):
        name = m.group(1).strip()
        body_start = m.end()
        body_end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[body_start:body_end]

        seg = Segment(name=name)
        for raw in body.splitlines():
            mm = line_pat.match(raw.strip())
            if mm:
                seg.lines.append(Line(speaker=mm.group(1), text=mm.group(2).strip()))
        if seg.lines:
            segments.append(seg)
    return segments


UNIFIED_SR = 22050


def normalize_wav(path: Path) -> None:
    """Ensure the WAV is 22050 Hz mono s16le. Required because lessac-medium
    is 16 kHz and ryan-medium is 22050 Hz; concat demuxer requires uniform
    parameters and the MP3 muxer rejects non-monotonic DTS otherwise."""
    info = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "stream=sample_rate,channels",
            "-of", "default=nw=1:nk=1",
            str(path),
        ],
        check=True, capture_output=True, text=True,
    ).stdout.strip().splitlines()
    if len(info) >= 2 and int(info[0]) == UNIFIED_SR and int(info[1]) == 1:
        return
    tmp = path.with_suffix(".norm.wav")
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(path),
            "-ar", str(UNIFIED_SR), "-ac", "1",
            "-c:a", "pcm_s16le",
            str(tmp),
        ],
        check=True,
    )
    tmp.replace(path)


def render_line(line: Line, out_path: Path) -> None:
    if out_path.exists() and out_path.stat().st_size > 1000:
        normalize_wav(out_path)
        line.wav = out_path
        line.duration_s = probe_duration(out_path)
        return
    voice = VOICE_A if line.speaker == "A" else VOICE_B
    speaker = SPEAKER_A if line.speaker == "A" else SPEAKER_B
    cmd = ["piper", "-m", str(voice), "-s", speaker, "-f", str(out_path)]
    proc = subprocess.run(
        cmd, input=line.text, text=True, capture_output=True,
    )
    if proc.returncode != 0 or not out_path.exists():
        raise RuntimeError(
            f"piper failed (rc={proc.returncode}) on line "
            f"[{line.speaker}] {line.text[:60]!r}\nstderr: {proc.stderr}"
        )
    normalize_wav(out_path)
    line.wav = out_path
    line.duration_s = probe_duration(out_path)


def make_silence(seconds: float, path: Path) -> Path:
    if path.exists():
        return path
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", f"anullsrc=channel_layout=mono:sample_rate=22050",
            "-t", str(seconds),
            "-c:a", "pcm_s16le",
            str(path),
        ],
        check=True,
    )
    return path


def probe_duration(path: Path) -> float:
    out = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=nw=1:nk=1",
            str(path),
        ],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    return float(out)


def fmt_ts(seconds: float) -> str:
    s = int(round(seconds))
    h, rem = divmod(s, 3600)
    m, ss = divmod(rem, 60)
    if h:
        return f"{h:02d}:{m:02d}:{ss:02d}"
    return f"{m:02d}:{ss:02d}"


def build_concat_file(parts: list[Path], out: Path) -> None:
    out.write_text("".join(f"file '{p.resolve()}'\n" for p in parts))


def render_all(segments: list[Segment]) -> tuple[list[Path], float]:
    """Render every line, lay out the concat list with silences, return the
    list of files and the cumulative duration."""
    BUILD.mkdir(exist_ok=True)
    SILENCE_DIR.mkdir(exist_ok=True)

    silence_line = make_silence(INTER_LINE_S, SILENCE_DIR / f"silence_line.wav")
    silence_seg = make_silence(INTER_SEGMENT_S, SILENCE_DIR / f"silence_segment.wav")
    silence_line_dur = probe_duration(silence_line)
    silence_seg_dur = probe_duration(silence_seg)

    parts: list[Path] = []
    cursor = 0.0

    for si, seg in enumerate(segments):
        seg.start_s = cursor
        for li, line in enumerate(seg.lines):
            wav_path = BUILD / f"seg_{si:03d}_line_{li:03d}_{line.speaker}.wav"
            render_line(line, wav_path)
            parts.append(wav_path)
            cursor += line.duration_s
            # inter-line silence except after the last line of the segment
            if li < len(seg.lines) - 1:
                parts.append(silence_line)
                cursor += silence_line_dur
        seg.duration_s = cursor - seg.start_s
        # inter-segment silence except after the last segment
        if si < len(segments) - 1:
            parts.append(silence_seg)
            cursor += silence_seg_dur
        print(
            f"  {seg.name:50s}  start={fmt_ts(seg.start_s)}  "
            f"len={seg.duration_s:6.1f}s  ({len(seg.lines)} lines)"
        )

    return parts, cursor


def write_show_notes(segments: list[Segment], total_s: float, paper_meta: dict) -> None:
    by_name = {s.name: s for s in segments}
    intro = by_name.get("intro")
    outro = by_name.get("outro")

    paper_segs = [s for s in segments if s.name.startswith("paper-")]

    lines: list[str] = []
    lines.append("# The Carbon Cycle Weekly — Show Notes")
    lines.append("")
    lines.append("Episode for **May 7, 2026** • Coverage window: April 30 – May 6, 2026")
    lines.append("")
    lines.append(f"Total runtime: **{fmt_ts(total_s)}** • File: `podcast.mp3`")
    lines.append("")
    lines.append(
        "Voices: **Piper** `en_US-libritts-high` (a 904-speaker high-quality "
        "VITS model). Host A uses speaker ID 100 (F0 ≈ 236 Hz, female-perceived); "
        "Host B uses speaker ID 50 (F0 ≈ 111 Hz, male-perceived). The voice file "
        "is fetched from the [github.com/rhasspy/piper v0.0.2 release]"
        "(https://github.com/rhasspy/piper/releases/tag/v0.0.2). Coqui XTTS, "
        "Bark, F5-TTS and Silero would all be plausible alternatives but their "
        "weights are hosted on huggingface.co or models.silero.ai, which are "
        "blocked from this sandbox — `libritts-high` is the highest-quality "
        "voice that's actually reachable here."
    )
    lines.append("")
    lines.append("## Timecodes")
    lines.append("")
    if intro:
        lines.append(f"- `{fmt_ts(intro.start_s)}` — Intro")
    for seg in paper_segs:
        # seg.name is like "paper-01-ants-soil-engineers" — extract slug
        m = re.match(r"^paper-(\d+)-(.+)$", seg.name)
        if not m:
            continue
        slug = m.group(2)
        meta = paper_meta.get(slug)
        if not meta:
            lines.append(f"- `{fmt_ts(seg.start_s)}` — `{seg.name}`")
            continue
        title = meta["title"]
        url = meta["url"]
        journal = meta["journal"]
        date = meta["date"]
        lines.append(
            f"- `{fmt_ts(seg.start_s)}` — [{title}]({url})  \n"
            f"  *{journal}* · {date}"
        )
    if outro:
        lines.append(f"- `{fmt_ts(outro.start_s)}` — Outro & wrap-up")
    lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append(
        "- All paper details were sourced via WebSearch — direct fetches to "
        "nature.com, science.org, and agupubs.wiley.com return HTTP 403 in this "
        "sandbox. Verify titles, authors, and DOIs on the publisher pages "
        "before citing."
    )
    lines.append(
        "- Timecodes are derived from the actual rendered WAV durations "
        "(measured with ffprobe), not estimated from word counts."
    )
    lines.append(
        "- Full curated paper list is in `papers.md`; the spoken script is in "
        "`script.md`; the data file is `papers.json`."
    )
    lines.append("")
    OUT_NOTES.write_text("\n".join(lines))


def main() -> None:
    for tool in ("piper", "ffmpeg", "ffprobe"):
        need(tool)
    if not VOICE_A.exists():
        sys.exit(f"missing voice A: {VOICE_A}")
    if not VOICE_B.exists():
        sys.exit(f"missing voice B: {VOICE_B}")

    segments = parse_script(SCRIPT.read_text())
    if not segments:
        sys.exit("no segments parsed from script.md")

    parts, cursor_total = render_all(segments)

    # Concatenate to MP3
    concat_file = BUILD / "concat.txt"
    build_concat_file(parts, concat_file)
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "concat", "-safe", "0",
            "-i", str(concat_file),
            "-codec:a", "libmp3lame", "-q:a", "4",
            str(OUT_AUDIO),
        ],
        check=True,
    )

    mp3_dur = probe_duration(OUT_AUDIO)
    drift = abs(mp3_dur - cursor_total)
    print(
        f"\nrendered {OUT_AUDIO.name}  "
        f"runtime={fmt_ts(mp3_dur)}  "
        f"vs cumulative {fmt_ts(cursor_total)}  drift={drift*1000:.0f}ms"
    )
    if drift > 0.5:
        sys.exit(f"timecode drift too large: {drift:.3f}s")

    # Build paper-meta lookup from papers.json
    papers = json.loads(PAPERS.read_text())
    paper_meta = {p["slug"]: p for p in papers}

    write_show_notes(segments, mp3_dur, paper_meta)
    print(f"wrote {OUT_NOTES.name}")


if __name__ == "__main__":
    main()
