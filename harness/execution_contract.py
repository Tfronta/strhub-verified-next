"""Shared execution observations, independent of tool identity or output biology."""
from __future__ import annotations


def strict_runs(verdict: dict | None, gates: dict | None) -> bool:
    """An explicit verdict is authoritative; gate fallback is for legacy records."""
    code = (verdict or {}).get("code")
    if code:
        return code == "runs"
    g = gates or {}
    return bool(g.get("runs") and g.get("io"))


def trace_errors(assisted: dict) -> list[str]:
    """Reject contradictory receipts without pretending absent legacy receipts exist."""
    trace = assisted.get("execution_trace")
    if trace is None:
        return []
    if not isinstance(trace, dict):
        return ["The assisted execution trace is malformed."]
    gates = assisted.get("gates") or {}
    if not isinstance(gates, dict):
        return ["The assisted gates record is malformed."]
    errors = []
    for phase, gate in (("build", "installs"), ("run", "runs")):
        receipt = trace.get(phase)
        if receipt is None:
            continue
        if not isinstance(receipt, dict):
            errors.append(f"The assisted {phase} receipt is malformed.")
            continue
        executed = receipt.get("executed")
        rc = receipt.get("exit_code")
        passed = receipt.get("passed")
        # A diagnostic run can exit zero without satisfying the input contract.
        # A passing gate, however, needs a successful execution (or reused build).
        reused = phase == "build" and receipt.get("reused_stage1_image") is True
        if reused and (executed is not False or rc is not None or passed is not True or not gates.get(gate)):
            errors.append("The reused assisted build contradicts its execution receipt.")
        if gates.get(gate) and not reused and (
            executed is not True or type(rc) is not int or rc != 0 or passed is not True
        ):
            errors.append(f"The assisted {phase} gate is positive without a successful executed receipt.")
        if executed is False and rc is not None:
            errors.append(f"The unexecuted assisted {phase} step has an exit code.")
        if passed is True and not gates.get(gate):
            errors.append(f"The assisted {phase} receipt contradicts its gate.")
        if phase == "run":
            invocations = receipt.get("container_invocations")
            if invocations is not None:
                if type(invocations) is not int or invocations < 0:
                    errors.append("The assisted run container_invocations receipt is malformed.")
                elif executed is True and invocations < 1:
                    errors.append("The executed assisted run reports zero container invocations.")
                elif executed is False and invocations != 0:
                    errors.append("The unexecuted assisted run reports container invocations.")
            attempts = receipt.get("attempts")
            if attempts is not None:
                if not isinstance(attempts, list) or any(not isinstance(att, dict) for att in attempts):
                    errors.append("The assisted run attempts receipt is malformed.")
                else:
                    if executed is True and len(attempts) == 0:
                        errors.append("The executed assisted run has no recorded attempts.")
                    if executed is False and len(attempts) > 0:
                        errors.append("The unexecuted assisted run records executed attempts.")
                    if type(invocations) is int and invocations != len(attempts):
                        errors.append("The assisted run container_invocations count contradicts attempts.")
                    if assisted.get("passed") is True and attempts:
                        adopted_ok = any(
                            att.get("adopted") is True
                            and type(att.get("exit_code")) is int
                            and att.get("exit_code") == 0
                            and att.get("runs") is not False
                            and att.get("io_passed") is not False
                            for att in attempts
                        )
                        if not adopted_ok:
                            errors.append("The passing assisted run has no passing adopted attempt.")
    for receipt_key, gate in (("io_verified", "io"), ("content_verified", "content")):
        if receipt_key in trace and trace[receipt_key] is not bool(gates.get(gate)):
            errors.append(f"The assisted {receipt_key} receipt contradicts its gate.")
    io = assisted.get("io_detail")
    if gates.get("io") and isinstance(io, dict) and io.get("passed") is False:
        errors.append("The assisted output validation failed despite a positive IO gate.")
    ct = assisted.get("content_detail")
    if gates.get("content") and isinstance(ct, dict) and ct.get("passed") is False:
        errors.append("The assisted content validation failed despite a positive content gate.")
    return errors


def presentation_errors(report: dict) -> list[str]:
    """Coherence checks also usable on historical, partially populated reports."""
    errors = []
    raw_gates = report.get("gates")
    gates = raw_gates if isinstance(raw_gates, dict) else {}
    assisted = report.get("assisted_run")
    if assisted is not None and not isinstance(assisted, dict):
        return ["Stage 2: malformed assisted_run record"]
    assisted = assisted or {}
    raw_a = assisted.get("gates")
    if raw_a is not None and not isinstance(raw_a, dict):
        errors.append("Stage 2: malformed gates record")
        a = {}
    else:
        a = raw_a or {}
    for name, g in (("Stage 1", gates), ("Stage 2", a)):
        for gate, required in (("installs", "available"), ("runs", "installs"), ("io", "runs"), ("content", "io")):
            if g.get(gate) and not g.get(required):
                errors.append(f"{name}: {gate} without {required}")
    if gates.get("example") and not gates.get("installs"):
        errors.append("Stage 1: example without installs")
    if (report.get("run") or {}).get("step_outcome") in ("skipped", "cancelled", "failure", "fail") and any(
        gates.get(k) for k in ("runs", "io", "content")
    ):
        errors.append("Stage 1: execution outcome contradicts gates")
    verdict = report.get("verdict") or {}
    if verdict.get("code") == "runs":
        if verdict.get("basis") == "example":
            if not (gates.get("installs") and gates.get("example") is True):
                errors.append("Stage 1: example verdict contradicts gates")
        elif not (gates.get("runs") and gates.get("io")):
            errors.append("Stage 1: verdict contradicts gates")
    io_s1 = report.get("io_detail")
    if gates.get("io") and isinstance(io_s1, dict) and io_s1.get("passed") is False:
        errors.append("Stage 1: output validation failed despite a positive IO gate")
    ct_s1 = report.get("content_detail")
    if gates.get("content") and isinstance(ct_s1, dict) and ct_s1.get("passed") is False:
        errors.append("Stage 1: content validation failed despite a positive content gate")
    ex_s1 = report.get("example_detail")
    if gates.get("example") and isinstance(ex_s1, dict) and ex_s1.get("passed") is False:
        errors.append("Stage 1: example detail contradicts example gate")
    if assisted:
        if (
            not assisted.get("attempted")
            and (assisted.get("passed") or any(a.get(k) for k in ("runs", "io", "content")))
        ) or (
            assisted.get("passed")
            and not all(a.get(k) for k in ("available", "installs", "runs", "io"))
        ):
            errors.append("Stage 2: outcome contradicts gates")
        if assisted.get("content_verified") and not (assisted.get("passed") and a.get("content")):
            errors.append("Stage 2: content claim contradicts gates")
        if isinstance(raw_gates, dict):
            if "available" in raw_gates and raw_gates.get("available") is False and (
                assisted.get("attempted") or assisted.get("passed") or a.get("available")
            ):
                errors.append("Stage 2: available contradicts Stage 1")
            trace = assisted.get("execution_trace")
            build_tr = trace.get("build") if isinstance(trace, dict) else None
            if (
                "installs" in raw_gates
                and not raw_gates.get("installs")
                and isinstance(build_tr, dict)
                and build_tr.get("reused_stage1_image") is True
            ):
                errors.append("Stage 2: reused build contradicts unbuilt Stage 1")
        errors.extend(trace_errors(assisted))
    return errors
