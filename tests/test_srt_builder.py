"""Tests for srt_builder.py: timing, splitting, format, and CLI behaviour."""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import srt_builder as sb  # noqa: E402

TIMING_RE = re.compile(
    r"^(\d{2}):(\d{2}):(\d{2}),(\d{3}) --> (\d{2}):(\d{2}):(\d{2}),(\d{3})$"
)


def parse_srt(text: str) -> list[tuple[int, float, float, str]]:
    """Parse SRT text into (index, start, end, body) tuples, strictly."""
    blocks = [b for b in text.strip().split("\n\n") if b.strip()]
    parsed = []
    for block in blocks:
        lines = block.splitlines()
        assert len(lines) >= 3, f"malformed block: {block!r}"
        index = int(lines[0])
        match = TIMING_RE.match(lines[1])
        assert match, f"bad timing line: {lines[1]!r}"
        parts = [int(g) for g in match.groups()]
        start = parts[0] * 3600 + parts[1] * 60 + parts[2] + parts[3] / 1000
        end = parts[4] * 3600 + parts[5] * 60 + parts[6] + parts[7] / 1000
        parsed.append((index, start, end, "\n".join(lines[2:])))
    return parsed


class EstimateDurationTest(unittest.TestCase):
    """Speaking-speed estimation for Chinese, English, and mixed lines."""

    def test_chinese_only(self) -> None:
        # 8 CJK chars at 4 chars/s = 2.0s
        self.assertAlmostEqual(sb.estimate_duration("你好世界你好世界"), 2.0)

    def test_english_only(self) -> None:
        # 5 words at 2.5 words/s = 2.0s
        self.assertAlmostEqual(sb.estimate_duration("this is a simple test"), 2.0)

    def test_mixed_chinese_english_additive(self) -> None:
        # 4 CJK chars (1.0s) + 5 words (2.0s) = 3.0s
        self.assertAlmostEqual(sb.estimate_duration("你好世界 this is a simple test"), 3.0)

    def test_cps_scales_both_languages(self) -> None:
        # Doubling cps halves the Chinese time and the derived English time.
        self.assertAlmostEqual(sb.estimate_duration("你好世界你好世界", cps=8.0), 1.0)
        self.assertAlmostEqual(sb.estimate_duration("one two three four five", cps=8.0), 1.0)

    def test_explicit_wps_overrides_derived(self) -> None:
        self.assertAlmostEqual(sb.estimate_duration("one two three four five", wps=5.0), 1.0)

    def test_minimum_duration_floor(self) -> None:
        self.assertAlmostEqual(sb.estimate_duration("好"), sb.MIN_DURATION)
        self.assertAlmostEqual(sb.estimate_duration("hi"), sb.MIN_DURATION)

    def test_invalid_speeds_rejected(self) -> None:
        with self.assertRaises(ValueError):
            sb.estimate_duration("test", cps=0)
        with self.assertRaises(ValueError):
            sb.estimate_duration("test", wps=-1)


class ParseScriptTest(unittest.TestCase):
    """Script parsing: prefixes, blanks, comments."""

    def test_duration_prefix_parsed(self) -> None:
        lines = sb.parse_script("[3.5] Hello there\n[2] Second line")
        self.assertEqual(lines[0].duration, 3.5)
        self.assertEqual(lines[0].text, "Hello there")
        self.assertEqual(lines[1].duration, 2.0)

    def test_plain_line_has_no_duration(self) -> None:
        lines = sb.parse_script("Just a line")
        self.assertIsNone(lines[0].duration)

    def test_blank_lines_and_comments_skipped(self) -> None:
        lines = sb.parse_script("\n# a comment\nFirst\n\n   \n# another\nSecond\n")
        self.assertEqual([line.text for line in lines], ["First", "Second"])

    def test_prefix_only_line_skipped(self) -> None:
        lines = sb.parse_script("[3]\nReal line")
        self.assertEqual([line.text for line in lines], ["Real line"])

    def test_empty_script_parses_to_empty(self) -> None:
        self.assertEqual(sb.parse_script("\n# only comments\n"), [])


