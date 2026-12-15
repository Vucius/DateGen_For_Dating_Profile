# Licensing scope

This repository is **dual-licensed**. Which licence applies depends on the kind of file:

| Content | Licence | Text |
| :--- | :--- | :--- |
| Source code: `scripts/`, `tests/`, `.github/`, `schema/`, `requirements.txt` | **MIT** (`SPDX-License-Identifier: MIT`) | [LICENSE](LICENSE) |
| Generated datasets (`releases/*/data/`, any output of `generate_profiles.py`) | **CC BY-NC-SA 4.0** | [LICENSE-DATA](LICENSE-DATA) |
| Dictionaries and documentation written for this project: `dicts/`, `docs/`, `README.md`, `range_references/*.md`, `range_references/calibration_targets.json`, `range_references/Archive/*.md` (the project's own digests) | **CC BY-NC-SA 4.0** | [LICENSE-DATA](LICENSE-DATA) |
| Third-party originals in `range_references/Archive/` (`*.pdf`, `*.mhtml`: 信息消费白皮书, 心理健康蓝皮书, 吸烟率/饮酒人群网页快照) | **Not covered by either licence.** Copyright stays with the original publishers; included for provenance only | — |

Notes
* The MIT licence covers the *software* only. Datasets produced by running the software are licensed separately
  (CC BY-NC-SA 4.0); the software licence does not relicense them and vice-versa.
* CC BY-NC-SA 4.0 is **non-commercial**. If you want unrestricted academic *and* commercial reuse, switch the data
  to CC BY 4.0 (or CC0) — see `TODO.md`.
* The statistics inside the digests are facts reported by official bodies; the original publications remain the
  authoritative sources (see `range_references/SOURCES.md`).
