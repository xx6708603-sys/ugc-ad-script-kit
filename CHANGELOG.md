# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-08

### Added

- 4 UGC ad script templates in `templates/` (product review,
  problem-solution, unboxing, comparison), each structured as
  Hook / Pain / Demo / Proof / CTA with fill-in lines, shooting notes,
  and compliance reminders.
- `srt_builder.py` subtitle timeline generator: `[seconds]` duration
  prefixes, Chinese/English speaking-speed estimation, configurable cue
  gap and max characters with punctuation-aware splitting.
- Worked example in `examples/` (script plus generated SRT, 29.9s).
- `GUIDE.md` covering template selection, subtitle generation, AI video
  consistency practices, and advertising compliance red lines.
- Unit tests covering mixed-language timing, splitting, SRT format
  validity, and CLI failure modes.
