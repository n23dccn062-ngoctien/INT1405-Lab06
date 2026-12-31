# BÀI TẬP 06 – QUORUM-BASED KEY-VALUE STORE (VOTING RULES)

## 1. Thông tin chung

| Mục | Thông tin |
|---|---|
| Trường | Học viện Công nghệ Bưu chính Viễn thông – Phân viện Thành phố Hồ Chí Minh |
| Khoa | Công nghệ Thông tin 2 |
| Học phần | INT1405 – Hệ thống Phân tán (Nhóm 2) |
| Giảng viên hướng dẫn | Lê Hà Thanh |
| Họ và tên | Trần Ngọc Tiến |
| Mã sinh viên | N23DCCN062 |
| Lớp | D23CQCNPM01-N |
| Email trường | n23dccn062@student.ptithcm.edu.vn |

## 2. Mô tả bài tập

### Đề bài gốc

> Lecture 06, slide 37–38, *Quorum-Based Key-Value Store (Voting Rules)*
>
> Architecture & Core Technical Task:
> Implement and validate Gifford's quorum inequalities (`NR + NW > N` and `NW > N/2`) across simulated read/write configs.
>
> Key Deliverables:
> - Quorum validator script.
> - Read-heavy vs. balanced test cases.
> - Console trace.
>
> 1. Cài đặt bộ kiểm chứng hai bất đẳng thức bỏ phiếu của Gifford trên `N` bản sao (`NR + NW > N` và `NW > N/2`).
> 2. Thử nghiệm các cấu hình thiên về đọc (*Read-Heavy*), cân bằng (*Balanced*), thiên về ghi (*Write-Heavy*) và kịch bản chịu lỗi khi các node gặp sự cố (*crash-tolerance*).

### Diễn giải và mục tiêu

Trong hệ thống lưu trữ nhân bản có `N` bản sao (mặc định `N = 5`: `R0..R4`), thay vì ép mọi thao tác ghi phải cập nhật toàn bộ `N` máy chủ, giao thức bỏ phiếu quorum của Gifford chỉ yêu cầu đạt đủ chữ ký từ `NW` bản sao khi ghi và hỏi `NR` bản sao khi đọc. Mục tiêu của bài thực hành là kiểm chứng hai bất đẳng thức giúp đảm bảo đọc luôn thấy phiên bản mới nhất, không bị ghi tách đôi, đồng thời quan sát sự đánh đổi trực tiếp giữa tốc độ đọc/ghi với ngưỡng chịu lỗi khi node sập.

## 3. Cơ sở lý thuyết

| Khái niệm | Ý nghĩa trong bài |
|---|---|
| Read-Write Overlap (`NR + NW > N`) | Bất kỳ tập đọc kích thước `NR` và tập ghi kích thước `NW` nào cũng giao nhau ít nhất `NR + NW - N >= 1` bản sao đang giữ giá trị mới nhất. |
| Write-Write Overlap (`NW > N/2`) | Hai tập ghi bất kỳ đều giao nhau ít nhất `2 * NW - N >= 1` bản sao, đảm bảo số phiên bản tăng tuần tự và ngăn ghi phân nhánh (*split-brain*). |
| Versioned Reads & Writes | Mỗi giá trị lưu kèm số nguyên `version`; lệnh `PUT` đọc `max(version)` trong tập `NW` rồi ghi `version + 1`; lệnh `GET` chọn giá trị có `version` cao nhất trong tập `NR`. |
| Crash-Tolerance Bounds | Hệ thống chịu được tối đa `N - NR` bản sao hỏng khi đọc và `N - NW` bản sao hỏng khi ghi. |
| Stale Read Anomaly | Nếu vi phạm `NR + NW > N`, tập đọc và tập ghi có thể tách rời hoàn toàn, khiến client đọc nhầm dữ liệu phiên bản cũ. |

## 4. Thiết kế kiến trúc hệ thống

### Sơ đồ kiến trúc

```mermaid
flowchart LR
    C[Client] -->|validate_quorum| V{NR + NW > N<br/>và NW > N/2?}
    V -->|Không hợp lệ| ERR[QuorumError]
    V -->|Hợp lệ| KV[QuorumKVStore]
    KV -->|PUT: chọn NW replica| WQ[R0, R1, R2]
    KV -->|GET: chọn NR replica| RQ[R2, R3, R4]
    WQ -.->|Giao tại R2 giữ version mới nhất| RQ
```

### Trình tự ghi và đọc khi 2 bản sao gặp sự cố (`N=5, NR=3, NW=3`)

