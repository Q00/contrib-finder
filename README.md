# Contrib-Finder

Find beginner-friendly contribution opportunities in open source codebases.

## Features

- **Tiered Code Parsing**: Fast file-level scan followed by symbol-level parsing for relevant files
- **GitHub Issue Integration**: Fetches and analyzes "good first issue" labeled issues
- **Issue-to-Code Mapping**: Maps issues to relevant code locations
- **Proactive Detection**: Finds untested functions, missing docstrings, error handling gaps
- **Complexity Assessment**: Rates opportunities by difficulty (trivial, easy, medium, hard)
- **Offline Support**: Works with cloned repositories without network access

## Installation

```bash
pip install contrib-finder
```

## Usage

```bash
# Analyze current directory
contrib-finder analyze

# Analyze specific repository
contrib-finder analyze /path/to/repo

# Show only easy opportunities
contrib-finder analyze --complexity easy

# Filter by type
contrib-finder analyze --type good_first_issue

# Offline mode (skip GitHub API)
contrib-finder analyze --offline

# JSON output
contrib-finder analyze --json

# Quick summary
contrib-finder summary /path/to/repo

# List good first issues
contrib-finder issues /path/to/repo
```

## How It Works

1. **Tier 1 Scan**: Fast file-level analysis to identify source files, languages, and basic structure
2. **GitHub Issues**: Fetches issues labeled "good first issue", "beginner", etc.
3. **Tier 2 Parse**: Deep parsing of relevant files to extract functions and identify opportunities
4. **Mapping**: Maps issues to code locations using keywords and file references
5. **Scoring**: Ranks opportunities by confidence and complexity

## License

MIT
