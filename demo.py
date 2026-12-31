from quorum_kv import QuorumError, QuorumKVStore, QuorumUnavailableError, validate_quorum


def demo():
    print("1. Gifford Quorum Inequality Validation (N = 5 Replicas)")
    configs = [
        ("Read-Heavy (Fast Reads)", 5, 1, 5),
        ("Balanced Majority Quorum", 5, 3, 3),
        ("Write-Heavy (Min Write Quorum)", 5, 5, 3),
        ("INVALID (No Read-Write Overlap)", 5, 2, 2),
        ("INVALID (Split-Brain Write Risk)", 5, 4, 2),
    ]
    for label, n, nr, nw in configs:
        res = validate_quorum(n, nr, nw)
        status = "VALID  " if res.valid else "INVALID"
        print(
            f"[{status}] {label:<32} | N={n}, NR={nr}, NW={nw} | "
            f"tolerate R_fail={res.max_read_failures}, W_fail={res.max_write_failures}"
        )
        for reason in res.reasons:
            print(f"          -> {reason}")

    print("\n2. Read-Heavy Config (N=5, NR=1, NW=5)")
    rh = QuorumKVStore(n=5, nr=1, nw=5)
    rh.put("config", "v1-init")
    rh.replicas[0].crash()
    print("Crashed R0 (1 replica down)")
    val, ver = rh.get("config", target_ids=[1])
    print(f"Read from 1 replica [R1] still succeeds: {val!r} (v{ver})")
    try:
        rh.put("config", "v2-update")
    except QuorumUnavailableError as err:
        print(f"Write rejected as expected: {err}")

    print("\n3. Balanced Majority Config & Crash Tolerance (N=5, NR=3, NW=3)")
    bal = QuorumKVStore(n=5, nr=3, nw=3)
    bal.put("balance", 100, target_ids=[0, 1, 2])
    bal.put("balance", 250, target_ids=[0, 1, 2])
    bal.replicas[0].crash()
    bal.replicas[1].crash()
    print("Crashed R0, R1 (2 replicas down -> within N - NR = 2 tolerance)")
    val, ver = bal.get("balance")
    print(f"Read quorum [R2, R3, R4] overlaps write quorum at R2 -> {val!r} (v{ver})")
    bal.replicas[2].crash()
    print("Crashed R2 (3 replicas down -> exceeds tolerance)")
    try:
        bal.get("balance")
    except QuorumUnavailableError as err:
        print(f"Read rejected as expected: {err}")

    print("\n4. Write-Heavy (N=5, NR=5, NW=3) vs INVALID Config (N=5, NR=2, NW=2)")
    wh = QuorumKVStore(n=5, nr=5, nw=3)
    wh.put("tx", "commit-1", target_ids=[0, 1, 2])
    wh.replicas[3].crash()
    wh.replicas[4].crash()
    print("Crashed R3, R4 -> Write-Heavy still accepts writes (NW=3)")
    wh.put("tx", "commit-2", target_ids=[0, 1, 2])

    try:
        QuorumKVStore(n=5, nr=2, nw=2, strict=True)
    except QuorumError as err:
        print(f"Strict validator blocked (5, 2, 2): {err}")

    inv = QuorumKVStore(n=5, nr=2, nw=2, strict=False)
    for r in inv.replicas:
        r.write("item", "old-v1", 1)
    inv.put("item", "new-v2", target_ids=[0, 1])
    stale_val, stale_ver = inv.get("item", target_ids=[2, 3])
    print(f"Demonstrated stale read under (5, 2, 2): got {stale_val!r} (v{stale_ver})")

    print("\n5. Each replica has one vote")
    for targets in ([0, 0, 1], [-1, 1, 2]):
        try:
            wh.put("tx", "invalid", target_ids=targets)
        except ValueError as err:
            print(f"Rejected {targets}: {err}")
        else:
            raise AssertionError("Invalid quorum accepted")
    for replica in wh.replicas:
        replica.recover()
    value, version = wh.get("tx")
    assert (value, version) == ("commit-2", 2)
    print(f"After both rejected writes: value={value!r}, version={version}")


if __name__ == "__main__":
    demo()
