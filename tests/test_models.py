"""Tests for data models."""

import pytest

from contrib_finder.models import (
    CodeLocation,
    Complexity,
    ContributionOpportunity,
    FileInfo,
    FunctionInfo,
    GitHubIssue,
    OpportunityType,
)


class TestCodeLocation:
    """Tests for CodeLocation."""

    def test_str_simple(self):
        loc = CodeLocation(file_path="test.py", line_start=10)
        assert str(loc) == "test.py:10"

    def test_str_with_range(self):
        loc = CodeLocation(file_path="test.py", line_start=10, line_end=20)
        assert str(loc) == "test.py:10-20"


class TestGitHubIssue:
    """Tests for GitHubIssue."""

    def test_is_good_first_issue_true(self):
        issue = GitHubIssue(
            number=1,
            title="Test",
            body="Description",
            labels=["bug", "good first issue"],
            url="https://github.com/test/test/issues/1",
        )
        assert issue.is_good_first_issue is True

    def test_is_good_first_issue_false(self):
        issue = GitHubIssue(
            number=1,
            title="Test",
            body="Description",
            labels=["bug", "critical"],
            url="https://github.com/test/test/issues/1",
        )
        assert issue.is_good_first_issue is False

    def test_is_good_first_issue_case_insensitive(self):
        issue = GitHubIssue(
            number=1,
            title="Test",
            body="Description",
            labels=["Good First Issue"],
            url="https://github.com/test/test/issues/1",
        )
        assert issue.is_good_first_issue is True

    def test_is_good_first_issue_beginner_friendly(self):
        issue = GitHubIssue(
            number=1,
            title="Test",
            body="Description",
            labels=["Beginner-Friendly"],
            url="https://github.com/test/test/issues/1",
        )
        assert issue.is_good_first_issue is True


class TestFileInfo:
    """Tests for FileInfo."""

    def test_is_test_file_true(self):
        test_paths = [
            "test_example.py",
            "example_test.py",
            "tests/test_example.py",
            "src/test/example.py",  # /test/ in path
        ]
        for path in test_paths:
            file_info = FileInfo(
                path=path,
                language="python",
                line_count=100,
                size_bytes=1000,
            )
            assert file_info.is_test_file is True, f"Expected {path} to be a test file"

    def test_is_test_file_false(self):
        file_info = FileInfo(
            path="src/example.py",
            language="python",
            line_count=100,
            size_bytes=1000,
        )
        assert file_info.is_test_file is False


class TestFunctionInfo:
    """Tests for FunctionInfo."""

    def test_to_location(self):
        func = FunctionInfo(
            name="test_func",
            file_path="example.py",
            line_start=10,
            line_end=20,
        )
        loc = func.to_location()
        assert loc.file_path == "example.py"
        assert loc.line_start == 10
        assert loc.line_end == 20
        assert loc.function_name == "test_func"


class TestContributionOpportunity:
    """Tests for ContributionOpportunity."""

    def test_str_representation(self):
        opp = ContributionOpportunity(
            opportunity_type=OpportunityType.GOOD_FIRST_ISSUE,
            title="Fix bug",
            description="Description",
            complexity=Complexity.EASY,
        )
        result = str(opp)
        assert "Fix bug" in result
        assert "easy" in result
