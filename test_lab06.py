from itertools import combinations
import unittest

from quorum_kv import QuorumError, QuorumKVStore, QuorumUnavailableError, validate_quorum


class QuorumValidatorTest(unittest.TestCase):
    def test_valid_configurations(self):
        for nr, nw in [(1, 5), (3, 3), (5, 3), (2, 4)]:
            res = validate_quorum(5, nr, nw)
            self.assertTrue(res.valid, (nr, nw))
            self.assertTrue(res.rule1_read_write_overlap)
            self.assertTrue(res.rule2_write_write_overlap)

    def test_invalid_configurations(self):
        # Vi phạm cả 2 quy tắc: NR + NW = 4 <= 5, NW = 2 <= 2.5
        r1 = validate_quorum(5, 2, 2)
        self.assertFalse(r1.valid)
        self.assertFalse(r1.rule1_read_write_overlap)
        self.assertFalse(r1.rule2_write_write_overlap)

        # Thỏa Rule 1 (4 + 2 = 6 > 5) nhưng vi phạm Rule 2 (NW = 2 <= 2.5)
        r2 = validate_quorum(5, 4, 2)
        self.assertFalse(r2.valid)
        self.assertTrue(r2.rule1_read_write_overlap)
        self.assertFalse(r2.rule2_write_write_overlap)

        # Biên N chẵn (N=4): NW=2 bằng N/2 nên không thỏa NW > N/2
        r3 = validate_quorum(4, 3, 2)
        self.assertFalse(r3.valid)
        self.assertTrue(r3.rule1_read_write_overlap)
        self.assertFalse(r3.rule2_write_write_overlap)

    def test_overlap_against_all_vote_sets(self):
        for n in range(1, 7):
            sets = {k: [set(group) for group in combinations(range(n), k)]
                    for k in range(1, n + 1)}
            for nr, reads in sets.items():
                for nw, writes in sets.items():
                    with self.subTest(n=n, nr=nr, nw=nw):
                        rw = min(len(r & w) for r in reads for w in writes)
                        ww = min(len(a & b) for a in writes for b in writes)
                        result = validate_quorum(n, nr, nw)
                        self.assertEqual((result.rw_overlap_min, result.ww_overlap_min), (rw, ww))
                        self.assertEqual(result.valid, rw > 0 and ww > 0)

    def test_parameter_bounds(self):
        for args in [(0, 1, 1), (5, 0, 3), (5, 6, 3), (5, 3, 0), (5, 3, 6)]:
            with self.assertRaises(ValueError):
                validate_quorum(*args)


class QuorumKVStoreTest(unittest.TestCase):
    def test_strict_rejects_invalid_quorum(self):
        with self.assertRaises(QuorumError):
            QuorumKVStore(n=5, nr=2, nw=2, strict=True)

    def test_read_heavy_fast_reads_and_write_sensitivity(self):
        kv = QuorumKVStore(n=5, nr=1, nw=5, log=lambda _: None)
        kv.put("k", "v1")
        for i in range(4):
            kv.replicas[i].crash()
        # Vẫn đọc được với 1 replica còn sống (chịu tối đa N - NR = 4 lỗi đọc)
        self.assertEqual(kv.get("k"), ("v1", 1))
        # Nhưng ghi thất bại ngay khi chỉ 1 replica hỏng (chịu tối đa N - NW = 0 lỗi ghi)
        with self.assertRaises(QuorumUnavailableError):
            kv.put("k", "v2")

    def test_balanced_majority_and_crash_tolerance(self):
        kv = QuorumKVStore(n=5, nr=3, nw=3, log=lambda _: None)
        kv.put("acct", 100, target_ids=[0, 1, 2])
        kv.put("acct", 200, target_ids=[0, 1, 2])
        # Tắt 2 replica -> 3 replica còn lại vẫn đủ NR=3 và giao với write quorum tại R2
        kv.replicas[0].crash()
        kv.replicas[1].crash()
        self.assertEqual(kv.get("acct"), (200, 2))
        # Hồi phục R0, R1 và tắt 2 replica khác
        kv.replicas[0].recover()
        kv.replicas[1].recover()
        kv.replicas[3].crash()
        kv.replicas[4].crash()
        self.assertEqual(kv.get("acct"), (200, 2))
        # Tắt thêm R2 -> còn 2/5 replica -> không đạt quorum
        kv.replicas[2].crash()
        with self.assertRaises(QuorumUnavailableError):
            kv.get("acct")

    def test_write_heavy_tolerates_two_write_failures(self):
        kv = QuorumKVStore(n=5, nr=5, nw=3, log=lambda _: None)
        kv.replicas[3].crash()
        kv.replicas[4].crash()
        self.assertEqual(kv.put("log", "entry-1"), 1)
        with self.assertRaises(QuorumUnavailableError):
            kv.get("log")
        kv.replicas[3].recover()
        kv.replicas[4].recover()
        self.assertEqual(kv.get("log"), ("entry-1", 1))

    def test_invalid_quorum_causes_stale_read(self):
        kv = QuorumKVStore(n=5, nr=2, nw=2, strict=False, log=lambda _: None)
        for r in kv.replicas:
            r.write("item", "old", 1)
        kv.put("item", "new", target_ids=[0, 1])
        # Đọc ở tập không giao nhau [2, 3] trả về dữ liệu cũ v1
        self.assertEqual(kv.get("item", target_ids=[2, 3]), ("old", 1))

    def test_missing_key_returns_none(self):
        kv = QuorumKVStore(n=5, nr=3, nw=3, log=lambda _: None)
        self.assertEqual(kv.get("missing"), (None, 0))


class QuorumInputTest(unittest.TestCase):
    def test_vote_counts_are_integers(self):
        for config in ((True, 1, 1), (5, 3.5, 3), (5, 3, False)):
            with self.subTest(config=config), self.assertRaises(ValueError):
                validate_quorum(*config)

    def test_invalid_members_never_count_or_change_data(self):
        store = QuorumKVStore(log=lambda _: None)
        store.put("k", "first")
        before = [r.store.copy() for r in store.replicas]
        for ids in ([0, 0, 1], [-1, 1, 2], [0, 1, 5], [False, 1, 2]):
            with self.subTest(ids=ids):
                with self.assertRaises(ValueError):
                    store.put("k", "second", ids)
                with self.assertRaises(ValueError):
                    store.get("k", ids)
                self.assertEqual([r.store for r in store.replicas], before)
