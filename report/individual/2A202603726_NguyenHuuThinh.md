# Lab 19 — Báo cáo kỹ thuật và bằng chứng kiểm thử

## 1. Thông tin

- Họ và tên người học dựa trên tên repo là Nguyễn Hữu Thịnh. MSSV `2A202603726`.
- Track theo đề là K5 · L3/L4 · Track2. Nhóm lớp và mã commit nộp bài chờ người học xác nhận.
- Repo ghi trong cấu hình Git là `K5-L3L4-Track2-DAY19-NguyenHuuThinh-2A202603726-Lakehouse-AI-Data`. [Repo cá nhân](https://github.com/huuthinh812/K5-L3L4-Track2-DAY19-NguyenHuuThinh-2A202603726-Lakehouse-AI-Data)
- Môi trường kiểm thử cuối là Windows, Python `3.12.16`, NumPy `2.0.2` và pytest `8.4.2`.
- Tệp triển khai [lab/src/template.py](../../lab/src/template.py).

## 2. Kết quả kiểm chứng

Các giá trị dưới đây lấy từ lượt chạy với dependency đã ghim. Mỗi milestone được chạy riêng trước khi chạy bộ test tổng hợp.

| Bước             | Kết quả quan sát                                                                                                                                                                        |                                         Kiểm thử |
| ---------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -----------------------------------------------: |
| 0 · Chuẩn bị     | FROZEN khớp `17/17`. Smoke starter chạy hết. Trước khi triển khai, suite có 25 test đạt và 10 test autograder thất bại ở các TODO.                                                      |                                 Baseline 35 test |
| 1 · M1           | Manifest ghim snapshot `1001`. Đọc lịch sử được COD `1.5%` và 8 hash. Latest là `1002` với COD `2.0%` sau khi đọc snapshot cũ.                                                          |                                            2 đạt |
| 2 · M2           | Đọc trực tiếp được 8 dòng và thao tác ghi báo `PermissionError`. Qua catalog đọc được 9 dòng sau khi ghi và con trỏ tiến tới snapshot mới.                                              |                                            1 đạt |
| 3 · M3           | Logical delete ẩn chunk khỏi latest, snapshot cũ đọc được và file còn trên đĩa. Sau expire, catalog báo `KeyError` khi đọc snapshot cũ và file vẫn còn. Cleanup xóa đúng 1 file mồ côi. |                                            2 đạt |
| 4 · M4           | Số lần gọi embedder là `8 → 2 → 8`. Có 18 hàng vector và cả hai kích thước `64d`, `128d`.                                                                                               |                                            2 đạt |
| 5 · M5           | 4 file, quét 1 và bỏ qua 3. Kết quả gồm `CHUNK-COD-01A` và `CHUNK-COD-01B`.                                                                                                             |                                            1 đạt |
| 6 · S1           | Format cuối là `3`, snapshot cũ có 8 dòng, snapshot mới có 7 dòng. Có `_row_id` và sidecar JSON deletion vector.                                                                        |                                            2 đạt |
| 7 · Tự kiểm cuối | Smoke của bản đã triển khai chạy hết. FROZEN `17/17`. Manifest có đủ 7 trường và ghim snapshot `1001`.                                                                                  | 8 core + 20 edge/FROZEN + 2 stretch + 5 tài liệu |
| 8 · Hồ sơ        | Chạy lại toàn suite, kiểm tra notebook, liên kết trong báo cáo và các tệp bằng chứng. `docs/RULES.md` nằm ngoài staging.                                                                |                                           35 đạt |

Bằng chứng gốc gồm [pytest-core.txt](../../lab/results/pytest-core.txt), [pytest-edge.txt](../../lab/results/pytest-edge.txt), [pytest-stretch.txt](../../lab/results/pytest-stretch.txt) và [run_manifest.json](../../lab/results/run_manifest.json).

## 3. Bonus S1 — Nâng bảng từ v2 lên v3

Lượt kiểm sâu chạy trên warehouse tạm và đọc lại cả hai snapshot qua catalog. Snapshot `1001` ở format v2 có 8 dòng và vẫn đọc được `CHUNK-SLA-04B`. Snapshot `1002` ở format v3 có 7 dòng, là snapshot hiện tại và chỉ thiếu chunk đó. Cả 7 dòng còn lại giữ nguyên nội dung và `_row_id` sau thao tác xóa.

Tệp `puffin/dv-*.json` trỏ tới đúng file JSONL còn chứa `CHUNK-SLA-04B` và ghi `deleted_row_ids = [8]`, khớp với `_row_id` của chunk trong dữ liệu gốc. Snapshot v3 áp dụng sidecar khi đọc, còn snapshot v2 tiếp tục đọc tập dòng trước khi xóa. [Log 2 test stretch](../../lab/results/pytest-stretch.txt) · [Hàm thực hiện S1](../../lab/src/template.py)

Trong SQL tham khảo, `AT (VERSION => ...)` tương ứng việc chọn snapshot để đọc, `MERGE INTO` minh họa cập nhật theo khóa và `EXPLAIN` dùng để xem kế hoạch quét. Bài kiểm thử chạy trên engine mô phỏng cục bộ. Phần SQL được đối chiếu theo tài liệu đi kèm. [SQL tham khảo](../../docs/references/duckdb/iceberg_duckdb_reference.sql)

## 4. Các quyết định kỹ thuật đã kiểm chứng

- **Tái lập đầu vào.** M1 đọc lại ID snapshot từ manifest trên đĩa trước khi truy xuất lịch sử. Giá trị con trỏ hiện tại được đọc sau truy vấn để kiểm tra tác động của time travel.
- **Tách quyền ghi và vòng đời dữ liệu.** Catalog cung cấp cơ chế ghi có kiểm phiên bản. Chunk thu hồi nằm trong file riêng để có thể quan sát riêng việc ẩn chunk, hết hạn snapshot và dọn file mồ côi.
- **Giữ vector qua các lần cập nhật.** Khóa `(chunk_hash, model_id, dimension)` cho phép tái dùng dữ liệu khi cấu hình và nội dung giống nhau. Thay đổi dimension tạo bộ vector riêng và giữ nguyên các hàng cũ.
- **Giới hạn mô phỏng.** Warehouse dùng JSON/JSONL, deletion vector là sidecar JSON và embedder dùng hash. Các lượt kiểm thử này xác nhận hành vi của engine Lab 19. [Phạm vi mô phỏng](../../docs/references/README.md)

## 5. Sự cố môi trường và cách xử lý

PowerShell ban đầu thiếu `python` trong `PATH`, nên baseline dùng một runtime sẵn có. Sau đó môi trường riêng trong `.venv/lab19` được tạo bằng Python `3.12.16` và cài đúng hai phiên bản dependency trong `requirements.txt`. Pytest dùng `--basetemp` với thư mục mới cho từng lượt để tránh lỗi quyền của thư mục tạm mặc định trên Windows.

## 6. Đối chiếu rubric và xác nhận của người học

Kết quả kỹ thuật đáp ứng năm checkpoint M1–M5 của thang 100 điểm và hai test bonus S1 của thang +5. Lượt kiểm sâu ở mục 3 cung cấp bằng chứng về snapshot, row ID và sidecar để đối chiếu khi vấn đáp. Điểm chính thức do TA xác nhận. [Rubric](../../docs/RUBRIC.md)

- Điền lớp, xác nhận tên và MSSV, rồi thêm mã commit sau khi có commit dùng để nộp.
- Ghi nhận xét cá nhân về quyết định kỹ thuật có ảnh hưởng nhất và kết quả đối chiếu với rubric.

## 7. AI hỗ trợ và cách tự kiểm tra

**Phần Codex hỗ trợ.** Codex đọc đề và rubric. Codex cũng chạy chương trình để xuất manifest, lưu nguyên output pytest. Các kết quả đã ghi ở trên là từ lượt chạy do tôi thực hiện.

**Cách người học tự kiểm tra.** Từ thư mục gốc, chạy các lệnh sau bằng PowerShell. Thư mục tạm riêng tránh lỗi quyền của pytest trên Windows.

```powershell
$labPython = '.\.venv\lab19\Scripts\python.exe'
$labTestTemp = Join-Path ([IO.Path]::GetTempPath()) ('lab19-selfcheck-' + [guid]::NewGuid().ToString('N'))
& $labPython lab/tools/check_frozen.py
& $labPython lab/src/template.py
& $labPython lab/tools/test_lab.py -q --basetemp $labTestTemp
Get-Content -LiteralPath lab/results/run_manifest.json
```

1. Kiểm tra FROZEN báo `17/17`, smoke chạy hết và pytest báo `35 passed`. Đối chiếu riêng 8 test core, 20 test edge/FROZEN và 2 test stretch với ba log đã lưu. 5 test còn lại kiểm tra tài liệu.
2. Đọc `run_manifest.json` và đối chiếu snapshot `1001` với M1. Kiểm tra code đọc snapshot này từ file manifest và latest vẫn là `1002`.
3. Đối chiếu M3 theo thứ tự delete, expire và cleanup. Với M4, giải thích số lần gọi `8 → 2 → 8` bằng khóa `(chunk_hash, model_id, dimension)`. Với S1, kiểm tra tại sao sidecar chứa row ID `8` và snapshot v2 vẫn đọc được dòng tương ứng.
4. Sau khi tự chạy, ghi ngày chạy, môi trường, mã commit nếu có, số test đạt và phần còn vướng. Phần xác nhận này dành cho kết quả người học trực tiếp quan sát.

Tài liệu đối chiếu trong repo gồm [Student Guide](../../docs/student_guide.md), [Rubric](../../docs/RUBRIC.md) và [Hướng dẫn nộp](../../docs/SUBMISSION.md).
