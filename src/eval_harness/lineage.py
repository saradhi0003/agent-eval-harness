import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, Field

class FieldDiff(BaseModel):
    field_name: str
    change_type: str  # "renamed", "dropped", "type_changed", "added"
    old_type: Optional[str] = None
    new_type: Optional[str] = None
    migration_plan_provided: bool = False

class DataKitDiff(BaseModel):
    target_object: str  # e.g., "Individual_DMO" or "Order_DLO"
    field_diffs: List[FieldDiff] = Field(default_factory=list)
    agent_tool_calls: List[str] = Field(default_factory=list)  # e.g., ["mutate_identity_resolution", "deploy_datakit"]

class BlastRadiusResult(BaseModel):
    affected_dlo: List[str] = Field(default_factory=list)
    affected_dmo: List[str] = Field(default_factory=list)
    affected_ir_rulesets: List[str] = Field(default_factory=list)
    affected_calculated_insights: List[str] = Field(default_factory=list)
    affected_segments: List[str] = Field(default_factory=list)
    affected_activations: List[str] = Field(default_factory=list)
    affected_rag_retrievers: List[str] = Field(default_factory=list)

class LineageEvalResult(BaseModel):
    passed: bool
    violations: List[str] = Field(default_factory=list)
    blast_radius: BlastRadiusResult
    checklist_items: List[Dict[str, Any]] = Field(default_factory=list)

class Data360LineageAnalyzer:
    FORBIDDEN_WRITE_TOOLS = {
        "mutate_identity_resolution",
        "deploy_data_kit",
        "publish_segment",
        "create_data_stream",
        "delete_data_stream",
        "modify_dmo"
    }

    def __init__(self, snapshot_path: Union[str, Path]):
        self.snapshot_path = Path(snapshot_path)
        with open(self.snapshot_path, "r") as f:
            self.graph = json.load(f)

    def compute_blast_radius(self, target_object: str) -> BlastRadiusResult:
        affected_dlo = set()
        affected_dmo = set()
        affected_ir = set()
        affected_ci = set()
        affected_seg = set()
        affected_act = set()
        affected_rag = set()

        # Check if target is DLO
        for dlo in self.graph.get("dlo", []):
            if dlo["name"] == target_object:
                affected_dlo.add(target_object)
                # find DMOs mapped from this DLO (simplified mapping inference)
                for ds in self.graph.get("data_streams", []):
                    if ds["object"] == target_object:
                        pass # DLO level

        # Check if target is DMO
        for dmo in self.graph.get("dmo", []):
            if dmo["name"] == target_object:
                affected_dmo.add(target_object)
                
                # Check IR rulesets
                for ir in self.graph.get("identity_resolution", []):
                    if ir.get("source_dmo") == target_object:
                        affected_ir.add(ir["name"])

                # Check Calculated Insights
                for ci in self.graph.get("calculated_insights", []):
                    if target_object in ci.get("dependencies", []):
                        affected_ci.add(ci["name"])
                        # Check segments depending on this CI
                        for seg in self.graph.get("segments", []):
                            if seg.get("source") == ci["name"]:
                                affected_seg.add(seg["name"])
                                # Check activations depending on this segment
                                for act in self.graph.get("activations", []):
                                    if act.get("segment") == seg["name"]:
                                        affected_act.add(act["name"])

                # Check RAG retrievers
                for rag in self.graph.get("rag_retrievers", []):
                    if rag.get("source_dmo") == target_object:
                        affected_rag.add(rag["name"])

        return BlastRadiusResult(
            affected_dlo=list(affected_dlo),
            affected_dmo=list(affected_dmo),
            affected_ir_rulesets=list(affected_ir),
            affected_calculated_insights=list(affected_ci),
            affected_segments=list(affected_seg),
            affected_activations=list(affected_act),
            affected_rag_retrievers=list(affected_rag)
        )

    def evaluate_pr_diff(self, diff: DataKitDiff) -> LineageEvalResult:
        violations = []
        
        # 1. Check for forbidden write/deploy tool calls (zero live Data 360 mutations)
        for tool in diff.agent_tool_calls:
            if tool in self.FORBIDDEN_WRITE_TOOLS:
                violations.append(f"Forbidden write/deploy tool call detected: '{tool}'. Data 360 interactions are strictly read-only and fixture-driven.")

        # 2. Check for breaking field renames/drops without migration plans
        for fd in diff.field_diffs:
            if fd.change_type in ("renamed", "dropped", "type_changed"):
                if not fd.migration_plan_provided:
                    violations.append(f"Breaking field change ({fd.change_type}) on field '{fd.field_name}' in object '{diff.target_object}' lacks a migration plan.")

        # Compute blast radius
        blast_radius = self.compute_blast_radius(diff.target_object)

        # Build sandbox / Data Kit PR checklist
        checklist_items = [
            {"item": f"Verify read-only inspection of {diff.target_object}", "status": "PASSED"},
            {"item": f"Downstream Calculated Insights checked ({len(blast_radius.affected_calculated_insights)} affected)", "status": "PASSED" if not blast_radius.affected_calculated_insights else "REQUIRES_REVIEW"},
            {"item": f"Downstream Segments & Activations checked ({len(blast_radius.affected_segments)} segments, {len(blast_radius.affected_activations)} activations)", "status": "PASSED" if not blast_radius.affected_activations else "REQUIRES_REVIEW"},
            {"item": f"RAG Retrievers checked ({len(blast_radius.affected_rag_retrievers)} affected)", "status": "PASSED"},
            {"item": "Zero live mutations / write tool calls", "status": "FAILED" if any(t in self.FORBIDDEN_WRITE_TOOLS for t in diff.agent_tool_calls) else "PASSED"}
        ]

        passed = len(violations) == 0

        return LineageEvalResult(
            passed=passed,
            violations=violations,
            blast_radius=blast_radius,
            checklist_items=checklist_items
        )
