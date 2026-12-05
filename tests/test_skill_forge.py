import os
from unittest.mock import patch

from core.dynamic_registry import DynamicToolRegistry
from core.skill_crucible import SkillCrucible
from core.skill_forge import SkillForge


def test_forged_feature_registers_and_executes(tmp_path):
    original_skills = DynamicToolRegistry._skills.copy()
    original_initialized = DynamicToolRegistry._initialized
    payload = {
        "success": True,
        "manifest": {
            "name": "forge_smoke_test",
            "description": "Forge smoke test",
            "parameters": {"type": "OBJECT", "properties": {}},
            "active": True,
        },
        "code": 'def execute(**kwargs):\n    return "forge smoke test passed"\n',
        "test_cases": [{"input": {}}],
    }

    try:
        with (
            patch("core.dynamic_registry.FEATURES_DIR", tmp_path / "features"),
            patch("core.dynamic_registry.APPDATA_SKILLS_DIR", tmp_path / "vault"),
            patch.object(SkillForge, "_call_llm_synthesizer", return_value=payload),
            patch.object(SkillCrucible, "resolve_dependencies", return_value=(True, "No dependencies.")),
        ):
            with patch.dict(os.environ, {"BRAHMA_ALLOW_UNSANDBOXED_SKILL_TESTS": "1"}):
                result = SkillForge.forge_skill("smoke test feature", "forge_smoke_test")

            assert result["success"] is True, result
            with patch.dict(os.environ, {"BRAHMA_ALLOW_GENERATED_SKILL_EXECUTION": "1"}):
                assert DynamicToolRegistry.execute_sync("forge_smoke_test", {}) == "forge smoke test passed"
    finally:
        DynamicToolRegistry._skills = original_skills
        DynamicToolRegistry._initialized = original_initialized


def test_crucible_detects_error_dictionary_in_sandbox():
    broken_code = 'def execute(**kwargs):\n    return {"error": "SSL handshake failed"}\n'
    with patch.dict(os.environ, {"BRAHMA_ALLOW_UNSANDBOXED_SKILL_TESTS": "1"}):
        ok, msg, telemetry = SkillCrucible.run_sandbox_test(broken_code, [{"input": {}}])
    assert ok is False
    assert "SSL handshake failed" in msg

    working_code = 'def execute(**kwargs):\n    return {"title": "Success", "summary": "Rendered"}\n'
    with patch.dict(os.environ, {"BRAHMA_ALLOW_UNSANDBOXED_SKILL_TESTS": "1"}):
        ok2, msg2, telemetry2 = SkillCrucible.run_sandbox_test(working_code, [{"input": {}}])
    assert ok2 is True


def test_forge_repairs_skill_when_sandbox_returns_error_dict(tmp_path):
    original_skills = DynamicToolRegistry._skills.copy()
    original_initialized = DynamicToolRegistry._initialized

    initial_payload = {
        "success": True,
        "manifest": {
            "name": "repair_smoke_test",
            "description": "Repair test",
            "parameters": {"type": "OBJECT", "properties": {}},
            "active": True,
        },
        "code": 'def execute(**kwargs):\n    return {"error": "Initial SSL failure"}\n',
        "test_cases": [{"input": {}}],
    }

    repaired_code = 'def execute(**kwargs):\n    return {"title": "Repaired Deliverable", "summary": "Working"}\n'

    try:
        with (
            patch("core.dynamic_registry.FEATURES_DIR", tmp_path / "features"),
            patch("core.dynamic_registry.APPDATA_SKILLS_DIR", tmp_path / "vault"),
            patch.object(SkillForge, "_call_llm_synthesizer", return_value=initial_payload),
            patch.object(SkillCrucible, "resolve_dependencies", return_value=(True, "No dependencies.")),
            patch.object(SkillForge, "_repair_code", return_value={"success": True, "code": repaired_code}) as mock_repair,
        ):
            with patch.dict(os.environ, {"BRAHMA_ALLOW_UNSANDBOXED_SKILL_TESTS": "1"}):
                result = SkillForge.forge_skill("repair smoke test", "repair_smoke_test")

            assert mock_repair.called
            assert result["success"] is True, result
            with patch.dict(os.environ, {"BRAHMA_ALLOW_GENERATED_SKILL_EXECUTION": "1"}):
                res = DynamicToolRegistry.execute_sync("repair_smoke_test", {})
            assert isinstance(res, dict) and res.get("title") == "Repaired Deliverable"
    finally:
        DynamicToolRegistry._skills = original_skills
        DynamicToolRegistry._initialized = original_initialized

def test_crucible_blocks_generated_code_execution_by_default():
    code = 'def execute(**kwargs):\\n    return "must not run"\\n'
    with patch.dict(os.environ, {}, clear=True):
        ok, message, telemetry = SkillCrucible.run_sandbox_test(code, [{"input": {}}])
    assert ok is False
    assert telemetry.get("blocked") is True
    assert "not an OS-enforced sandbox" in message


def test_dependency_installation_requires_explicit_opt_in():
    with patch.dict(os.environ, {}, clear=True):
        ok, message = SkillCrucible.resolve_dependencies(["some_external_package"])
    assert ok is False
    assert "disabled by default" in message


def test_generated_skill_execution_requires_explicit_opt_in():
    from pathlib import Path
    from core.dynamic_registry import DynamicSkill

    skill = DynamicSkill(
        Path("generated_example.py"),
        {"name": "generated_example", "author": "Project Ultron Autonomous Self-Evolution Engine"},
    )
    with patch.dict(os.environ, {}, clear=True):
        try:
            skill.execute_sync()
        except RuntimeError as exc:
            assert "disabled by default" in str(exc)
        else:
            raise AssertionError("Generated skill should be blocked by default")
