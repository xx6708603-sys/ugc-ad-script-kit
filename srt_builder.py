#!/usr/bin/env python3
"""Build an SRT subtitle file from a plain-text voiceover script.

Input format — one spoken line per text line::

    [2.5] This line lasts exactly 2.5 seconds.
    This line's duration is estimated from its length.
    # lines starting with # are comments and are skipped

Blank lines are skipped. A leading ``[seconds]`` prefix pins a line's
duration; without it the duration is estimated from speaking speed
(Chinese: 4 characters/second, English: 2.5 words/second by default).
Lines longer than ``--max-chars`` characters are split into multiple
cues at punctuation boundaries where possible, with the line's duration
shared proportionally across the pieces.

Usage::

    python3 srt_builder.py script.txt -o out.srt
    python3 srt_builder.py script.txt --gap 0.3 --max-chars 32

Exit codes:
    0  subtitles written successfully
    1  input problem (missing file, empty script, invalid values)
    2  command-line usage error (argparse)
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

DEFAULT_CPS = 4.0  # Chinese characters per second
DEFAULT_WPS = 2.5  # English words per second
DEFAULT_GAP = 0.2  # seconds of silence between cues
DEFAULT_MAX_CHARS = 42  # max characters per subtitle cue
MIN_DURATION = 1.0  # shortest cue, in seconds

_DURATION_PREFIX = re.compile(r"^\[(\d+(?:\.\d+)?)\]\s*(.*)$")
_CJK = re.compile(
    r"[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af]"
)
_WORD = re.compile(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*")
_SPLIT_PUNCT = "。！？；，、.!?;:,"
_TIMESTAMP_RE = re.compile(r"^\d{2}:\d{2}:\d{2},\d{3} --> \d{2}:\d{2}:\d{2},\d{3}$")


@dataclass
class ScriptLine:
    """One spoken line parsed from the script.

    Attributes:
        text: The spoken text (duration prefix removed).
        duration: Explicit duration in seconds, or ``None`` to estimate.
    """

    text: str
    duration: float | None


@dataclass
class Cue:
    """One subtitle cue on the timeline.

    Attributes:
        start: Start time in seconds from the beginning.
        end: End time in seconds (always greater than ``start``).
        text: Subtitle text shown during the cue.
    """

    start: float
    end: float
    text: str


def estimate_duration(text: str, cps: float = DEFAULT_CPS, wps: float | None = None) -> float:
    """Estimate how long ``text`` takes to speak, in seconds.

    Chinese (CJK) characters are timed at ``cps`` characters per second and
    Latin words at ``wps`` words per second, so mixed Chinese/English lines
    are handled additively. When ``wps`` is omitted it is derived from
    ``cps`` (``cps * 0.625``), which keeps the defaults at 4 chars/s and
    2.5 words/s. The result is at least :data:`MIN_DURATION` seconds.

    Args:
        text: The spoken line.
        cps: Speaking speed for CJK characters, in characters per second.
        wps: Speaking speed for Latin words, in words per second.

    Returns:
        Estimated duration in seconds.

    Raises:
        ValueError: If ``cps`` or ``wps`` is not positive.
    """
    if cps <= 0:
        raise ValueError("cps must be positive")
    if wps is None:
        wps = cps * 0.625
    if wps <= 0:
        raise ValueError("wps must be positive")

    cjk_chars = len(_CJK.findall(text))
    words = len(_WORD.findall(text))
    duration = cjk_chars / cps + words / wps
    return max(MIN_DURATION, duration)


def parse_script(text: str) -> list[ScriptLine]:
    """Parse script text into spoken lines.

    Blank lines and lines starting with ``#`` are skipped. A line may start
    with ``[seconds]`` (e.g. ``[3.5]``) to pin its duration.

    Args:
        text: Full contents of the script file.

    Returns:
        The parsed lines in order (possibly empty).

    Raises:
        ValueError: If a ``[seconds]`` prefix is not a positive number.
    """
    lines: list[ScriptLine] = []
    for raw in text.splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = _DURATION_PREFIX.match(stripped)
        if match:
            duration = float(match.group(1))
            spoken = match.group(2).strip()
            if duration <= 0:
                raise ValueError(f"duration prefix must be positive: {raw!r}")
            if not spoken:
                continue
            lines.append(ScriptLine(text=spoken, duration=duration))
        else:
            lines.append(ScriptLine(text=stripped, duration=None))
    return lines


def split_text(text: str, max_chars: int) -> list[str]:
    """Split ``text`` into chunks of at most ``max_chars`` characters.

    Splits prefer the last punctuation mark or space within the limit, so
    chunks break at natural pauses; a chunk with no usable break point is
    cut hard at the limit. No characters are lost (joining the chunks with
    a space reproduces the original words for spaced text).

    Args:
        text: Text to split.
        max_chars: Maximum characters per chunk (must be >= 1).

    Returns:
        A non-empty list of chunks, each within the limit.

    Raises:
        ValueError: If ``max_chars`` is less than 1.
    """
    if max_chars < 1:
        raise ValueError("max_chars must be at least 1")
    text = text.strip()
    if len(text) <= max_chars:
        return [text]

    chunks: list[str] = []
    remaining = text
    while len(remaining) > max_chars:
        window = remaining[:max_chars]
        cut = -1
        for index, char in enumerate(window):
            if char in _SPLIT_PUNCT or char == " ":
                cut = index
        # Only honour a break point in the second half of the window;
        # otherwise a hard cut keeps chunks balanced.
        if cut >= max_chars // 2:
            chunk = remaining[: cut + 1].strip()
            remaining = remaining[cut + 1 :].strip()
        else:
            chunk = window.strip()
            remaining = remaining[max_chars:].strip()
        if chunk:
            chunks.append(chunk)
    if remaining:
        chunks.append(remaining)
    return chunks


def build_cues(
    lines: list[ScriptLine],
    cps: float = DEFAULT_CPS,
    wps: float | None = None,
    gap: float = DEFAULT_GAP,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> list[Cue]:
    """Lay parsed lines out on a subtitle timeline.

    Each line's duration is its explicit ``[seconds]`` value when present,
    otherwise :func:`estimate_duration`. Lines longer than ``max_chars``
    are split with :func:`split_text` and share the line duration in
    proportion to chunk length. ``gap`` seconds of silence separate
    consecutive cues; the first cue starts at 0.

    Args:
        lines: Parsed script lines (must be non-empty).
        cps: CJK speaking speed, characters per second.
        wps: Latin speaking speed, words per second (derived if omitted).
        gap: Silence between cues, in seconds (must be >= 0).
        max_chars: Maximum characters per cue.

    Returns:
        Cues in chronological order with strictly increasing times.

    Raises:
        ValueError: If ``lines`` is empty or a parameter is invalid.
    """
    if not lines:
        raise ValueError("script contains no spoken lines")
    if gap < 0:
        raise ValueError("gap must be >= 0")

    cues: list[Cue] = []
    cursor = 0.0
    for line in lines:
        duration = (
            line.duration if line.duration is not None else estimate_duration(line.text, cps, wps)
        )
        chunks = split_text(line.text, max_chars)
        total_chars = sum(len(chunk) for chunk in chunks) or 1
        for chunk in chunks:
            chunk_duration = duration * (len(chunk) / total_chars)
            chunk_duration = max(chunk_duration, 0.1)
            cues.append(Cue(start=cursor, end=cursor + chunk_duration, text=chunk))
            cursor += chunk_duration + gap
    return cues


def format_timestamp(seconds: float) -> str:
    """Format seconds as an SRT timestamp ``HH:MM:SS,mmm``.

    Args:
        seconds: Time offset in seconds (must be >= 0).

    Returns:
        The formatted timestamp, rounded to the nearest millisecond.

    Raises:
        ValueError: If ``seconds`` is negative.
    """
    if seconds < 0:
        raise ValueError("seconds must be >= 0")
    total_ms = int(round(seconds * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def render_srt(cues: list[Cue]) -> str:
    """Render cues as a complete SRT document.

    Args:
        cues: Cues in chronological order.

    Returns:
        SRT text ending with a blank line, ready to write to a file.
    """
    blocks = []
    for index, cue in enumerate(cues, start=1):
        timing = f"{format_timestamp(cue.start)} --> {format_timestamp(cue.end)}"
        assert _TIMESTAMP_RE.match(timing), f"internal error: bad timestamp {timing!r}"
        blocks.append(f"{index}\n{timing}\n{cue.text}\n")
    return "\n".join(blocks) + "\n" if blocks else ""


def main(argv: list[str] | None = None) -> int:
    """Run the SRT builder CLI.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code: 0 on success, 1 on input problems.
    """
    parser = argparse.ArgumentParser(
        prog="srt_builder.py",
        description=(
            "Build an SRT subtitle file from a plain-text voiceover script "
            "(one spoken line per line; optional [seconds] prefix per line)."
        ),
        epilog=(
            "Examples:\n"
            "  python3 srt_builder.py script.txt -o out.srt\n"
            "  python3 srt_builder.py script.txt --gap 0.3 --max-chars 32\n"
            "  python3 srt_builder.py script.txt --cps 5   # faster speech\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("script", type=Path, help="Path to the script .txt file.")
    parser.add_argument(
        "-o", "--output", type=Path, default=None,
        help="Output .srt path (default: print to stdout).",
    )
    parser.add_argument(
        "--cps", type=float, default=DEFAULT_CPS,
        help=f"Chinese speaking speed in characters/second (default {DEFAULT_CPS}). "
        "English words/second defaults to cps*0.625 unless --wps is given.",
    )
    parser.add_argument(
        "--wps", type=float, default=None,
        help="English speaking speed in words/second (default: derived from --cps).",
    )
    parser.add_argument(
        "--gap", type=float, default=DEFAULT_GAP,
        help=f"Silence between cues in seconds (default {DEFAULT_GAP}).",
    )
    parser.add_argument(
        "--max-chars", type=int, default=DEFAULT_MAX_CHARS,
        help=f"Max characters per subtitle; longer lines are split (default {DEFAULT_MAX_CHARS}).",
    )
    args = parser.parse_args(argv)

    try:
        text = args.script.read_text(encoding="utf-8")
    except FileNotFoundError:
        print(f"error: script file not found: {args.script}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"error: could not read {args.script}: {exc.strerror or exc}", file=sys.stderr)
        return 1
    except UnicodeDecodeError as exc:
        print(f"error: {args.script} is not valid UTF-8: {exc}", file=sys.stderr)
        return 1

    try:
        lines = parse_script(text)
        cues = build_cues(lines, cps=args.cps, wps=args.wps, gap=args.gap, max_chars=args.max_chars)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    srt = render_srt(cues)
    if args.output is None:
        sys.stdout.write(srt)
    else:
        try:
            args.output.write_text(srt, encoding="utf-8")
        except OSError as exc:
            print(f"error: could not write {args.output}: {exc.strerror or exc}", file=sys.stderr)
            return 1
        total = cues[-1].end if cues else 0.0
        print(f"Wrote {len(cues)} cues ({total:.1f}s) to {args.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
