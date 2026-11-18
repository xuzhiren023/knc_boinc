"""Check that WALK_PROFILE accounts for real-steps external acceleration."""
from pathlib import Path
import re
import sys


def check(log):
    phases = {
        name: (float(seconds), int(calls))
        for name, seconds, calls in re.findall(r"^PHASE (\S+) (\S+) (\d+)$", log, re.M)
    }
    force_wall, maps = phases["nbMapForceBody"]
    rows = [dict(field.split("=") for field in line.split()[1:])
            for line in log.splitlines() if line.startswith("WALK_PROFILE ")]
    if not rows or any("external" not in row for row in rows):
        raise SystemExit("FAIL real-steps WALK_PROFILE: missing nbExtAcceleration timing (external=)")
    assert maps == 129 and phases["steps"][1] == 128, "expected initial map and 128 forward maps"
    assert len(rows) == maps * 8, "incomplete force profile"
    for index in range(maps):
        group = rows[index * 8:(index + 1) * 8]
        assert all(int(row["team"]) == 8 for row in group)
        assert [int(row["thread"]) for row in group] == list(range(8))
        assert {int(row["step"]) for row in group} == {max(0, index - 1)}
        assert sum(int(row["bodies"]) for row in group) == 20000
        assert all(0 <= float(row["external"]) <= float(row["active"]) for row in group)
    seconds = sum(float(row["external"]) for row in rows)
    assert seconds > 0
    share = seconds / (8 * force_wall)
    steps = rows[8:]
    step_share = sum(float(row["external"]) for row in steps) / sum(
        float(row["active"]) for row in steps)
    print(f"PASS real-steps WALK_PROFILE: {maps} force maps, 8 threads, 20000 bodies per map")
    print(f"nbExtAcceleration {seconds:.6f} thread-s / (8 x {force_wall:.6f} force wall-s)"
          f" = {share:.3%}")
    print(f"Forward maps only: nbExtAcceleration share of active thread time = {step_share:.3%}")
    for total in (1673, 1294):
        ceiling = 292 * share
        print(f"Card scenario: {ceiling:.3f} s / {total} s = {ceiling / total:.3%} of full 117676")


if __name__ == "__main__":
    check(Path(sys.argv[1]).read_text())
