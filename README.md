# Lab 06 · Lưu trữ Key-Value dùng cơ chế Quorum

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

Lecture 06, slide 37–38 (*Quorum-Based Key-Value Store — Voting Rules*). Cài đặt chương trình kiểm tra và mô phỏng hệ thống lưu trữ Key-Value có N bản sao (mặc định N = 5) dựa trên hai bất đẳng thức bỏ phiếu của Gifford:

1. `NR + NW > N` để tập đọc và tập ghi luôn giao nhau ít nhất một bản sao đang giữ phiên bản mới nhất.
2. `NW > N / 2` để hai thao tác ghi khác nhau không thể chạy trên hai tập tách rời, tránh ghi phân nhánh (*split-brain*).
3. Thử nghiệm các cấu hình thiên về đọc, cân bằng, thiên về ghi, trường hợp cấu hình sai và tình huống các replica gặp sự cố.

## 2. Cài đặt và chạy thử

Cài [Python 3.10 trở lên](https://www.python.org/downloads/). Chương trình dùng thư viện chuẩn của Python.

```sh
git clone https://github.com/n23dccn062-ngoctien/INT1405-Lab06.git
cd INT1405-Lab06
```

| Mục đích | Windows | macOS và Linux |
|---|---|---|
| Chạy mô phỏng | `py demo.py` | `python3 demo.py` |
| Chạy kiểm thử | `py -m unittest -v` | `python3 -m unittest -v` |

## 3. Cách em thiết kế bộ kiểm tra và kho lưu trữ

```mermaid
flowchart LR
    C[Client] -->|Kiểm tra cấu hình| V{NR + NW > N<br/>và NW > N/2?}
    V -->|Sai| ERR[Báo QuorumError]
    V -->|Đúng| KV[QuorumKVStore]
    KV -->|Ghi trên NW bản sao| WQ[R0, R1, R2]
    KV -->|Đọc trên NR bản sao| RQ[R2, R3, R4]
    WQ -.->|Giao tại R2 giữ version mới nhất| RQ
```

Trong [quorum_kv.py](quorum_kv.py), hàm `validate_quorum(n, nr, nw)` kiểm tra cả hai điều kiện của Gifford rồi trả về số bản sao giao nhau tối thiểu cùng giới hạn chịu lỗi đọc (`N - NR`) và lỗi ghi (`N - NW`).

Lớp `QuorumKVStore` quản lý danh sách các `ReplicaNode` (`R0` đến `R4`). Mỗi lần `put`, hệ thống đọc phiên bản lớn nhất hiện có trong `NW` bản sao đang hoạt động rồi ghi phiên bản kế tiếp (`version + 1`) lên đủ `NW` node đó. Khi `get`, hệ thống hỏi `NR` node và chọn giá trị có số phiên bản cao nhất. Ở chế độ `strict=True`, cấu hình không hợp lệ bị chặn ngay lúc khởi tạo; chế độ `strict=False` cho phép chạy thử cấu hình sai để quan sát lỗi đọc dữ liệu cũ.

## 4. Đánh đổi giữa các cấu hình với N = 5

| Cấu hình | NR | NW | Chịu lỗi đọc | Chịu lỗi ghi | Nhận xét thực tế |
|---|---:|---:|---:|---:|---|
| Thiên về đọc | 1 | 5 | 4 | 0 | Đọc chỉ cần hỏi 1 bản sao nên rất nhanh, nhưng chỉ cần 1 node tắt là không thể ghi mới. |
| Đa số cân bằng | 3 | 3 | 2 | 2 | Chịu được tối đa 2 bản sao ngừng hoạt động mà cả đọc lẫn ghi vẫn chạy bình thường. |
| Thiên về ghi | 5 | 3 | 0 | 2 | Vẫn ghi được khi mất 2 node, đổi lại lúc đọc phải hỏi đủ cả 5 node. |
| Cấu hình sai | 2 | 2 | — | — | `2 + 2 <= 5` và `2 <= 2.5` nên tập đọc và tập ghi có thể không giao nhau, dễ đọc nhầm dữ liệu cũ. |

Qua các lần thử, em thấy chọn `NR` và `NW` là bài toán đánh đổi trực tiếp giữa tốc độ/khả năng chịu lỗi của thao tác đọc với thao tác ghi; tăng khả năng chịu lỗi cho chiều này sẽ làm hẹp ngưỡng chịu lỗi ở chiều còn lại nếu tổng `N` không đổi.

## 5. Kết quả chạy thử

Chạy [demo.py](demo.py) cho thấy đủ 4 kịch bản (log đầy đủ ở [demo_trace.txt](results/demo_trace.txt)):

1. Hàm kiểm tra phân biệt đúng 3 cấu hình hợp lệ `(1,5)`, `(3,3)`, `(5,3)` và 2 cấu hình vi phạm `(2,2)`, `(4,2)`.

![Kiểm tra bất đẳng thức Gifford](screenshots/01_quorum_validation.png)

2. Ở cấu hình `(5, 1, 5)`, sau khi tắt `R0` thì `GET` từ `R1` vẫn trả về `'v1-init'`, còn `PUT` bị từ chối vì thiếu `5/5` node. Với `(5, 3, 3)`, em ghi `250 (v2)` vào `R0, R1, R2`, tắt cả `R0` và `R1`, client đọc từ `R2, R3, R4` vẫn nhận đúng `250 (v2)` nhờ giao điểm tại `R2`; khi tắt thêm `R2`, thao tác đọc bị chặn đúng theo ngưỡng chịu lỗi. Cuối cùng với `(5, 2, 2)` chạy `strict=False`, bản ghi mới ghi lên `R0, R1` khiến khi đọc từ `R2, R3` hệ thống trả về dữ liệu cũ `'old-v1' (v1)`.

![Kết quả các kịch bản quorum](screenshots/02_quorum_scenarios.png)

## 6. Kiểm thử và phạm vi mô phỏng

Em viết [9 kiểm thử](test_lab06.py) kiểm tra các điều kiện biên (kể cả khi `N` chẵn như `N = 4, NW = 2`), chặn cấu hình sai, crash/recover luân phiên trên từng bản sao và tái hiện lỗi đọc dữ liệu cũ ở cấu hình `(5, 2, 2)`. Toàn bộ đều đạt trên Windows ([unit_tests.txt](results/unit_tests.txt) · [Workflow macOS](.github/workflows/macos.yml)).

![Kết quả kiểm thử](screenshots/03_unit_tests.png)

Các bản sao hiện được mô phỏng bằng đối tượng trong bộ nhớ nên không có bước đồng bộ nền giữa các lần ghi và dữ liệu sẽ mất khi chương trình kết thúc.
