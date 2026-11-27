"""
Tests for real workspace filename validation, path traversal prevention,
and OutputLimiter behavior.
"""

import pytest
from fastapi import HTTPException

from app.api.routes.workspaces import validate_safe_filename
from app.modules.execution.output_limiter import OutputLimiter


class TestWorkspaceFilenameSecurity:
    @pytest.mark.parametrize(
        "bad_name",
        [
            "../etc/passwd",
            "../../root/.ssh/authorized_keys",
            "..\\Windows\\System32\\cmd.exe",
            "subdir/Main.java",
            "subdir\\Main.java",
            "/etc/passwd",
            ".env",
            ".hidden",
            "file name.java",
            "file;rm -rf.java",
            "file$(whoami).java",
            "file`id`.py",
            "bad\x00.java",
            "",
        ],
    )
    def test_unsafe_filenames_rejected(self, bad_name: str):
        with pytest.raises(HTTPException) as exc:
            validate_safe_filename(bad_name)
        assert exc.value.status_code == 400

    @pytest.mark.parametrize(
        "good_name",
        ["Main.java", "Student_1.java", "main.py", "helper-v2.cpp", "index.js", "README.md"],
    )
    def test_safe_filenames_accepted(self, good_name: str):
        assert validate_safe_filename(good_name) == good_name


class TestOutputLimiter:
    def test_truncates_at_max_bytes(self):
        limiter = OutputLimiter(max_bytes=10)
        chunk1, trunc1 = limiter.consume(b"123456")
        assert chunk1 == b"123456"
        assert trunc1 is False

        chunk2, trunc2 = limiter.consume(b"7890ABCD")
        assert chunk2 == b"7890"
        assert trunc2 is True

        chunk3, trunc3 = limiter.consume(b"more")
        assert chunk3 == b""
        assert trunc3 is False
