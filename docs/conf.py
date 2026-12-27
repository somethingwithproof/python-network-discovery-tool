# SPDX-FileCopyrightText: 2026 Thomas Vincent <thomasvincent@gmail.com>
# SPDX-License-Identifier: MIT

"""Sphinx configuration for the documentation site."""

project = "hostcensus"
author = "Thomas Vincent"
copyright = "2016-2026, Thomas Vincent"

extensions = ["myst_parser"]
exclude_patterns = ["_build", "i18n", "release-process.md"]
myst_heading_anchors = 3

html_baseurl = "https://somethingwithproof.github.io/python-network-discovery-tool/"
html_theme = "furo"
html_title = "hostcensus"
html_theme_options = {
    "source_repository": "https://github.com/somethingwithproof/python-network-discovery-tool/",
    "source_branch": "main",
    "source_directory": "docs/",
}
