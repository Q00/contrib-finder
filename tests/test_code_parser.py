"""Tests for code parser."""

import tempfile
import os
import pytest

from contrib_finder.code_parser import TieredCodeParser, detect_language


class TestDetectLanguage:
    """Tests for language detection."""

    def test_python(self):
        assert detect_language("example.py") == "python"

    def test_javascript(self):
        assert detect_language("example.js") == "javascript"

    def test_typescript(self):
        assert detect_language("example.ts") == "typescript"

    def test_unknown(self):
        assert detect_language("example.txt") is None


class TestTieredCodeParser:
    """Tests for TieredCodeParser."""

    def test_tier1_scan_empty_dir(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            parser = TieredCodeParser(tmpdir)
            files = list(parser.tier1_scan())
            assert len(files) == 0

    def test_tier1_scan_with_python_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a Python file
            py_file = os.path.join(tmpdir, "example.py")
            with open(py_file, "w") as f:
                f.write("def hello():\n    pass\n")

            parser = TieredCodeParser(tmpdir)
            files = list(parser.tier1_scan())

            assert len(files) == 1
            assert files[0].path == "example.py"
            assert files[0].language == "python"
            assert files[0].line_count == 2

    def test_tier1_scan_skips_pycache(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create __pycache__ directory with a file
            pycache_dir = os.path.join(tmpdir, "__pycache__")
            os.makedirs(pycache_dir)
            py_file = os.path.join(pycache_dir, "example.cpython-310.pyc")
            with open(py_file, "w") as f:
                f.write("compiled")

            parser = TieredCodeParser(tmpdir)
            files = list(parser.tier1_scan())

            assert len(files) == 0

    def test_tier2_parse_python_simple_function(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            py_file = os.path.join(tmpdir, "example.py")
            code = '''
def hello(name: str) -> str:
    """Say hello."""
    return f"Hello, {name}!"
'''
            with open(py_file, "w") as f:
                f.write(code)

            parser = TieredCodeParser(tmpdir)
            # Need to run tier1 first to populate cache
            list(parser.tier1_scan())

            functions = parser.tier2_parse_python("example.py")

            assert len(functions) == 1
            func = functions[0]
            assert func.name == "hello"
            assert func.has_docstring is True
            assert func.has_type_hints is True
            assert "name" in func.parameters

    def test_tier2_parse_python_no_docstring(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            py_file = os.path.join(tmpdir, "example.py")
            code = '''
def add(a, b):
    return a + b
'''
            with open(py_file, "w") as f:
                f.write(code)

            parser = TieredCodeParser(tmpdir)
            list(parser.tier1_scan())

            functions = parser.tier2_parse_python("example.py")

            assert len(functions) == 1
            func = functions[0]
            assert func.name == "add"
            assert func.has_docstring is False
            assert func.has_type_hints is False

    def test_tier2_parse_python_with_error_handling(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            py_file = os.path.join(tmpdir, "example.py")
            code = '''
def safe_divide(a, b):
    try:
        return a / b
    except ZeroDivisionError:
        return None
'''
            with open(py_file, "w") as f:
                f.write(code)

            parser = TieredCodeParser(tmpdir)
            list(parser.tier1_scan())

            functions = parser.tier2_parse_python("example.py")

            assert len(functions) == 1
            func = functions[0]
            assert func.has_error_handling is True

    def test_find_todo_comments(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            py_file = os.path.join(tmpdir, "example.py")
            code = '''
def hello():
    # TODO: add greeting
    pass

# FIXME: this is broken
def broken():
    pass
'''
            with open(py_file, "w") as f:
                f.write(code)

            parser = TieredCodeParser(tmpdir)
            list(parser.tier1_scan())

            todos = parser.find_todo_comments("example.py")

            assert len(todos) == 2
            # First TODO should be on line 3
            assert todos[0].line_start == 3
            # FIXME should be on line 6
            assert todos[1].line_start == 6
