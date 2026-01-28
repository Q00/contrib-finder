"""Find contribution opportunities in codebases."""

import re
from pathlib import Path
from typing import Optional

from .code_parser import TieredCodeParser
from .issue_parser import GitHubIssueFetcher, extract_keywords_from_issue
from .models import (
    AnalysisResult,
    CodeLocation,
    Complexity,
    ContributionOpportunity,
    GitHubIssue,
    OpportunityType,
)


class OpportunityFinder:
    """Find beginner-friendly contribution opportunities."""

    def __init__(self, repo_path: str, use_github_api: bool = True):
        """Initialize opportunity finder.

        Args:
            repo_path: Path to the repository
            use_github_api: Whether to use GitHub API for issue fetching
        """
        self.repo_path = Path(repo_path).resolve()
        self.parser = TieredCodeParser(str(self.repo_path))
        self.issue_fetcher = GitHubIssueFetcher(str(self.repo_path), use_github_api)

    def analyze(self, max_deep_parse_files: int = 100) -> AnalysisResult:
        """Analyze repository for contribution opportunities.

        Args:
            max_deep_parse_files: Maximum number of files to do tier 2 parsing on

        Returns:
            AnalysisResult with all found opportunities
        """
        import time
        start_time = time.time()

        opportunities: list[ContributionOpportunity] = []
        total_lines = 0
        total_files = 0

        # Tier 1: Fast file scan
        python_files = []
        for file_info in self.parser.tier1_scan():
            total_files += 1
            total_lines += file_info.line_count

            if file_info.language == "python" and not file_info.is_test_file:
                python_files.append(file_info.path)

        # Get test files for coverage analysis
        test_files = self.parser.get_test_files()
        tested_functions = self.parser.find_tested_functions(test_files)

        # Fetch GitHub issues
        issues_opportunities = self._analyze_issues()
        opportunities.extend(issues_opportunities)

        # Tier 2: Deep parse relevant files
        files_to_deep_parse = self._prioritize_files_for_parsing(
            python_files, issues_opportunities, max_deep_parse_files
        )

        files_deep_parsed = 0
        for file_path in files_to_deep_parse:
            files_deep_parsed += 1
            file_opportunities = self._analyze_file(file_path, tested_functions)
            opportunities.extend(file_opportunities)

        # Find TODO comments in all Python files
        for file_path in python_files[:max_deep_parse_files]:
            todo_locations = self.parser.find_todo_comments(file_path)
            for loc in todo_locations:
                opportunities.append(
                    ContributionOpportunity(
                        opportunity_type=OpportunityType.TODO_COMMENT,
                        title=f"TODO comment in {Path(file_path).name}",
                        description=f"Address TODO/FIXME comment at {loc}",
                        complexity=Complexity.EASY,
                        locations=[loc],
                        confidence_score=0.6,
                    )
                )

        elapsed = time.time() - start_time

        return AnalysisResult(
            repo_path=str(self.repo_path),
            total_files=total_files,
            total_lines=total_lines,
            analysis_time_seconds=elapsed,
            opportunities=opportunities,
            issues_analyzed=len(issues_opportunities),
            files_deep_parsed=files_deep_parsed,
        )

    def _analyze_issues(self) -> list[ContributionOpportunity]:
        """Analyze GitHub issues for opportunities."""
        opportunities: list[ContributionOpportunity] = []

        # Fetch good first issues
        good_first_labels = ["good first issue", "good-first-issue", "beginner", "beginner-friendly"]
        issues = self.issue_fetcher.fetch_issues(labels=good_first_labels, limit=50)

        # Also fetch bugs and help wanted
        all_issues = self.issue_fetcher.fetch_issues(limit=100)

        # Process good first issues with high priority
        for issue in issues:
            keywords = extract_keywords_from_issue(issue)
            complexity = self._assess_issue_complexity(issue)
            locations = self._map_issue_to_code(issue, keywords)

            opportunity = ContributionOpportunity(
                opportunity_type=OpportunityType.GOOD_FIRST_ISSUE,
                title=f"#{issue.number}: {issue.title}",
                description=issue.body[:500] if issue.body else "No description",
                complexity=complexity,
                locations=locations,
                related_issue=issue,
                keywords=keywords,
                confidence_score=0.9,  # High confidence for labeled issues
            )
            opportunities.append(opportunity)

        # Process other issues that might be good for beginners
        for issue in all_issues:
            if issue.is_good_first_issue:
                continue  # Already processed

            # Check if it's a bug with low complexity
            is_bug = any("bug" in l.lower() for l in issue.labels)
            if is_bug:
                complexity = self._assess_issue_complexity(issue)
                if complexity in (Complexity.TRIVIAL, Complexity.EASY):
                    keywords = extract_keywords_from_issue(issue)
                    locations = self._map_issue_to_code(issue, keywords)

                    opportunity = ContributionOpportunity(
                        opportunity_type=OpportunityType.BUG_FIX,
                        title=f"#{issue.number}: {issue.title}",
                        description=issue.body[:500] if issue.body else "No description",
                        complexity=complexity,
                        locations=locations,
                        related_issue=issue,
                        keywords=keywords,
                        confidence_score=0.7,
                    )
                    opportunities.append(opportunity)

        return opportunities

    def _assess_issue_complexity(self, issue: GitHubIssue) -> Complexity:
        """Assess complexity of an issue based on heuristics."""
        text = f"{issue.title} {issue.body}".lower()

        # Simple heuristics
        complexity_indicators = {
            Complexity.TRIVIAL: [
                "typo", "spelling", "grammar", "rename", "remove unused",
                "add comment", "update readme", "documentation",
            ],
            Complexity.EASY: [
                "add test", "fix test", "simple fix", "small change",
                "update", "minor", "tweak",
            ],
            Complexity.HARD: [
                "redesign", "rewrite", "major", "architecture", "breaking",
                "performance", "optimize", "security", "concurrency",
            ],
        }

        for complexity, indicators in complexity_indicators.items():
            if any(ind in text for ind in indicators):
                return complexity

        # Default based on body length
        if issue.body and len(issue.body) > 1000:
            return Complexity.MEDIUM
        elif issue.body and len(issue.body) > 500:
            return Complexity.EASY
        else:
            return Complexity.TRIVIAL

    def _map_issue_to_code(
        self, issue: GitHubIssue, keywords: list[str]
    ) -> list[CodeLocation]:
        """Map an issue to relevant code locations."""
        locations: list[CodeLocation] = []
        text = f"{issue.title} {issue.body}".lower()

        # Look for explicit file references
        file_patterns = [
            r"([a-zA-Z_][a-zA-Z0-9_/]*\.py)",
            r"([a-zA-Z_][a-zA-Z0-9_/]*\.js)",
            r"([a-zA-Z_][a-zA-Z0-9_/]*\.ts)",
            r"`([^`]+\.[a-z]+)`",
        ]

        mentioned_files = set()
        for pattern in file_patterns:
            matches = re.findall(pattern, text)
            mentioned_files.update(matches)

        # Search for mentioned files in the repository
        for mentioned_file in mentioned_files:
            for cached_path in self.parser._file_cache:
                if mentioned_file in cached_path or cached_path.endswith(mentioned_file):
                    locations.append(CodeLocation(file_path=cached_path, line_start=1))

        # Search for keywords in source files
        if keywords and not locations:
            for file_path, file_info in self.parser._file_cache.items():
                if file_info.is_test_file:
                    continue

                # Quick check: does filename contain any keyword?
                file_lower = file_path.lower()
                if any(kw in file_lower for kw in keywords[:5]):
                    locations.append(CodeLocation(file_path=file_path, line_start=1))
                    if len(locations) >= 5:
                        break

        return locations[:5]  # Limit to 5 locations

    def _prioritize_files_for_parsing(
        self,
        python_files: list[str],
        issues_opportunities: list[ContributionOpportunity],
        max_files: int,
    ) -> list[str]:
        """Prioritize which files to deep parse."""
        # Files mentioned in issues get priority
        priority_files = set()
        for opp in issues_opportunities:
            for loc in opp.locations:
                priority_files.add(loc.file_path)

        # Then sort remaining files by size (smaller first for faster parsing)
        remaining = [f for f in python_files if f not in priority_files]
        remaining.sort(
            key=lambda f: self.parser._file_cache.get(f, None)
            and self.parser._file_cache[f].line_count
            or 0
        )

        result = list(priority_files)[:max_files // 2]
        result.extend(remaining[: max_files - len(result)])

        return result

    def _analyze_file(
        self, file_path: str, tested_functions: set[str]
    ) -> list[ContributionOpportunity]:
        """Analyze a single file for opportunities."""
        opportunities: list[ContributionOpportunity] = []

        functions = self.parser.tier2_parse_python(file_path)

        for func in functions:
            # Skip private functions and dunder methods
            if func.name.startswith("_") and not func.name.startswith("__init__"):
                continue

            # Check for untested functions
            is_tested = (
                func.name in tested_functions
                or func.name.lower() in tested_functions
            )

            if not is_tested and func.complexity <= 5:
                opportunities.append(
                    ContributionOpportunity(
                        opportunity_type=OpportunityType.UNTESTED_FUNCTION,
                        title=f"Add tests for {func.name}()",
                        description=f"Function '{func.name}' in {file_path} appears to lack test coverage. "
                        f"Complexity: {func.complexity}",
                        complexity=self._complexity_from_cyclomatic(func.complexity),
                        locations=[func.to_location()],
                        confidence_score=0.7 if func.complexity <= 3 else 0.5,
                    )
                )

            # Check for missing docstrings
            if not func.has_docstring and not func.name.startswith("_"):
                opportunities.append(
                    ContributionOpportunity(
                        opportunity_type=OpportunityType.MISSING_DOCSTRING,
                        title=f"Add docstring to {func.name}()",
                        description=f"Function '{func.name}' in {file_path} is missing a docstring.",
                        complexity=Complexity.TRIVIAL,
                        locations=[func.to_location()],
                        confidence_score=0.8,
                    )
                )

            # Check for missing error handling in complex functions
            if func.complexity > 3 and not func.has_error_handling:
                opportunities.append(
                    ContributionOpportunity(
                        opportunity_type=OpportunityType.MISSING_ERROR_HANDLING,
                        title=f"Add error handling to {func.name}()",
                        description=f"Function '{func.name}' has complexity {func.complexity} but no error handling.",
                        complexity=Complexity.EASY,
                        locations=[func.to_location()],
                        confidence_score=0.5,
                    )
                )

        return opportunities

    def _complexity_from_cyclomatic(self, cyclomatic: int) -> Complexity:
        """Convert cyclomatic complexity to our Complexity enum."""
        if cyclomatic <= 2:
            return Complexity.TRIVIAL
        elif cyclomatic <= 5:
            return Complexity.EASY
        elif cyclomatic <= 10:
            return Complexity.MEDIUM
        else:
            return Complexity.HARD