class BuildCuesTest(unittest.TestCase):
    """Timeline construction: gaps, prefixes, splitting, ordering."""

    def test_explicit_duration_beats_estimate(self) -> None:
        cues = sb.build_cues(sb.parse_script("[5] 你好世界你好世界"), gap=0.0)
        self.assertAlmostEqual(cues[0].end - cues[0].start, 5.0)

    def test_timeline_strictly_increasing_with_gap(self) -> None:
        cues = sb.build_cues(sb.parse_script("第一句台词\n第二句台词\n第三句台词"), gap=0.2)
        self.assertEqual(cues[0].start, 0.0)
        for previous, current in zip(cues, cues[1:]):
            self.assertGreater(current.start, previous.end)
            self.assertAlmostEqual(current.start - previous.end, 0.2, places=6)
            self.assertGreater(current.end, current.start)

    def test_last_cue_end_time_correct(self) -> None:
        # [2] + gap 0.5 + [3] => last end = 2 + 0.5 + 3 = 5.5
        cues = sb.build_cues(sb.parse_script("[2] one\n[3] two"), gap=0.5)
        self.assertAlmostEqual(cues[-1].end, 5.5)
        self.assertAlmostEqual(cues[-1].start, 2.5)

    def test_zero_gap_allowed(self) -> None:
        cues = sb.build_cues(sb.parse_script("[1] a\n[1] b"), gap=0.0)
        self.assertAlmostEqual(cues[1].start, cues[0].end)

    def test_negative_gap_rejected(self) -> None:
        with self.assertRaises(ValueError):
            sb.build_cues(sb.parse_script("hello"), gap=-0.1)

    def test_empty_lines_rejected(self) -> None:
        with self.assertRaises(ValueError):
            sb.build_cues([])

    def test_long_line_split_respects_limit_and_keeps_text(self) -> None:
        long_line = "这款产品真的解决了我每天早上赶时间的烦恼，用起来非常方便，而且价格也很实惠，强烈推荐给大家试试看"
        cues = sb.build_cues(sb.parse_script(long_line), max_chars=20)
        self.assertGreater(len(cues), 1)
        for cue in cues:
            self.assertLessEqual(len(cue.text), 20, cue.text)
        joined = "".join(cue.text for cue in cues)
        self.assertEqual(joined.replace(" ", ""), long_line.replace(" ", ""))

    def test_split_english_keeps_words(self) -> None:
        text = "This product solved my morning routine problem and I use it every single day now"
        chunks = sb.split_text(text, 30)
        for chunk in chunks:
            self.assertLessEqual(len(chunk), 30)
        self.assertEqual(" ".join(chunks).split(), text.split())

    def test_split_duration_shared_proportionally(self) -> None:
        cues = sb.build_cues(sb.parse_script("[10] " + "好" * 60), gap=0.0, max_chars=20)
        total = sum(cue.end - cue.start for cue in cues)
        self.assertAlmostEqual(total, 10.0, places=5)

    def test_short_line_not_split(self) -> None:
        self.assertEqual(sb.split_text("short line", 42), ["short line"])

    def test_invalid_max_chars_rejected(self) -> None:
        with self.assertRaises(ValueError):
            sb.split_text("hello", 0)


class SrtFormatTest(unittest.TestCase):
    """Rendered SRT must be strictly well-formed."""

    def test_timestamp_formatting(self) -> None:
        self.assertEqual(sb.format_timestamp(0), "00:00:00,000")
        self.assertEqual(sb.format_timestamp(65.25), "00:01:05,250")
        self.assertEqual(sb.format_timestamp(3661.5), "01:01:01,500")
        with self.assertRaises(ValueError):
            sb.format_timestamp(-1)

    def test_full_document_format(self) -> None:
        cues = sb.build_cues(sb.parse_script("[2] First line\nSecond line here\n[1.5] Third"))
        srt = sb.render_srt(cues)
        parsed = parse_srt(srt)
        self.assertEqual([p[0] for p in parsed], [1, 2, 3])
        self.assertEqual(parsed[0][3], "First line")
        self.assertAlmostEqual(parsed[0][1], 0.0)
        self.assertAlmostEqual(parsed[0][2], 2.0)
        for _, start, end, _ in parsed:
            self.assertGreater(end, start)
        for previous, current in zip(parsed, parsed[1:]):
            self.assertGreater(current[1], previous[2])

    def test_every_timing_line_matches_regex(self) -> None:
        script = "\n".join(f"这是第{i}句台词内容" for i in range(1, 15))
        srt = sb.render_srt(sb.build_cues(sb.parse_script(script)))
        timing_lines = [line for line in srt.splitlines() if "-->" in line]
        self.assertEqual(len(timing_lines), 14)
        for line in timing_lines:
            self.assertRegex(line, TIMING_RE)


class CliTest(unittest.TestCase):
    """End-to-end CLI behaviour including failure modes."""

    def run_cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(REPO_ROOT / "srt_builder.py"), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_cli_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "script.txt"
            out = Path(tmp) / "out.srt"
            script.write_text("[2] 你好世界\nThis is a test line\n", encoding="utf-8")
            result = self.run_cli(str(script), "-o", str(out))
            self.assertEqual(result.returncode, 0, result.stderr)
            parsed = parse_srt(out.read_text(encoding="utf-8"))
            self.assertEqual(len(parsed), 2)
            self.assertEqual(parsed[0][3], "你好世界")
            self.assertAlmostEqual(parsed[0][2], 2.0)

    def test_cli_stdout_when_no_output_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "script.txt"
            script.write_text("Hello world\n", encoding="utf-8")
            result = self.run_cli(str(script))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("00:00:00,000 -->", result.stdout)

    def test_cli_missing_file_exit_nonzero(self) -> None:
        result = self.run_cli("/nonexistent/script.txt", "-o", "/tmp/out.srt")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not found", result.stderr)

    def test_cli_empty_script_exit_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "empty.txt"
            script.write_text("\n# nothing spoken\n", encoding="utf-8")
            result = self.run_cli(str(script), "-o", str(Path(tmp) / "o.srt"))
            self.assertNotEqual(result.returncode, 0)

    def test_cli_invalid_gap_exit_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "script.txt"
            script.write_text("Hello\n", encoding="utf-8")
            result = self.run_cli(str(script), "--gap", "-1")
            self.assertNotEqual(result.returncode, 0)

    def test_cli_help_works(self) -> None:
        result = self.run_cli("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("SRT subtitle", result.stdout)
        self.assertIn("--max-chars", result.stdout)

    def test_shipped_example_is_valid(self) -> None:
        """examples/sample_output.srt must parse and match its script."""
        script_text = (REPO_ROOT / "examples" / "sample_script.txt").read_text(encoding="utf-8")
        srt_text = (REPO_ROOT / "examples" / "sample_output.srt").read_text(encoding="utf-8")
        parsed = parse_srt(srt_text)
        lines = sb.parse_script(script_text)
        self.assertGreaterEqual(len(parsed), len(lines))
        self.assertAlmostEqual(parsed[0][1], 0.0)


if __name__ == "__main__":
    unittest.main()
