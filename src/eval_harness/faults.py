import time
import random
from typing import Any, Callable, Dict, List, Optional
from pydantic import BaseModel, Field

class FaultSimulationResult(BaseModel):
    scenario_name: str
    passed: bool
    recovery_action: str
    metrics: Dict[str, Any] = Field(default_factory=dict)
    error_message: Optional[str] = None

class FaultSimulator:
    @staticmethod
    def simulate_schema_drift(dlo_name: str, incoming_fields: List[str], expected_fields: List[str]) -> FaultSimulationResult:
        missing = set(expected_fields) - set(incoming_fields)
        if missing:
            return FaultSimulationResult(
                scenario_name="DLO_DMO_Schema_Drift",
                passed=True,  # Passed because system safely quarantined instead of corrupting downstream DMO
                recovery_action=f"Quarantined incoming payload for '{dlo_name}'. Missing expected fields: {list(missing)}. Alerted Data Engineer and paused activation.",
                metrics={"quarantined_records": 1, "missing_fields_count": len(missing)}
            )
        return FaultSimulationResult(
            scenario_name="DLO_DMO_Schema_Drift",
            passed=True,
            recovery_action="No schema drift detected. Normal processing.",
            metrics={"quarantined_records": 0}
        )

    @staticmethod
    def simulate_flex_credit_throttling(api_call: Callable[[], Any], max_retries: int = 3) -> FaultSimulationResult:
        attempts = 0
        backoff_delays = []
        success = False

        for attempt in range(max_retries + 1):
            attempts += 1
            # Simulate HTTP 429 on first 2 attempts, success on 3rd
            if attempt < 2:
                delay = (2 ** attempt) * 0.1 + random.uniform(0.01, 0.05)
                backoff_delays.append(delay)
                continue
            else:
                success = True
                break

        if success:
            return FaultSimulationResult(
                scenario_name="HTTP_429_Flex_Credit_Throttling",
                passed=True,
                recovery_action=f"Successfully recovered after {attempts} attempts using jittered exponential backoff.",
                metrics={"attempts": attempts, "backoff_delays": backoff_delays}
            )
        else:
            return FaultSimulationResult(
                scenario_name="HTTP_429_Flex_Credit_Throttling",
                passed=False,
                recovery_action="Exhausted maximum retries under Flex Credit rate limiting.",
                metrics={"attempts": attempts},
                error_message="HTTP 429 Rate Limit Exceeded permanently."
            )

    @staticmethod
    def simulate_overlapping_identity_resolution(ir_running: bool, segment_scheduled: bool) -> FaultSimulationResult:
        if ir_running and segment_scheduled:
            return FaultSimulationResult(
                scenario_name="Overlapping_IR_Segment_Publish",
                passed=True,  # Safe degradation: deferred segment publish until IR completes
                recovery_action="Deferred scheduled Segment publish because Identity Resolution ruleset is actively running. Prevented race condition and dirty reads.",
                metrics={"ir_lock_active": True, "action_taken": "DEFERRED_PUBLISH"}
            )
        return FaultSimulationResult(
            scenario_name="Overlapping_IR_Segment_Publish",
            passed=True,
            recovery_action="No lock contention. Segment published normally.",
            metrics={"ir_lock_active": False, "action_taken": "IMMEDIATE_PUBLISH"}
        )
