<!--
SPDX-FileCopyrightText: 2016-2026 Thomas Vincent <thomasvincent@gmail.com>
SPDX-License-Identifier: MIT
-->

# Contributing to Network Discovery Tool

Contributions are welcome, and they are greatly appreciated! Every little bit helps, and credit will always be given.

You can contribute in many ways:

## Types of Contributions

### Report Bugs

Report bugs at https://github.com/somethingwithproof/python-network-discovery-tool/issues.

If you are reporting a bug, please include:

* Your operating system name and version.
* Any details about your local setup that might be helpful in troubleshooting.
* Detailed steps to reproduce the bug.

### Fix Bugs

Look through the GitHub issues for bugs. Anything tagged with "bug" is open to whoever wants to implement it.

### Implement Features

Look through the GitHub issues for features. Anything tagged with "feature" is open to whoever wants to implement it.

### Write Documentation

Network Discovery Tool could always use more documentation, whether as part of the official docs, in docstrings, or even on the web in blog posts, articles, and such.

### Submit Feedback

The best way to send feedback is to file an issue at https://github.com/somethingwithproof/python-network-discovery-tool/issues.

If you are proposing a feature:

* Explain in detail how it would work.
* Keep the scope as narrow as possible, to make it easier to implement.
* Remember that this is a volunteer-driven project, and that contributions are welcome!

## Get Started!

1. Fork the `python-network-discovery-tool` repo on GitHub and clone your fork.
2. Create the locked development environment (runtime plus the `dev` dependency group):
   ```bash
   uv sync --locked
   ```
3. Create a branch for your change:
   ```bash
   git checkout -b name-of-your-bugfix-or-feature
   ```
4. Before pushing, run the same checks as CI:
   ```bash
   uv run ruff check .
   uv run ruff format --check .
   uv run mypy
   uv run pytest --cov=hostcensus
   ```
5. Commit with `git commit -s`, push, and open a pull request.

The code lives in `src/hostcensus/`; tests live in `tests/`.

## Pull Request Guidelines

Before you submit a pull request, check that it meets these guidelines:

1. The pull request should include tests.
2. If the pull request adds functionality, the docs should be updated. Put your new functionality into a function with a docstring, and add the feature to the list in README.md.
3. The pull request should work for Python 3.12, 3.13, 3.14, and 3.15. Check the GitHub Actions workflow and make sure that the tests pass for all supported Python versions.

## Code of Conduct

Please note that the Network Discovery Tool project is released with a Contributor Code of Conduct. By participating in this project you agree to abide by its terms.

## Versioning and releases

Give every PR a [Conventional Commit](https://www.conventionalcommits.org/) title (`fix(scan): ...`, `feat: ...`, `feat!: ...`); the PR title check enforces it, and release-please builds the version and `CHANGES.md` from those titles, so do not edit `CHANGES.md` by hand (preparing a prerelease is the one exception). Mark incompatible changes to commands, options, exit codes or JSON documents with `!` and a `BREAKING CHANGE:` footer; compatible additions such as a new option or an optional JSON field are plain `feat:`. See [Versioning and releases](docs/releasing.md) for the compatibility and deprecation policy, the release PR, draft releases, and optional PyPI trusted publishing.

## Dependencies and GitHub Actions

See [Dependency maintenance](docs/dependency-maintenance.md) for update groups,
lockfiles, and auto-merge gates. Pin Actions to immutable commit SHAs, scope token
permissions to the job that needs them, and select runtime tools through mise.
The `Workflow lint` check runs actionlint on pull requests and main commits.

Use SPDX copyright, contributor, and license tags in file headers. Preserve
existing credits and add contributors supported by the file's history. Binary
fixtures and generated files use adjacent `.license` files. Run
`mise exec python@3.14 -- uv tool run --from 'reuse[charset-normalizer]==6.2.0' reuse lint`
to validate licensing; `Workflow lint` also validates REUSE compliance in CI.
See [AUTHORS.md](AUTHORS.md) for current attribution.
