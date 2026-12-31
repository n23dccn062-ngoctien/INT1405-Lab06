# Lab 06 · Consistency and Replication — Quorum-Based Key-Value Store

| Thông tin | Nội dung |
|---|---|
| Trường | Học viện Công nghệ Bưu chính Viễn thông - Phân viện Thành phố Hồ Chí Minh |
| Khoa | Công nghệ Thông tin 2 |
| Học phần | INT1405 Hệ thống Phân tán |
| Nhóm học phần | Nhóm 2 |
| Sinh viên | Trần Ngọc Tiến |
| MSSV | N23DCCN062 |
| Lớp | D23CQCNPM01-N |
| Email | n23dccn062@student.ptithcm.edu.vn |
| Giảng viên | Lê Hà Thanh |

## 1. Đề bài chương 6

**Lecture 06: Consistency and Replication** (slide 37–38, *Quorum-Based Key-Value Store — Voting Rules*). Cài đặt và kiểm chứng hai bất đẳng thức quorum của Gifford trên hệ thống lưu trữ Key-Value phân tán có $N$ replica (mặc định $N = 5$):

1. **Rule 1 (Read–Write Overlap):** $N_R + N_W > N$ — đảm bảo tập quorum đọc và tập quorum ghi giao nhau ít nhất 1 replica đang giữ phiên bản mới nhất.
2. **Rule 2 (Write–Write Overlap):** $N_W > N / 2$ — đảm bảo hai tập quorum ghi bất kỳ luôn giao nhau ít nhất 1 replica, ngăn chặn ghi tách đôi (*split-brain writes*).
3. Mô phỏng và kiểm thử các cấu hình **Read-Heavy** ($N_R = 1, N_W = 5$), **Balanced Majority** ($N_R = 3, N_W = 3$), **Write-Heavy** ($N_R = 5, N_W = 3$), cấu hình **không hợp lệ** ($N_R = 2, N_W = 2$) và kịch bản **chịu lỗi (crash-tolerance)**.

## 2. Cài đặt và chạy chương trình

Cài [Python 3](https://www.python.org/downloads/) phiên bản 3.10 trở lên. Chương trình chỉ dùng thư viện chuẩn (`dataclasses`, `unittest`).

```sh
git clone https://github.com/n23dccn062-ngoctien/INT1405-Lab06.git
cd INT1405-Lab06
```

| Mục đích | Windows | macOS và Linux |
|---|---|---|
| Chạy toàn bộ mô phỏng | `py demo.py` | `python3 demo.py` |
| Chạy kiểm thử | `py -m unittest -v` | `python3 -m unittest -v` |

## 3. Kiến trúc và cơ chế bỏ phiếu Quorum

```mermaid
flowchart LR
    C[Client] -->|validate_quorum| V{NR + NW > N<br/>và NW > N/2?}
    V -->|Không hợp lệ| ERR[QuorumError]
    V -->|Hợp lệ| KV[QuorumKVStore]
    KV -->|PUT: chọn NW replica| WQ[R0, R1, R2]
    KV -->|GET: chọn NR replica| RQ[R2, R3, R4]
    WQ -.->|Giao tại R2 giữ version mới nhất| RQ
```

Trong [quorum_kv.py](quorum_kv.py):
- `validate_quorum(n, nr, nw)` kiểm tra cả hai bất đẳng thức Gifford, tính số lượng replica giao nhau tối thiểu (`rw_overlap_min`, `ww_overlap_min`) và ngưỡng chịu lỗi đọc/ghi tối đa ($N - N_R$ và $N - N_W$).
- `QuorumKVStore` quản lý $N$ đối tượng `ReplicaNode` độc lập (hỗ trợ `crash()` và `recover()`). Khi `put(key, value)`, hệ thống đọc phiên bản cao nhất hiện có trong write quorum rồi ghi `(value, version + 1)` lên đủ $N_W$ replica. Khi `get(key)`, hệ thống truy vấn $N_R$ replica và chọn giá trị có số phiên bản cao nhất.

## 4. Đánh đổi hiệu năng và khả năng chịu lỗi (Quorum Trade-offs)

| Cấu hình ($N = 5$) | $N_R$ | $N_W$ | Chịu lỗi đọc ($N - N_R$) | Chịu lỗi ghi ($N - N_W$) | Đặc điểm & đánh đổi |
|---|---:|---:|---:|---:|---|
| Read-Heavy (Fast Reads) | 1 | 5 | 4 | 0 | Đọc cực nhanh (1 replica), nhưng chỉ 1 node sập là không thể ghi. |
| Balanced Majority | 3 | 3 | 2 | 2 | Cân bằng đọc/ghi, chịu được tối đa 2 node sập đồng thời. |
| Write-Heavy | 5 | 3 | 0 | 2 | Cho phép ghi khi có tới 2 node sập, nhưng đọc phải hỏi đủ cả 5 node. |
| INVALID | 2 | 2 | — | — | Vi phạm $N_R + N_W \le 5$ và $N_W \le 2.5$, dẫn đến đọc dữ liệu cũ (*stale read*) và *split-brain*. |

## 5. Kết quả thực nghiệm và ảnh chụp màn hình

[demo.py](demo.py) chạy 4 kịch bản kiểm chứng (log đầy đủ tại [demo_trace.txt](results/demo_trace.txt)):

1. **Kiểm tra bất đẳng thức Gifford:** Phân loại chính xác 3 cấu hình hợp lệ và 2 cấu hình vi phạm Rule 1 / Rule 2.

![Kiểm tra bất đẳng thức Gifford](screenshots/01_quorum_validation.png)

2. **Mô phỏng Read-Heavy, Balanced Majority, Write-Heavy & Invalid Quorum:** Chứng minh chịu lỗi 2 node ở Balanced Majority (`R2` làm cầu nối trả về `250 (v2)`), từ chối thao tác khi vượt ngưỡng chịu lỗi, và tái hiện lỗi đọc dữ liệu cũ `[STALE!]` khi chạy cấu hình `(5, 2, 2)` ở chế độ `strict=False`.

![Mô phỏng các kịch bản Quorum và chịu lỗi](screenshots/02_quorum_scenarios.png)

## 6. Kiểm thử

[9 unit tests](test_lab06.py) kiểm tra đầy đủ: kiểm chứng các cấu hình hợp lệ/không hợp lệ (bao gồm biên $N$ chẵn), giới hạn tham số, từ chối cấu hình sai ở chế độ `strict=True`, hành vi Read-Heavy, Balanced Majority khi crash/recover luân phiên, Write-Heavy, và tái hiện stale read ở `(5, 2, 2)`. Tất cả đều PASS ([unit_tests.txt](results/unit_tests.txt) · [Workflow macOS](.github/workflows/macos.yml)).

![Kết quả unit tests](screenshots/03_unit_tests.png)

## 7. Đối chiếu Rubric chấm điểm

| Tiêu chí Rubric | Trọng số | Phần cài đặt tương ứng |
|---|---:|---|
| Gifford Quorum Inequality Validation | 45% | `validate_quorum` và `QuorumValidationResult` trong [quorum_kv.py](quorum_kv.py) |
| Read/Write Configuration Tests | 35% | Các kịch bản Read-Heavy, Balanced, Write-Heavy, Crash-Tolerance trong [demo.py](demo.py) và [test_lab06.py](test_lab06.py) |
| Documentation & Trace Output | 20% | Bảng đánh đổi quorum, log [demo_trace.txt](results/demo_trace.txt), ảnh chụp và [README.md](README.md) |
