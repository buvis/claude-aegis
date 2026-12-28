# Coding Style

Three hooks enforce sections of this rule file: `block_suppression_markers.py` (Warnings), `protect_config.py` (Linter Configs) and `block_invisible_unicode.py` (Invisible Unicode).

## Warnings section

NEVER silence warnings with suppression markers. Fix the root cause.

The hook blocks any Edit/Write/MultiEdit on a code file that newly adds a suppression marker, or widens one to cover more codes. It recognises common forms across Rust, Python (lint, type-checker, and security suppressions), JavaScript, TypeScript, CSS (Biome and ESLint comments), Java, Kotlin, Go, and C/C++. The canonical, version-tracked list of detected patterns lives in `hooks/block_suppression_markers.py` (see `SUPPRESSION_PATTERNS`). Add new languages there, not here.

A throwaway file below a `docs/dev/tmp/` or `scratchpad/` folder is not checked. Before you copy such a file into the code base, remove its markers: the hook does not see a copy.

If you discover pre-existing suppression markers, surface them and push for action. Do not extend them silently.

## Linter Configs section

Editing linter or formatter config files to weaken rules is denied. Fix the source code instead.

The hook blocks Edit/Write/MultiEdit on a fixed list of well-known linter and formatter config filenames covering ESLint, Prettier, Biome, Ruff, Stylelint, Markdownlint, Clippy, SwiftLint, ShellCheck, flake8, mypy, golangci-lint, pylint, pyright, and oxlint. The canonical list lives in `hooks/protect_config.py` (see `PROTECTED_BASENAMES`).

`pyproject.toml`, `setup.cfg`, `tox.ini`, `tsconfig.json`, and `package.json` are not protected, because they hold other settings too.

A Ruff config file that only pins `target-version` is allowed. A new Ruff config file below a `pyproject.toml` with a `[tool.ruff]` section is denied even then, because it replaces that section.

To intentionally change linter policy, do so outside an agent session. The block is here to prevent the model from quietly relaxing rules to make warnings go away.

## Invisible Unicode section

Do not write invisible or format code points in content.

A reviewer cannot see them. They can hide instructions or reorder code.

Exceptions: U+200D, variation selectors, and a leading byte order mark in a `Write`.

The list of blocked code points is `BLOCKED_RANGES` in `hooks/block_invisible_unicode.py`.
