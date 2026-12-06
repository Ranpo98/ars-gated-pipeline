"""Safeguard #5: honest reproducibility record (repro_lock).

Spec (from shared/artifact_reproducibility_pattern.md).
The mandatory declaration must be verbatim. The linter checks the schema version,
declaration, hashes, and weight_stable flag. repro_lock=None passes with a warning.
This is a configuration record, not a replay guarantee; the integrity gate does not read it.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field

# Must be verbatim; not a single word may be rewritten or abbreviated
MANDATORY_DECLARATION = (
    "LLM outputs are not byte-reproducible. This lockfile documents "
    "configuration, not a deterministic replay guarantee."
)

_SHA256_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


@dataclass
class ModelInfo:
    family: str = "openai"
    id: str = "gpt-5.5"          # identifier, not a weights hash
    weight_stable: bool = False  # always false; true = suspicious


@dataclass
class PromptInfo:
    hash_timing: str = "pipeline-start"  # hashed when the pipeline object is created
    skill_md_hash: str = ""
    agents_bundle_hash: str = ""


@dataclass
class MaterialsInfo:
    list_hash: str = ""
    count: int = 0


@dataclass
class ExternalProtocols:
    s2_api_protocol_version: str = "3.3"
    s2_snapshot_available: bool = False


@dataclass
class CrossModel:
    enabled: bool = False
    secondary_model_id: str | None = None


@dataclass
class ReproLock:
    schema_version: str = "1.0"
    stochasticity_declaration: str = MANDATORY_DECLARATION
    ars_version: str = "0.1.0"
    model: ModelInfo = field(default_factory=ModelInfo)
    prompts: PromptInfo = field(default_factory=PromptInfo)
    materials: MaterialsInfo = field(default_factory=MaterialsInfo)
    external_protocols: ExternalProtocols = field(default_factory=ExternalProtocols)
    cross_model: CrossModel = field(default_factory=CrossModel)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def build(
        cls,
        *,
        model_id: str,
        skill_md_text: str,
        agents_bundle_text: str,
        material_filenames: list[str],
        ars_version: str = "0.1.0",
    ) -> "ReproLock":
        def h(s: str) -> str:
            return "sha256:" + hashlib.sha256(s.encode("utf-8")).hexdigest()

        manifest = json.dumps(
            sorted(material_filenames), ensure_ascii=False, sort_keys=True
        )
        return cls(
            ars_version=ars_version,
            model=ModelInfo(id=model_id, family="anthropic" if "claude" in model_id.lower() else "openai"),
            prompts=PromptInfo(
                skill_md_hash=h(skill_md_text),
                agents_bundle_hash=h(agents_bundle_text),
            ),
            materials=MaterialsInfo(
                list_hash=h(manifest), count=len(material_filenames)
            ),
        )


@dataclass
class LintResult:
    status: str  # pass / pass-with-warning / fail
    messages: list[str] = field(default_factory=list)


def lint_repro_lock(lock: dict | None) -> LintResult:
    """Lint semantics:
    - lock is None  → pass-with-warning (honest opt-out)
    - invalid schema, altered declaration, invalid hashes, or weight_stable=true → fail
    - complete and compliant → pass
    """
    if lock is None:
        return LintResult("pass-with-warning", ["repro_lock=None: honest opt-out (allowed)"])

    msgs: list[str] = []

    if lock.get("schema_version") != "1.0":
        return LintResult("fail", [f"Unknown schema_version: {lock.get('schema_version')}"])

    decl = lock.get("stochasticity_declaration", "")
    if decl != MANDATORY_DECLARATION:
        msgs.append("Mandatory declaration altered or missing: warning sign (must be verbatim)")

    model = lock.get("model", {})
    if model.get("weight_stable") is True:
        msgs.append("model.weight_stable=true: suspicious (should be false without signed attestation)")

    prompts = lock.get("prompts", {})
    for k in ("skill_md_hash", "agents_bundle_hash"):
        v = prompts.get(k, "")
        if not _SHA256_RE.match(v):
            msgs.append(f"prompts.{k} is not a 64-character sha256 hex (empty/stub)")

    mats = lock.get("materials", {})
    if not _SHA256_RE.match(mats.get("list_hash", "")):
        msgs.append("materials.list_hash is not a valid sha256")

    if msgs:
        return LintResult("fail", msgs)
    return LintResult("pass", ["repro_lock compliant (note: this is a configuration record, not a replay guarantee)"])
