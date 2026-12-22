### Changed

- This repository records each change as a file in `changelog.d/` instead of editing
  `## [Unreleased]` in `CHANGELOG.md`. `pyproject.toml` carries the `[tool.scriv]` settings from
  `templates/scriv.toml`, so `uvx scriv create` writes Markdown fragments.
