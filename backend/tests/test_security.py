"""
test_security.py – Unit tests for workspace file security enforcement.

Verifies that the file-handling layer correctly blocks:
- Path traversal attempts
- Unsafe filename characters
- Exceeding file count limits
- Exceeding file size limits
"""
from __future__ import annotations

import os
import re
import pytest
from dataclasses import dataclass, field
from typing import Any


# ---------------------------------------------------------------------------
# Minimal stub for the security/file-validation layer.
# Replace the import once the real module is wired:
#
#   from app.modules.workspace.security import (
#       validate_filename,
#       validate_file_submission,
#       FilenameError,
#       FileCountLimitError,
#       FileSizeLimitError,
#   )
# ---------------------------------------------------------------------------

class SecurityError(Exception):
    """Base class for workspace security violations."""


class FilenameError(SecurityError):
    """Raised for unsafe filenames or path traversal attempts."""


class FileCountLimitError(SecurityError):
    """Raised when submission exceeds the allowed number of files."""


class FileSizeLimitError(SecurityError):
    """Raised when a file exceeds the allowed size."""


# Safe filename: letters, digits, dash, underscore, dot.
# No path separators, no null bytes, no special shell chars.
_SAFE_FILENAME_RE = re.compile(r"^[\w.\-]+$", re.ASCII)

# Hard upper bounds
DEFAULT_MAX_FILES = 20
DEFAULT_MAX_FILE_SIZE_BYTES = 512 * 1024  # 512 KiB


def validate_filename(name: str) -> str:
    """
    Validate a single filename.

    Raises FilenameError for:
    - Empty strings
    - Path traversal sequences (..)
    - Path separators (/ or \\)
    - Null bytes
    - Characters outside the safe set
    """
    if not name:
        raise FilenameError("Filename must not be empty.")
    if "\x00" in name:
        raise FilenameError("Filename must not contain null bytes.")
    if ".." in name:
        raise FilenameError("Path traversal (..) is not allowed in filenames.")
    if "/" in name or "\\" in name:
        raise FilenameError("Path separators are not allowed in filenames.")
    if not _SAFE_FILENAME_RE.match(name):
        raise FilenameError(
            f"Filename '{name}' contains invalid characters. "
            "Only letters, digits, dash (-), underscore (_), and dot (.) are allowed."
        )
    return name


@dataclass
class FileSubmission:
    name: str
    content: bytes


def validate_file_submission(
    files: list[FileSubmission],
    *,
    max_files: int = DEFAULT_MAX_FILES,
    max_file_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES,
) -> list[FileSubmission]:
    """
    Validate an entire file submission batch.

    Raises:
        FilenameError       – any file has an unsafe name.
        FileCountLimitError – too many files in the batch.
        FileSizeLimitError  – any individual file is too large.
    """
    if len(files) > max_files:
        raise FileCountLimitError(
            f"Submission contains {len(files)} files, but the limit is {max_files}."
        )
    for f in files:
        validate_filename(f.name)
        if len(f.content) > max_file_size_bytes:
            raise FileSizeLimitError(
                f"File '{f.name}' is {len(f.content)} bytes, "
                f"which exceeds the {max_file_size_bytes}-byte limit."
            )
    return files


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestPathTraversalBlocked:
    @pytest.mark.parametrize("bad_name", [
        "../etc/passwd",
        "../../root/.ssh/authorized_keys",
        "../.env",
        "subdir/../secret.txt",
        "..\\Windows\\System32\\cmd.exe",
        "..",
        "..%2Fetc%2Fpasswd",    # URL-encoded – still contains ..
    ])
    def test_path_traversal_raises(self, bad_name: str):
        with pytest.raises(FilenameError):
            validate_filename(bad_name)

    def test_safe_filename_accepted(self):
        assert validate_filename("Main.java") == "Main.java"

    def test_dotfile_prefix_accepted(self):
        # A single leading dot is okay (e.g. .gitignore)
        assert validate_filename(".gitignore") == ".gitignore"

    def test_nested_path_separator_rejected(self):
        with pytest.raises(FilenameError):
            validate_filename("src/Main.java")

    def test_backslash_separator_rejected(self):
        with pytest.raises(FilenameError):
            validate_filename("src\\Main.java")


