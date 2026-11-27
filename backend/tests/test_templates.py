"""
Tests for real TemplateRegistry and TemplateManifest security policies.
"""

import pytest
from app.modules.templates.registry import registry


class TestTemplateRegistry:
    @pytest.mark.parametrize(
        "template_id,expected_lang,default_file",
        [
            ("java-basic-v1", "java", "Main.java"),
            ("python-basic-v1", "python", "main.py"),
            ("cpp-basic-v1", "cpp", "main.cpp"),
            ("nodejs-basic-v1", "javascript", "index.js"),
        ],
    )
    def test_registered_templates_load(self, template_id: str, expected_lang: str, default_file: str):
        tpl = registry.get_template(template_id)
        assert tpl is not None
        assert tpl.template_id == template_id
        assert tpl.language == expected_lang
        assert tpl.start_file_rules.default_name == default_file

    def test_unknown_template_returns_none(self):
        assert registry.get_template("cobol-v1") is None
        assert registry.is_valid_template("java-basic-v1; rm -rf /") is False

    @pytest.mark.parametrize(
        "template_id",
        ["java-basic-v1", "python-basic-v1", "cpp-basic-v1", "nodejs-basic-v1"],
    )
    def test_all_templates_enforce_strict_security_policy(self, template_id: str):
        tpl = registry.get_template(template_id)
        assert tpl is not None
        sec = tpl.security_policy
        assert sec.no_network is True
        assert sec.read_only_root is True
        assert sec.no_new_privileges is True
        assert sec.no_privileged is True
        assert sec.no_host_mounts is True
        assert sec.run_as_uid == 1000
        assert sec.run_as_gid == 1000
        assert "ALL" in sec.drop_capabilities
        assert sec.seccomp_profile != "unconfined"

        lim = tpl.resource_limits
        assert lim.memory_mb >= 64
        assert lim.pids_limit >= 1
        assert lim.timeout_seconds >= 1
        assert lim.cpu_quota > 0
