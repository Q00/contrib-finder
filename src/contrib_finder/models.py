"""Data models for contribution opportunities."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class OpportunityType(Enum):
    """Type of contribution opportunity."""
    GOOD_FIRST_ISSUE = "good_first_issue"
    BUG_FIX = "bug_fix"
    UNTESTED_FUNCTION = "untested_function"
    MISSING_ERROR_HANDLING = "missing_error_handling"
    MISSING_DOCSTRING = "missing_docstring"
    TODO_COMMENT = "todo_comment"
    DEPRECATED_CODE = "deprecated_code"


class Complexity(Enum):
    """Complexity assessment for opportunities."""
    TRIVIAL = "trivial"      # < 30 min
    EASY = "easy"            # 30 min - 2 hours
    MEDIUM = "medium"        # 2-8 hours
    HARD = "hard"            # 8+ hours


@dataclass
class CodeLocation:
    """Location in source code."""
    file_path: str
    line_start: int
    line_end: Optional[int] = None
    function_name: Optional[str] = None
    class_name: Optional[str] = None

    def __str__(self) -> str:
        loc = f"{self.file_path}:{self.line_start}"
        if self.line_end and self.line_end != self.line_start:
            loc += f"-{self.line_end}"
        return loc


@dataclass
class GitHubIssue:
    """Represents a GitHub issue."""
    number: int
    title: str
    body: str
    labels: list[str]
    url: str
    state: str = "open"
    comments_count: int = 0
    created_at: Optional[str] = None

    @property
    def is_good_first_issue(self) -> bool:
        """Check if issue is labeled as good first issue."""
        good_first_labels = {
            "good first issue",
            "good-first-issue",
            "beginner",
            "beginner-friendly",
            "easy",
            "starter",
            "first-timers-only",
            "help wanted",
        }
        return any(label.lower() in good_first_labels for label in self.labels)


@dataclass
class ContributionOpportunity:
    """A contribution opportunity found in the codebase."""
    opportunity_type: OpportunityType
    title: str
    description: str
    complexity: Complexity
    locations: list[CodeLocation] = field(default_factory=list)
    related_issue: Optional[GitHubIssue] = None
    keywords: list[str] = field(default_factory=list)
    confidence_score: float = 0.0  # 0.0 to 1.0

    def __str__(self) -> str:
        type_emoji = {
            OpportunityType.GOOD_FIRST_ISSUE: "🎯",
            OpportunityType.BUG_FIX: "🐛",
            OpportunityType.UNTESTED_FUNCTION: "🧪",
            OpportunityType.MISSING_ERROR_HANDLING: "⚠️",
            OpportunityType.MISSING_DOCSTRING: "📝",
            OpportunityType.TODO_COMMENT: "📌",
            OpportunityType.DEPRECATED_CODE: "🗑️",
        }
        emoji = type_emoji.get(self.opportunity_type, "•")
        return f"{emoji} [{self.complexity.value}] {self.title}"


@dataclass
class FileInfo:
    """Information about a source file (tier 1 parsing)."""
    path: str
    language: str
    line_count: int
    size_bytes: int
    has_tests: bool = False
    imports: list[str] = field(default_factory=list)

    @property
    def is_test_file(self) -> bool:
        """Check if this is a test file."""
        return (
            "test_" in self.path.lower() or
            "_test." in self.path.lower() or
            "/tests/" in self.path or
            "/test/" in self.path
        )


@dataclass
class FunctionInfo:
    """Information about a function (tier 2 parsing)."""
    name: str
    file_path: str
    line_start: int
    line_end: int
    parameters: list[str] = field(default_factory=list)
    has_docstring: bool = False
    has_type_hints: bool = False
    complexity: int = 1  # Cyclomatic complexity
    has_error_handling: bool = False
    is_tested: bool = False

    def to_location(self) -> CodeLocation:
        """Convert to CodeLocation."""
        return CodeLocation(
            file_path=self.file_path,
            line_start=self.line_start,
            line_end=self.line_end,
            function_name=self.name,
        )


@dataclass
class AnalysisResult:
    """Result of analyzing a repository."""
    repo_path: str
    total_files: int
    total_lines: int
    analysis_time_seconds: float
    opportunities: list[ContributionOpportunity] = field(default_factory=list)
    issues_analyzed: int = 0
    files_deep_parsed: int = 0

    def get_top_opportunities(self, n: int = 10) -> list[ContributionOpportunity]:
        """Get top N opportunities sorted by confidence and complexity."""
        # Sort by confidence (desc) then complexity (asc)
        complexity_order = {
            Complexity.TRIVIAL: 0,
            Complexity.EASY: 1,
            Complexity.MEDIUM: 2,
            Complexity.HARD: 3,
        }
        return sorted(
            self.opportunities,
            key=lambda o: (-o.confidence_score, complexity_order[o.complexity]),
        )[:n]
