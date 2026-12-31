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

    print("\n6. Even Cluster Boundary (N=4: (4, 3, 2) vs (4, 2, 3))")
    for nr, nw in ((3, 2), (2, 3)):
        res = validate_quorum(4, nr, nw)
        print(f"N=4, NR={nr}, NW={nw} -> valid={res.valid} | {'; '.join(res.reasons)}")
    s4 = QuorumKVStore(n=4, nr=2, nw=3)
    s4.put("k", "even-v1")
    s4.replicas[0].crash()
    s4.get("k")
    s4.replicas[1].crash()
    try:
        s4.put("k", "even-v2")
    except QuorumUnavailableError as err:
        print(f"2/4 down, WRITE rejected: {err}")
    val4, ver4 = s4.get("k")
    print(f"2/4 down, READ still returns {val4!r} (v{ver4})")

    print("\n7. Larger Cluster (N=7, NR=3, NW=5)")
    res7 = validate_quorum(7, 3, 5)
    print(
        f"valid={res7.valid} | RW_overlap>={res7.rw_overlap_min}, "
        f"WW_overlap>={res7.ww_overlap_min} | RFT={res7.max_read_failures}, WFT={res7.max_write_failures}"
    )
    s7 = QuorumKVStore(n=7, nr=3, nw=5)
    s7.put("cfg", "v1", target_ids=[0, 1, 2, 3, 4])
    s7.replicas[0].crash()
    s7.replicas[1].crash()
    s7.put("cfg", "v2")
    s7.get("cfg")
    s7.replicas[2].crash()
    try:
        s7.put("cfg", "v3")
    except QuorumUnavailableError as err:
        print(f"3/7 down, WRITE rejected: {err}")
    s7.get("cfg")

    print("\n8. Write-Write Split-Brain Under (5, 4, 2) with strict=False")
    res_sb = validate_quorum(5, 4, 2)
    print(f"valid={res_sb.valid} | {'; '.join(res_sb.reasons)}")
    sb = QuorumKVStore(n=5, nr=4, nw=2, strict=False)
    sb.put("doc", "branch-A", target_ids=[0, 1])
    sb.put("doc", "branch-B", target_ids=[2, 3])
    snapshot = {
        f"R{r.node_id}": (
            f"v{r.store['doc'].version}:{r.store['doc'].value}"
            if "doc" in r.store else "empty"
        )
        for r in sb.replicas
    }
    print(f"Replica states: {snapshot}")

    print("\n9. Sequential Version Progression and Lagging Replica Recovery")
    s5 = QuorumKVStore(n=5, nr=3, nw=3)
    s5.put("item", "v1", target_ids=[0, 1, 2])
    s5.put("item", "v2", target_ids=[2, 3, 4])
    s5.replicas[0].crash()
    s5.get("item", target_ids=[1, 2, 4])
    s5.replicas[0].recover()
    s5.get("item", target_ids=[0, 1, 3])
    print(f"R0 still holds v{s5.replicas[0].store['item'].version}, quorum [R0, R1, R3] selects v2")

    print("\n10. Missing Key Lookup and Read-All Failure (5, 5, 3)")
    sw = QuorumKVStore(n=5, nr=5, nw=3)
    print(f"get('missing') -> {sw.get('missing')}")
    sw.replicas[0].crash()
    sw.put("tx", "ok")
    try:
        sw.get("tx")
    except QuorumUnavailableError as err:
        print(f"R0 down, READ (NR=5) rejected: {err}")
    sw.replicas[0].recover()
    sw.get("tx")

    print("\n11. Parameter Validation Guards")
    checks = [
        ("validate_quorum(5, True, 3)", lambda: validate_quorum(5, True, 3)),
        ("validate_quorum(5, 3.0, 3)", lambda: validate_quorum(5, 3.0, 3)),
        ("validate_quorum(5, 0, 3)", lambda: validate_quorum(5, 0, 3)),
        ("validate_quorum(5, 3, 6)", lambda: validate_quorum(5, 3, 6)),
        ("put(..., [1, 1, 2])", lambda: sw.put("x", 1, target_ids=[1, 1, 2])),
        ("get(..., [0, 1])", lambda: sw.get("x", target_ids=[0, 1])),
    ]
    for label, fn in checks:
        try:
            fn()
        except ValueError as err:
            print(f"{label} -> ValueError: {err}")


if __name__ == "__main__":
    demo()
