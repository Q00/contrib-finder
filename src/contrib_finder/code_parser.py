"""Tiered code parsing for efficient analysis.

Tier 1: File-level parsing (fast) - identify files, languages, basic structure
Tier 2: Symbol-level parsing (detailed) - extract functions, classes, dependencies
"""

import ast
import os
import re
from pathlib import Path
from typing import Iterator, Optional

from .models import CodeLocation, FileInfo, FunctionInfo


# Language detection by extension
LANGUAGE_MAP = {
    ".py": "python",
    ".js": "javascript",
    ".ts": "typescript",
    ".jsx": "javascript",
    ".tsx": "typescript",
    ".java": "java",
    ".go": "go",
    ".rs": "rust",
    ".rb": "ruby",
    ".cpp": "cpp",
    ".c": "c",
    ".h": "c",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".php": "php",
    ".swift": "swift",
    ".kt": "kotlin",
    ".scala": "scala",
}

# Directories to skip
SKIP_DIRS = {
    ".git",
    ".svn",
    ".hg",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "env",
    ".env",
    "build",
    "dist",
    ".tox",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "vendor",
    ".idea",
    ".vscode",
    "target",  # Rust/Java
    "bin",
    "obj",  # C#
}


class TieredCodeParser:
    """Tiered code parser for efficient codebase analysis."""

    def __init__(self, repo_path: str, max_file_size: int = 1024 * 1024):
        """Initialize parser with repository path.

        Args:
            repo_path: Path to the repository root
            max_file_size: Maximum file size to parse (default 1MB)
        """
        self.repo_path = Path(repo_path).resolve()
        self.max_file_size = max_file_size
        self._file_cache: dict[str, FileInfo] = {}
        self._function_cache: dict[str, list[FunctionInfo]] = {}

    def tier1_scan(self) -> Iterator[FileInfo]:
        """Tier 1: Fast file-level scan.

        Yields FileInfo for each source file in the repository.
        This is fast because it only reads file metadata and counts lines.
        """
        for root, dirs, files in os.walk(self.repo_path):
            # Filter out directories we should skip
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]

            for filename in files:
                file_path = Path(root) / filename
                ext = file_path.suffix.lower()

                if ext not in LANGUAGE_MAP:
                    continue

                try:
                    stat = file_path.stat()
                    if stat.st_size > self.max_file_size:
                        continue

                    # Quick line count
                    line_count = 0
                    try:
                        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                            line_count = sum(1 for _ in f)
                    except (IOError, OSError):
                        continue

                    rel_path = str(file_path.relative_to(self.repo_path))
                    file_info = FileInfo(
                        path=rel_path,
                        language=LANGUAGE_MAP[ext],
                        line_count=line_count,
                        size_bytes=stat.st_size,
                    )

                    self._file_cache[rel_path] = file_info
                    yield file_info

                except (IOError, OSError):
                    continue

    def tier2_parse_python(self, file_path: str) -> list[FunctionInfo]:
        """Tier 2: Deep parse a Python file to extract functions.

        Args:
            file_path: Relative path to the Python file

        Returns:
            List of FunctionInfo objects for all functions/methods in the file
        """
        if file_path in self._function_cache:
            return self._function_cache[file_path]

        full_path = self.repo_path / file_path
        functions: list[FunctionInfo] = []

        try:
            with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                source = f.read()

            tree = ast.parse(source, filename=file_path)
            functions = self._extract_functions_from_ast(tree, file_path, source)
            self._function_cache[file_path] = functions

        except (SyntaxError, ValueError, IOError):
            pass

        return functions

    def _extract_functions_from_ast(
        self, tree: ast.AST, file_path: str, source: str
    ) -> list[FunctionInfo]:
        """Extract function information from AST."""
        functions: list[FunctionInfo] = []
        source_lines = source.split("\n")

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # Get parameters
                params = []
                for arg in node.args.args:
                    params.append(arg.arg)

                # Check for docstring
                has_docstring = (
                    node.body
                    and isinstance(node.body[0], ast.Expr)
                    and isinstance(node.body[0].value, ast.Constant)
                    and isinstance(node.body[0].value.value, str)
                )

                # Check for type hints
                has_type_hints = (
                    node.returns is not None
                    or any(arg.annotation is not None for arg in node.args.args)
                )

                # Calculate cyclomatic complexity
                complexity = self._calculate_complexity(node)

                # Check for error handling (try/except)
                has_error_handling = any(
                    isinstance(child, ast.Try) for child in ast.walk(node)
                )

                # Get end line
                end_line = node.end_lineno if hasattr(node, "end_lineno") else node.lineno

                func_info = FunctionInfo(
                    name=node.name,
                    file_path=file_path,
                    line_start=node.lineno,
                    line_end=end_line or node.lineno,
                    parameters=params,
                    has_docstring=has_docstring,
                    has_type_hints=has_type_hints,
                    complexity=complexity,
                    has_error_handling=has_error_handling,
                )
                functions.append(func_info)

        return functions

    def _calculate_complexity(self, node: ast.AST) -> int:
        """Calculate cyclomatic complexity of a function."""
        complexity = 1  # Base complexity

        for child in ast.walk(node):
            # Decision points add to complexity
            if isinstance(child, (ast.If, ast.While, ast.For, ast.AsyncFor)):
                complexity += 1
            elif isinstance(child, ast.ExceptHandler):
                complexity += 1
            elif isinstance(child, ast.BoolOp):
                # and/or add complexity
                complexity += len(child.values) - 1
            elif isinstance(child, ast.comprehension):
                complexity += 1
                if child.ifs:
                    complexity += len(child.ifs)

        return complexity

    def find_todo_comments(self, file_path: str) -> list[CodeLocation]:
        """Find TODO/FIXME/XXX/HACK comments in a file."""
        full_path = self.repo_path / file_path
        locations: list[CodeLocation] = []

        todo_pattern = re.compile(
            r"#\s*(TODO|FIXME|XXX|HACK|BUG|OPTIMIZE)\s*:?\s*(.+)",
            re.IGNORECASE,
        )

        try:
            with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                for line_num, line in enumerate(f, 1):
                    match = todo_pattern.search(line)
                    if match:
                        locations.append(
                            CodeLocation(
                                file_path=file_path,
                                line_start=line_num,
                            )
                        )
        except (IOError, OSError):
            pass

        return locations

    def get_test_files(self) -> list[str]:
        """Get list of test files in the repository."""
        test_files = []
        for path, file_info in self._file_cache.items():
            if file_info.is_test_file:
                test_files.append(path)
        return test_files

    def find_tested_functions(self, test_files: list[str]) -> set[str]:
        """Find function names that appear to be tested.

        This is a heuristic approach - looks for function names in test files.
        """
        tested_functions: set[str] = set()

        for test_file in test_files:
            full_path = self.repo_path / test_file
            try:
                with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                    # Look for test_ functions and what they test
                    # Also look for function calls
                    tested_functions.update(re.findall(r"\btest_(\w+)", content))
                    # Look for function/method calls
                    tested_functions.update(re.findall(r"\.(\w+)\(", content))
            except (IOError, OSError):
                pass

        return tested_functions


def detect_language(file_path: str) -> Optional[str]:
    """Detect programming language from file extension."""
    ext = Path(file_path).suffix.lower()
    return LANGUAGE_MAP.get(ext)
