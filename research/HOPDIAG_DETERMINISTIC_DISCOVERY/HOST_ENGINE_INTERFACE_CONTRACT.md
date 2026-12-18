# Host Engine Interface Contract (Generalized HOPDIAG Integration)

**Module:** `hopdiag_discovery/planner.py` (`ExperimentInterface`, `ExperimentSpec`, `ExperimentOutcome`)  
**Purpose:** Define the clean JSON and Python contract separating the host-side deterministic discovery engine from Claude's HOPDIAG firmware platform.

---

## 1. Python Execution Interface

```python
class ExperimentInterface(ABC):
    @abstractmethod
    def available_capabilities(self) -> Set[str]: ...

    @abstractmethod
    def execute(self, exp: ExperimentSpec) -> ExperimentOutcome: ...
```

Any backend—historical replay oracle, synthetic simulator, or live USB serial bridge to HOPDIAG 3.4.1 / v4.0—implements these two methods without touching the discovery or planning code.

## 2. Canonical JSON Request (`ExperimentSpec`)

```json
{
  "exp_id": "probe_08_02_F7",
  "kind": "identity_row_probe",
  "description": "Bind & probe hop row for TX ID 08 02 F7",
  "parameters": {
    "id_bytes": [8, 2, 247],
    "candidate_rows": [0, 1, 2, 3, 4],
    "rounds": 6
  },
  "cost": {
    "estimated_time_s": 45.0,
    "operator_actions": 2,
    "power_cycles": 1,
    "captures": 1,
    "setup_effort": 1.0
  },
  "required_capabilities": ["controlled_tx_emulation", "telemetry_rx"],
  "safety_tags": ["bench_only", "motors_disconnected"],
  "is_confirmation": false
}
```

## 3. Canonical JSON Response (`ExperimentOutcome`)

```json
{
  "exp_id": "probe_08_02_F7",
  "observed_value": 1,
  "uncertainty_set": [],
  "valid": true,
  "quality_notes": [],
  "evidence_kind": "PROSPECTIVE_VALIDATION",
  "rx_confirmed": true
}
```

## 4. Mapping to HOPDIAG 3.4.1 / v4.0 USB Commands

| `ExperimentSpec.kind` | HOPDIAG Host/USB Sequence | Firmware Safety Gate |
|---|---|---|
| `identity_row_probe` | `set ident <hex>` -> operator RX power-cycle -> `set mode ROWTEST` -> `start` -> parse telemetry reply row -> `stop` | Throttle forced to `0`; `START` refused if radio throttle > min |
| `retain_one_traversal` | `set ident <hex>` -> `set mode S` -> `start` -> parse `W` slot records -> `score_recovery_cycles()` -> `stop` | Same as above; `C_INVALID` maps to `valid: false` |
| `blackout_gap` | `set ident <hex>` -> `set mode E2` (frozen/advancing matched gaps) -> `start` -> parse step recovery -> `stop` | Same as above |
| `guided_stick` | Passive RF/SPI capture + operator prompt -> `analyze_guided_capture()` | Never sets `rx_confirmed=true` unless operator confirms motor-disconnected servo response inside gated `INIT` |

## 5. Non-Negotiable Contract Invariants

1. **Zero ISR Complexity:** The firmware never parses JSON, evaluates hypothesis spaces, or runs search loops.
2. **Double Safety Enforcement:** Both host (`is_experiment_safe_and_supported`) and firmware (`F35_hopdiag_core.h` / `hopdiag_engine.h`) independently reject unsafe or motor-connected commands.
3. **Explicit Uncertainty:** Ties, weak-channel sessions, or interrupted rounds MUST return `uncertainty_set` or `valid: false`, never a forced point estimate.