```mermaid
sequenceDiagram
    participant C as Client
    participant WQ as Write Quorum (R0, R1, R2)
    participant RQ as Read Quorum (R2, R3, R4)
    C->>WQ: PUT balance=250
    WQ-->>C: Ghi v2 lên R0, R1, R2
    Note over WQ: R0 và R1 gặp sự cố (crash)
    C->>RQ: GET balance
    RQ-->>C: R2 trả v2=250, R3/R4 trả v0 -> Chọn 250 (v2)
```

| Thành phần | Mã nguồn | Trách nhiệm |
|---|---|---|
| Kiểm tra bất đẳng thức | `quorum_kv.py` (`validate_quorum`, `QuorumValidationResult`) | Kiểm tra biên `1 <= NR, NW <= N`, đánh giá Rule 1 & Rule 2, tính `rw_overlap_min`, `ww_overlap_min`, `max_read_failures` và `max_write_failures`. |
| Bản sao lưu trữ | `ReplicaNode` | Lưu bản ghi có phiên bản (`VersionedValue`), hỗ trợ `crash()` và `recover()` để mô phỏng mất kết nối và khôi phục node. |
| Kho Key-Value Quorum | `QuorumKVStore` | Chọn tập `NW`/`NR` bản sao còn sống, thực thi `put()`/`get()`, cảnh báo `[STALE!]` khi chạy ở chế độ `strict=False`. |
| Minh họa và kiểm thử | `demo.py`, `test_lab06.py` | Chạy năm phần demo và kiểm tra cấu hình, giao giữa các tập phiếu, đọc/ghi khi replica gặp sự cố. |

## 5. Phân tích các cấu hình và đánh đổi (`N = 5`)

| Cấu hình | NR | NW | Giao R–W tối thiểu | Giao W–W tối thiểu | Chịu lỗi đọc | Chịu lỗi ghi | Đánh đổi thực tế |
|---|---:|---:|---:|---:|---:|---:|---|
| Read-Heavy (Fast Reads) | 1 | 5 | 1 | 5 | 4 | 0 | Đọc cực nhanh (1 node) và chịu được 4 node sập khi đọc, nhưng chỉ 1 node sập là không thể ghi. |
| Balanced Majority | 3 | 3 | 1 | 1 | 2 | 2 | Cân bằng chi phí đọc/ghi và chịu tối đa 2 node sập đồng thời cho cả hai chiều. |
| Write-Heavy (Min NW) | 5 | 3 | 3 | 1 | 0 | 2 | Đạt ngưỡng `NW` nhỏ nhất thỏa `NW > 2.5`, chịu 2 node sập khi ghi nhưng đọc phải đủ 5 node. |
| INVALID `(5, 2, 2)` | 2 | 2 | 0 | 0 | — | — | Vi phạm cả hai quy tắc: có thể ghi `v2` vào `{R0, R1}` và đọc ra `v1` cũ ở `{R2, R3}`. |
| INVALID `(5, 4, 2)` | 4 | 2 | 1 | 0 | — | — | Thỏa `4 + 2 > 5` nhưng vi phạm `NW = 2 <= 2.5`, dễ xảy ra hai thao tác ghi xung đột song song. |

## 6. Công nghệ sử dụng

- **Python 3.10+ (thư viện chuẩn):** `dataclasses`, `unittest`.
- **GitHub Actions:** Chạy demo và unittest với Python 3.12 trên Ubuntu qua `.github/workflows/macos.yml`.

## 7. Cấu trúc thư mục

```text
INT1405-Lab06/
├── quorum_kv.py             # validate_quorum, ReplicaNode và QuorumKVStore
├── demo.py                  # Chạy 11 kịch bản kiểm tra cấu hình, chịu lỗi và biên quorum
├── test_lab06.py            # 12 kiểm thử bất đẳng thức và chịu lỗi
├── results/
│   ├── demo_trace.txt       # Nhật ký đầu ra của demo.py
│   └── unit_tests.txt       # Nhật ký chạy 12 kiểm thử
├── screenshots/             # 6 ảnh chụp kết quả trong terminal
├── .github/workflows/macos.yml
└── README.md
```

## 8. Hướng dẫn cài đặt

