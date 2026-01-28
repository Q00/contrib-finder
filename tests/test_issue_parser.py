"""Tests for issue parser."""

import pytest

from contrib_finder.issue_parser import extract_keywords_from_issue
from contrib_finder.models import GitHubIssue


class TestExtractKeywordsFromIssue:
    """Tests for keyword extraction from issues."""

    def test_extract_function_names(self):
        issue = GitHubIssue(
            number=1,
            title="Bug in process_data function",
            body="The `process_data` function is not working correctly.",
            labels=[],
            url="https://example.com/1",
        )
        keywords = extract_keywords_from_issue(issue)
        assert "process_data" in keywords

    def test_extract_file_names(self):
        issue = GitHubIssue(
            number=1,
            title="Error in parser.py",
            body="There's an issue in `utils.py` when parsing data.",
            labels=[],
            url="https://example.com/1",
        )
        keywords = extract_keywords_from_issue(issue)
        assert "parser" in keywords or "utils" in keywords

    def test_extract_class_names(self):
        issue = GitHubIssue(
            number=1,
            title="DataProcessor class bug",
            body="class DataProcessor has issues",
            labels=[],
            url="https://example.com/1",
        )
        keywords = extract_keywords_from_issue(issue)
        # Should find identifier-like words
        assert "dataprocessor" in [k.lower() for k in keywords]

    def test_filters_common_words(self):
        issue = GitHubIssue(
            number=1,
            title="This is what should work when we have this",
            body="When this happens and what we have is broken",
            labels=[],
            url="https://example.com/1",
        )
        keywords = extract_keywords_from_issue(issue)
        # Common words should be filtered
        assert "this" not in keywords
        assert "what" not in keywords
        assert "when" not in keywords
        assert "have" not in keywords

    def test_limits_keywords(self):
        issue = GitHubIssue(
            number=1,
            title="Many keywords here",
            body=" ".join([f"keyword{i}" for i in range(100)]),
            labels=[],
            url="https://example.com/1",
        )
        keywords = extract_keywords_from_issue(issue)
        # Should limit to 20 keywords
        assert len(keywords) <= 20