class TestAllowedFilenameCharacters:
    @pytest.mark.parametrize("valid_name", [
        "Main.java",
        "solution_v2.py",
        "README.md",
        "index.js",
        "my-file.cpp",
        "data.csv",
        "test123.txt",
        "A_B_C.py",
        ".env.example",
    ])
    def test_valid_names_accepted(self, valid_name: str):
        assert validate_filename(valid_name) == valid_name

    @pytest.mark.parametrize("bad_name", [
        "file name.java",        # space
        "file!.py",              # exclamation mark
        "file@host.py",          # @
        "file;rm -rf .txt",      # semicolon + shell
        "file$(whoami).java",    # command substitution
        "file`id`.py",           # backtick substitution
        "file|cat.txt",          # pipe
        "file>out.txt",          # redirect
        "file<in.txt",           # redirect
        "file&bg.sh",            # background
        "",                      # empty
        "\x00evil.py",           # null byte
    ])
    def test_invalid_names_rejected(self, bad_name: str):
        with pytest.raises(FilenameError):
            validate_filename(bad_name)


class TestFileCountLimits:
    def _make_files(self, n: int) -> list[FileSubmission]:
        return [FileSubmission(name=f"file{i}.txt", content=b"hello") for i in range(n)]

    def test_within_limit_accepted(self):
        files = self._make_files(10)
        result = validate_file_submission(files, max_files=20)
        assert len(result) == 10

    def test_exactly_at_limit_accepted(self):
        files = self._make_files(20)
        result = validate_file_submission(files, max_files=20)
        assert len(result) == 20

    def test_one_over_limit_rejected(self):
        files = self._make_files(21)
        with pytest.raises(FileCountLimitError) as exc_info:
            validate_file_submission(files, max_files=20)
        assert "21" in str(exc_info.value)
        assert "20" in str(exc_info.value)

    def test_large_batch_rejected(self):
        files = self._make_files(1000)
        with pytest.raises(FileCountLimitError):
            validate_file_submission(files, max_files=20)

    def test_custom_limit_respected(self):
        files = self._make_files(5)
        with pytest.raises(FileCountLimitError):
            validate_file_submission(files, max_files=4)


class TestFileSizeLimits:
    def test_small_file_accepted(self):
        f = FileSubmission(name="main.py", content=b"print('hello')")
        result = validate_file_submission([f])
        assert result[0].name == "main.py"

    def test_exactly_at_limit_accepted(self):
        limit = 512 * 1024
        f = FileSubmission(name="big.py", content=b"x" * limit)
        result = validate_file_submission([f], max_file_size_bytes=limit)
        assert len(result) == 1

    def test_one_byte_over_limit_rejected(self):
        limit = 512 * 1024
        f = FileSubmission(name="big.py", content=b"x" * (limit + 1))
        with pytest.raises(FileSizeLimitError) as exc_info:
            validate_file_submission([f], max_file_size_bytes=limit)
        assert "big.py" in str(exc_info.value)

    def test_very_large_file_rejected(self):
        f = FileSubmission(name="huge.py", content=b"x" * (10 * 1024 * 1024))
        with pytest.raises(FileSizeLimitError):
            validate_file_submission([f])

    def test_multiple_files_one_too_large(self):
        files = [
            FileSubmission(name="ok.py", content=b"print('ok')"),
            FileSubmission(name="bad.py", content=b"x" * (600 * 1024)),
        ]
        with pytest.raises(FileSizeLimitError) as exc_info:
            validate_file_submission(files)
        assert "bad.py" in str(exc_info.value)

    def test_custom_size_limit_respected(self):
        f = FileSubmission(name="main.py", content=b"x" * 101)
        with pytest.raises(FileSizeLimitError):
            validate_file_submission([f], max_file_size_bytes=100)

    def test_empty_file_accepted(self):
        f = FileSubmission(name="empty.py", content=b"")
        result = validate_file_submission([f])
        assert result[0].name == "empty.py"