Cài đặt [Python 3.10 trở lên](https://www.python.org/downloads/). Chương trình chỉ dùng thư viện chuẩn nên không cần cài gói ngoài.

```sh
git clone https://github.com/n23dccn062-ngoctien/INT1405-Lab06.git
cd INT1405-Lab06
```

## 9. Hướng dẫn chạy chương trình

| Mục đích | Windows | macOS và Linux |
|---|---|---|
| Chạy toàn bộ mô phỏng | `py demo.py` | `python3 demo.py` |
| Chạy kiểm thử | `py -m unittest -v` | `python3 -m unittest -v` |

## 10. Kết quả thực nghiệm

### Kiểm tra bất đẳng thức Gifford

`validate_quorum` đánh giá 5 cấu hình trên `N = 5`, chỉ rõ cấu hình nào đạt, cấu hình nào vi phạm Rule 1 hoặc Rule 2 cùng ngưỡng chịu lỗi tương ứng.

![Kiểm tra bất đẳng thức Gifford](screenshots/01_quorum_validation.png)

### Thử nghiệm Read-Heavy, Balanced Majority, Write-Heavy và cấu hình sai

- **Read-Heavy `(5, 1, 5)`:** Ghi `'v1-init'` lên cả 5 node. Sau khi tắt `R0`, lệnh `GET` từ một node `[R1]` vẫn thành công, trong khi `PUT` bị từ chối với lỗi `need 5 alive replicas, only 4/5 available`.
- **Balanced Majority `(5, 3, 3)`:** Ghi `balance=250 (v2)` vào `['R0', 'R1', 'R2']`, tắt `R0` và `R1`. Lệnh `GET` trên `['R2', 'R3', 'R4']` nhận được `('R2', 2, 250)`, chọn đúng `250 (v2)`. Khi tắt thêm `R2` (còn 2/5 node), hệ thống từ chối đọc vì vượt quá ngưỡng chịu lỗi `N - NR = 2`.
- **Write-Heavy `(5, 5, 3)` vs. Invalid `(5, 2, 2)`:** Tắt `R3, R4`, Write-Heavy vẫn ghi được `tx='commit-2' (v2)`. Chế độ `strict=True` chặn cấu hình `(5, 2, 2)`; khi bật `strict=False`, ghi `'new-v2'` vào `['R0', 'R1']` rồi đọc ở `['R2', 'R3']` trả về `'old-v1' (v1) [STALE! latest is v2='new-v2']`.

![Kết quả mô phỏng các kịch bản Quorum](screenshots/02_quorum_scenarios.png)

### Một replica chỉ được tính một phiếu

Ở cấu hình `(N, NR, NW) = (5, 5, 3)`, yêu cầu ghi vào `[0, 0, 1]` chỉ có hai replica phân biệt. Chương trình từ chối yêu cầu này và cả danh sách có ID âm trước khi cập nhật dữ liệu. Sau khi các replica hoạt động trở lại, lần đọc thu được `commit-2`, phiên bản 2. Kiểm thử còn liệt kê các tập phiếu thực tế với `N = 1..6` và đối chiếu giao nhỏ nhất với kết quả của bộ kiểm tra cho cả 91 cấu hình.

![Một replica chỉ được tính một phiếu](screenshots/04_distinct_votes.png)

Các ảnh chụp terminal hiển thị từng đoạn của [nhật ký demo](results/demo_trace.txt) và [nhật ký kiểm thử](results/unit_tests.txt).

### Cụm N=4, N=7 và ghi phân nhánh (split-brain)

- **Cụm chẵn `N = 4`:** `(4, 3, 2)` vi phạm Rule 2 (`2 <= 2`), còn `(4, 2, 3)` hợp lệ; khi tắt `2/4` node, lệnh ghi bị từ chối nhưng đọc vẫn trả `'even-v1' (v1)`.
- **Cụm lớn `N = 7` với `(7, 3, 5)`:** thỏa `RW_overlap >= 1`, `WW_overlap >= 3`, chịu lỗi `RFT = 4`, `WFT = 2`; khi tắt `3/7` node thì ghi lỗi nhưng đọc vẫn trả `'v2' (v2)`.
- **Ghi phân nhánh trên `(5, 4, 2)`, `strict=False`:** tuy thỏa Rule 1 (`4 + 2 > 5`) nhưng vi phạm Rule 2 (`2 <= 2.5`), nên hai tập ghi rời nhau `[R0, R1]` và `[R2, R3]` cùng ghi phiên bản `v1` (`'branch-A'` và `'branch-B'`).

![Cụm N=4, N=7 và split-brain](screenshots/05_cluster_sizes.png)

### Tiến trình phiên bản, khóa rỗng và kiểm tra đầu vào

- **Tăng phiên bản và replica cũ hồi phục:** ghi `v1` vào `[R0, R1, R2]`, ghi `v2` vào `[R2, R3, R4]`; sau khi `R0` tắt rồi bật lại vẫn giữ `v1`, nhưng đọc trên `[R0, R1, R3]` vẫn chọn đúng `v2` từ `R3`.
- **Write-Heavy `(5, 5, 3)` và khóa chưa tồn tại:** `get('missing')` trả `(None, 0)`; tắt `R0` vẫn ghi được nhưng không đủ 5 node để đọc; bật lại `R0` đọc được `'ok' (v1)`.
- **Kiểm tra tham số:** từ chối kiểu `bool`/`float`, giá trị ngoài biên `[1, N]`, danh sách replica trùng `[1, 1, 2]` và sai số lượng `[0, 1]`.

![Tiến trình phiên bản và kiểm tra tham số](screenshots/06_versions_and_guards.png)

### Kết quả unittest

![Kết quả kiểm thử](screenshots/03_unit_tests.png)

## 11. Kiểm thử và xử lý ngoại lệ

Bộ [12 kiểm thử](test_lab06.py) đã chạy thành công ([log kiểm thử](results/unit_tests.txt) · [Workflow CI](.github/workflows/macos.yml)):

| Mã | Nội dung kiểm thử | Mong đợi | Trạng thái |
|---|---|---|---|
| TC01 | Các cấu hình hợp lệ `(1,5)`, `(3,3)`, `(5,3)`, `(2,4)` với `N=5` | `valid=True`, cả Rule 1 và Rule 2 đều đạt | Đạt |
| TC02 | Cấu hình sai `(5,2,2)`, `(5,4,2)` và biên `N` chẵn `(4,3,2)` | `valid=False`, chỉ đúng quy tắc bị vi phạm | Đạt |
| TC03 | Tham số ngoài biên (`N=0`, `NR=0`, `NR>N`, `NW=0`, `NW>N`) | Ném `ValueError` | Đạt |
| TC04 | Khởi tạo `QuorumKVStore(5, 2, 2, strict=True)` | Ném `QuorumError` | Đạt |
| TC05 | Read-Heavy `(5,1,5)`: tắt 4 node đọc vẫn chạy, tắt 1 node ghi báo lỗi | Đọc trả `('v1', 1)`, ghi ném `QuorumUnavailableError` | Đạt |
| TC06 | Balanced `(5,3,3)`: tắt/phục hồi luân phiên 2 node rồi tắt node thứ 3 | Đọc đúng `200 (v2)` với 3 node sống, lỗi khi còn 2 node | Đạt |
| TC07 | Write-Heavy `(5,5,3)`: tắt 2 node vẫn ghi được, phục hồi mới đọc được | Ghi thành công, đọc lỗi cho tới khi node hồi phục | Đạt |
| TC08 | Cấu hình sai `(5,2,2)` với `strict=False` | Đọc ở tập tách rời trả về dữ liệu cũ `('old', 1)` | Đạt |
| TC09 | Truy vấn khóa chưa tồn tại | Trả về `(None, 0)` | Đạt |
| TC10 | Số phiếu không nguyên hoặc kiểu boolean | Từ chối cấu hình | Đạt |
| TC11 | Danh sách đích trùng hoặc có ID sai | Từ chối cả đọc và ghi, giữ nguyên dữ liệu từng replica | Đạt |
| TC12 | Liệt kê các tập phiếu với N từ 1 đến 6 | Giao R–W, W–W nhỏ nhất và kết luận hợp lệ khớp công thức | Đạt |

*Giới hạn mô phỏng:* Các thao tác đọc/ghi chạy lần lượt; chi phí ở đây tính theo số replica phải tham gia. Các bản sao là đối tượng trong bộ nhớ trên một tiến trình Python, chưa có cơ chế tự sửa bản sao cũ khi đọc (*read repair*) hoặc truyền tin qua socket giữa các máy riêng biệt.

## 12. Kết luận

Thực nghiệm kiểm chứng trực tiếp lý do hai bất đẳng thức của Gifford (`NR + NW > N` và `NW > N/2`) phải đi cùng nhau: chỉ cần thiếu một trong hai, hệ thống có thể đọc phải dữ liệu cũ hoặc phát sinh ghi phân nhánh. Với `N = 5`, mô hình `Read-Heavy (1, 5)` tối ưu cho đọc nhưng không chịu được lỗi ghi nào, trong khi `Balanced Majority (3, 3)` cân bằng chi phí hai chiều và chịu được tối đa 2 node hỏng đồng thời trước khi buộc phải từ chối để giữ tính nhất quán.
