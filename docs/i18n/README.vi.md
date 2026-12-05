# harness-audit

[English](../../README.md) · **Tiếng Việt**

[![CI](https://github.com/xuan-tu-ai/harness-audit/actions/workflows/ci.yml/badge.svg)](https://github.com/xuan-tu-ai/harness-audit/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)

<sub>Bản dịch có thể cập nhật chậm hơn bản tiếng Anh. Khi hai bản khác nhau, bản tiếng Anh là bản chuẩn.</sub>

**Thay đổi harness vừa rồi có thật sự làm agent tốt hơn không?** `harness-audit` nhận các lần chạy của hai
phiên bản harness của agent (A = trước, B = sau) và đưa ra kết luận cho từng tiêu chí trong bốn tiêu chí mà một
cải thiện được công bố phải dựa vào: **Selection, Activation, Attribution, Improvement**. Mỗi kết luận là
`PASS`, `PARTIAL`, `FAIL` hoặc `UNKNOWN`, kèm lý do và các con số phía sau.

Công cụ có sẵn một ứng dụng web chạy trên máy bạn: chọn bộ task và model, xem chi phí trước khi tiêu đồng nào,
theo dõi các lần chạy, và đọc kết quả bằng lời dễ hiểu, phần thống kê chỉ cách một cú nhấp.

Bốn tiêu chí được định nghĩa ở §6 của báo cáo kỹ thuật *Harness Self-Evolution: Theory, Algorithms, Evaluation, Applications, and Impact*
(Wei và cộng sự, 2026, [OpenReview](https://openreview.net/pdf?id=m5jsFGXUM2)), tài liệu đi kèm bản preprint *Self-Evolving Agent Harness*
([arXiv:2610.18813](https://arxiv.org/abs/2610.18813)), nơi đưa ra cổng chấp nhận (Eq. 8). Thang chấm bằng chứng lấy
từ repository [zgcagi/Harness-RSI](https://github.com/zgcagi/Harness-RSI) (CC BY 4.0). harness-audit là một bản hiện thực
độc lập; xem [Ghi công](#ghi-cong).

![Ứng dụng web harness-audit: kết quả một thí nghiệm bằng lời dễ hiểu, điểm A và B, chi phí và bốn tiêu chí](../assets/ui-detail.png)

<sub>Ảnh chụp một **thí nghiệm mẫu dựng từ dữ liệu tổng hợp** (nút "Load demo data" trong ứng dụng), không phải
kết quả thật. Kết quả từ các lần chạy thật: xem [Kết quả chạy thử thực tế](#ket-qua-thuc-te).</sub>

## Vì sao cần

Bài báo đã rà soát 93 so sánh cải thiện harness được công bố. Phần lớn có bằng chứng về việc tách tập đánh giá
sạch, nhưng rất ít cho thấy bản cập nhật thực sự chạy trong các lần được chấm điểm, hay mức tăng vượt được độ
dao động giữa các lần chạy và phần tính toán bỏ thêm:

| Tiêu chí | Đạt | Một phần | Không đạt |
|---|---:|---:|---:|
| Selection | 43 | 16 | 34 |
| Activation | 8 | 85 | 0 |
| Attribution | 10 | 82 | 1 |
| Improvement | 53 | 18 | 22 |

<sub>Nguồn: Harness-RSI [`docs/reported-evidence.md`](https://github.com/zgcagi/Harness-RSI/blob/main/docs/reported-evidence.md)
(bản chụp ngày 2026-10-17), CC BY 4.0. Không so sánh nào trong 93 đạt đủ cả bốn.</sub>

harness-audit biến các bước kiểm tra đó thành việc làm thường xuyên cho chính các thay đổi harness của bạn,
trong ứng dụng web, trong terminal hoặc trong CI.

## Bắt đầu nhanh

Bạn cần Python 3.10 trở lên. [pipx](https://pipx.pypa.io) hoặc [uv](https://docs.astral.sh/uv/) cài harness-audit
vào một môi trường riêng. Công cụ chưa có trên PyPI, nên cài thẳng từ GitHub:

```bash
pipx install "harness-audit[claude] @ git+https://github.com/xuan-tu-ai/harness-audit"
```

```bash
harness-audit ui
```

Hoặc chạy một lần mà không cần cài:

```bash
uvx --from "harness-audit[claude] @ git+https://github.com/xuan-tu-ai/harness-audit" harness-audit ui
```

`harness-audit ui` mở ứng dụng trong trình duyệt tại `http://127.0.0.1:37800`. Màn hình đầu tiên dẫn bạn qua
ba bước:

1. **Kiểm tra máy**: Python, Claude Agent SDK và CLI, biến môi trường chứa API key, Docker, git, dung lượng đĩa.
   Mỗi vấn đề đi kèm lệnh để sửa.
2. **Tải dữ liệu mẫu**: ba thí nghiệm dựng từ dữ liệu tổng hợp, để xem một kết quả trông thế nào. Miễn phí.
3. **Thí nghiệm mới**: chạy harness A và B trên một bộ task thật. Bạn thấy chi phí ước tính và đặt mức trần
   cứng trước khi tiêu bất cứ đồng nào.

Chạy thật cần một Anthropic API key trong biến môi trường (`export ANTHROPIC_API_KEY=...` trong chính terminal
dùng để mở `harness-audit ui`). Các bộ task SkillsBench cần thêm Docker.

### Hoặc dùng trong terminal

```bash
harness-audit synth --scenario double_tokens --out demo
```

```bash
harness-audit audit demo/runs.jsonl --manifest demo/manifest.yaml --out demo/report
```

Lệnh cuối in ra bốn kết luận và ghi `demo/report/report.html`, `report.md` và `audit.json`.
`harness-audit synth --scenario list` liệt kê các kịch bản tổng hợp khác, mỗi kịch bản cài sẵn một lỗi.

## Ứng dụng web

| | |
|---|---|
| ![Danh sách thí nghiệm](../assets/ui-list.png) | **Thí nghiệm.** Mỗi thí nghiệm một thẻ: kết quả trong một câu, khoảng tin cậy 95%, chi phí và bốn tiêu chí. Thí nghiệm đang chạy hiện tiến độ trực tiếp. |
| ![Thí nghiệm mới, bước 1/4](../assets/ui-new.png) | **Thí nghiệm mới.** Bốn bước: bộ task, model, quy mô và ngân sách, xem lại. Nên bắt đầu bằng *chạy thử nhanh* (vài task) để kiểm tra thiết lập với vài xu, rồi mới chạy cả bộ. |
| ![So sánh ba thí nghiệm](../assets/ui-compare.png) | **So sánh.** Đặt các thí nghiệm cạnh nhau: chênh lệch B − A kèm khoảng tin cậy của từng thí nghiệm, và các task chung. |

Trên trang của một thí nghiệm:

- **Kết quả**: "B tốt hơn A 12 điểm", kèm khoảng mà chênh lệch thật nhiều khả năng nằm trong, tỷ lệ B thực sự
  nạp và dùng thay đổi, và chi phí của B so với A. Khi một tiêu chí không đạt rõ ràng, một cảnh báo nói rằng
  mức tăng có thể không đến từ thay đổi.
- **Bốn tiêu chí**: mỗi tiêu chí bằng lời dễ hiểu, rồi từng bước kiểm tra phía sau và lý do đạt hay không đạt.
- **Theo từng task** và **Các lần chạy**: điểm A và B theo từng task; bấm vào một lần chạy để xem trace (các
  tool đã gọi, có nạp và dùng thay đổi không) và kết quả của bộ chấm.
- **Báo cáo đầy đủ**: chính báo cáo HTML mà lệnh trong terminal tạo ra.

Ứng dụng có tiếng Anh và tiếng Việt (Cài đặt → Ngôn ngữ), giao diện sáng và tối.

### Kiểm soát chi phí

Không có gì bị tính tiền cho đến khi bạn bấm **Bắt đầu chạy**. Trước đó bạn thấy số lần chạy dự kiến, bao nhiêu
lần đã có trong cache (miễn phí), chi phí thông thường và chi phí xấu nhất, và bạn đặt mức tối đa. Một lần chạy
có thể vượt mức tối đa sẽ không được bắt đầu, và mỗi lần chạy có mức trần riêng. **Dừng** kết thúc ngay và xoá
các container của nó. Khi chạy lại một thí nghiệm, các lần chạy đã có trong cache được dùng lại.

### Dữ liệu và key của bạn

- Mọi thứ nằm trên máy bạn, trong `~/.harness-audit/` (đổi bằng `--home` hoặc `HARNESS_AUDIT_HOME`):
  `experiments/` (mỗi thí nghiệm một thư mục, gồm các lần chạy, báo cáo và log), `tasks/` (task SkillsBench đã
  tải), `cache/` (các lần chạy đã xong, dùng lại miễn phí).
- Ứng dụng không bao giờ hỏi, lưu hay hiển thị API key. Bạn chọn biến môi trường mà lần chạy sẽ đọc (mặc định
  `ANTHROPIC_API_KEY`), và ứng dụng chỉ cho biết biến đó đã được đặt hay chưa.
- Server chỉ lắng nghe trên `127.0.0.1`. Địa chỉ nó in ra có một token phiên ngẫu nhiên; request không có
  token, hoặc đến từ trang web khác, đều bị từ chối.
- **Cài đặt → Thêm thư mục kết quả** thêm các lần chạy làm ở nơi khác (bất kỳ thư mục nào có `runs.jsonl` và
  `manifest.yaml`). Khi mở từ một bản clone của repository này, ứng dụng còn liệt kê các thí nghiệm đã công bố
  trong [`results/`](../../results/) với nhãn **Published**.

### Xử lý sự cố

Mở **Kiểm tra máy** trong ứng dụng trước tiên. Các trường hợp hay gặp:

| Vấn đề | Cách sửa |
|---|---|
| "No API key variable is set" | `export ANTHROPIC_API_KEY=...` trong cùng terminal, rồi mở lại `harness-audit ui`. Key nằm trong biến khác (ví dụ `CLAUDE_API_KEY`) cũng được: chọn biến đó ở bước 2 của Thí nghiệm mới. |
| SkillsBench cần Docker | Mở Docker Desktop, hoặc `sudo systemctl start docker` trên Linux. |
| Cổng 37800 đã bị dùng | Ứng dụng tự dùng cổng trống kế tiếp và in ra. Hoặc truyền `--port`. |
| Trình duyệt không tự mở | Chép địa chỉ mà `harness-audit ui` in ra (cả phần `?token=`) vào trình duyệt. |
| Các lần chạy Polyglot không được cách ly | Cách ly lần chạy khỏi test ẩn và mạng cần Linux; trên macOS và Windows ứng dụng báo điều này ngay trên thẻ của bộ task. |

## Bốn tiêu chí

Đơn vị kiểm tra là một **so sánh chính**: nhánh B so với nhánh A trên tập `report`. Một kết luận về một so sánh
không được mượn bằng chứng từ model, benchmark hay thí nghiệm khác.

Trong ứng dụng, bốn tiêu chí mang tên: Selection = *Chọn lựa công bằng*, Activation = *Thực sự được dùng*,
Attribution = *Lợi ích đến từ thay đổi*, Improvement = *Cải thiện thật*.

| Tiêu chí | Câu hỏi | harness-audit kiểm tra |
|---|---|---|
| **Selection** | Con số công bố là đo được, hay được chọn ra? | Task của tập report không trùng với task đã đề xuất bản cập nhật và task dùng để chấp nhận nó (theo id và hash nội dung); tập report không được dùng để chọn vòng hay cấu hình và không bị dùng lại; cổng chấp nhận của bài báo `Δ̂ + sqrt(2·ln(K·T/δ)/m) < 0` trên task mới, với `m` đếm theo **task**, không theo seed; **toàn vẹn của bộ chấm**: bộ chấm nằm ngoài tầm với của agent (evaluator không đổi sau mỗi lần chạy, không có tool call nào trong trace chạm vào test ẩn). |
| **Activation** | Bản cập nhật có thực sự hoạt động trong các lần chạy được chấm? | Với từng artifact thay đổi, ba tỷ lệ của báo cáo (Eq. 11) trên các lần chạy B được chấm mà bản cập nhật áp dụng (`applies_to`, khai báo trước): **load** và **reach** trên các lần chạy đó, **carry** trên các lần đã nạp (hướng dẫn) hoặc đã chạm tới (code). Với skill hoặc prompt, carried nghĩa là quá trình chạy **tuân theo** nó, đọc theo một rubric các bước của nó (xem [Tuân thủ](#tuan-thu)). Tỷ lệ không có mẫu số được hiện là không xác định kèm số đếm, không bao giờ là 0. Chênh lệch điểm khi bản cập nhật được kích hoạt và khi không. |
| **Attribution** | Mức tăng đến từ bản cập nhật, hay từ nhiễu, từ tính toán bỏ thêm, hay từ bộ chấm? | Cùng evaluator và model, kể cả **phiên bản model thực sự phục vụ** (A và B khác snapshot thì FAIL), thiết lập giải mã và runtime; hai nhánh chỉ khác nhau ở các artifact đã khai báo; ngân sách suy luận (output token, lượt, tool call, **số lần gọi model** kể cả sub-agent và verifier, **số lần thử**) nằm trong một tỷ lệ so với A; **chi phí tìm kiếm** ghi riêng khỏi các lần chạy được chấm; bootstrap ghép cặp theo task và kiểm định hoán vị đổi dấu; Δ so với dải nhiễu A/A. |
| **Improvement** | Mức tăng lan tới đâu? | Khoảng cách giữa task report và task đã tạo ra bản cập nhật; mức tăng trên các nhóm task không tham gia tạo bản cập nhật; không thụt lùi trên tập retention quá ngưỡng bạn đặt. |

> **Activation** — "*Available*: the artifact entered the run. *Reached*: the changed path executed.
> *Carried*: its effect reached the intended downstream use." — Harness-RSI, `docs/evidence-criteria.md`
> <br>(Tạm dịch: *Có mặt*: artifact đã vào lần chạy. *Chạm tới*: đoạn đã thay đổi được thực thi. *Truyền tới*:
> tác động của nó đến được nơi sử dụng dự kiến.)
>
> **Attribution** — "Full evidence requires three conditions: isolate the update, control inference
> resources, and show a margin beyond measured execution variation." — *ibid.*
> <br>(Tạm dịch: Bằng chứng đầy đủ cần ba điều kiện: tách riêng bản cập nhật, kiểm soát tài nguyên suy luận, và
> cho thấy một khoảng cách vượt quá độ dao động đo được giữa các lần chạy.)
>
> "Repeated rollouts reduce execution noise but do not add independent tasks." — Harness-RSI `README.md` §3.2
> <br>(Tạm dịch: Chạy lặp lại giảm nhiễu thực thi nhưng không thêm task độc lập.)

### Kết luận và điểm rubric

Mỗi bước kiểm tra có một trạng thái: `pass`, `warn` (*partial* của rubric), `fail` (*not met*), `skip` (thiếu dữ
liệu) hoặc `note` (một ghi chú tham khảo, không làm đổi kết luận). Một tiêu chí là `FAIL` nếu có bước nào fail,
`PARTIAL` nếu có bước nào warn hoặc một bước bắt buộc thiếu dữ liệu, `UNKNOWN` nếu không đánh giá được gì, còn lại
là `PASS`. Thiếu dữ liệu không bao giờ cho ra `PASS`: các lần chạy không có trace làm Activation thành `UNKNOWN`.

Mỗi tiêu chí còn có một **điểm rubric** (`C/O/N/U`), chỉ tính theo đúng điều kiện của rubric đã công bố.
harness-audit cố ý nghiêm hơn ở bốn chỗ, và báo cáo hiện cả hai:

- Improvement còn đòi mức tăng trên các nhóm task để riêng và không thụt lùi trên retention (rubric chỉ chấm
  khoảng cách task).
- Evaluator hoặc model bị thay đổi là `FAIL` cho Attribution (rubric chấm là partial).
- Cổng chấp nhận và toàn vẹn của bộ chấm (một biện pháp kiểm soát trong Bảng 5 của báo cáo) được báo dưới
  Selection; rubric không chấm hai mục này.

<a id="tuan-thu"></a>

### Tuân thủ: agent có làm theo skill không?

Nạp một skill không có nghĩa là làm theo nó: báo cáo đi kèm dẫn ra hai agent nạp skill với tỷ lệ gần như nhau
(0,961 và 0,957) nhưng làm theo ở mức 0,350 và 0,757. Vì vậy với một skill hoặc prompt, harness-audit hiểu
*carried* là mức tuân thủ một **rubric rút ra từ chính nội dung của nó**, khai báo cạnh harness (`rubrics:` trong
`harness.yaml`, hoặc `rubric:` trên một artifact thay đổi trong manifest):

```yaml
rubrics:
  skills/python-bugfix/SKILL.md:
    - {id: fix, text: "3. Fix the function", tool: "Edit|Write", pattern: '\.py$'}
    - {id: public_tests, text: "4. Run python test_public.py", tool: Bash, pattern: 'test_public\.py', after: [fix]}
    - {id: fix_after_failure, text: "5. If a check fails, fix the code", tool: "Edit|Write", on_failure_of: [public_tests]}
    - {id: list_edge_cases, text: "2. List the edge cases", check: judge, required: false}
```

Mỗi mục được so với các tool call trong trace (tên tool, lệnh hoặc đường dẫn, và call có thành công không), theo
thứ tự (`after`) và chỉ tính từ lúc skill được gọi; các mục `on_failure_of` chỉ áp dụng trong lần chạy mà một bước
kiểm tra được liệt kê đã thất bại. Một lần chạy *làm theo* skill khi mọi mục bắt buộc quyết định được đều đạt.
Báo cáo hiện tỷ lệ của từng mục ở B và, tính trên cả lần chạy, ở A, để một quy trình mà agent vốn đã làm không bị
tính là bản cập nhật đang hoạt động (bước `adherence` ghi chú điều này). Các mục trace không thể hiện được, như
"nghĩ về các trường hợp biên", là `check: judge`: chúng chỉ được quyết định bởi sự kiện `rubric_judgment` từ một
bộ chấm bên ngoài (`harness_audit.adherence.Judge`); bản thân bước audit không bao giờ gọi model. Các `signatures`
đã khai báo vẫn dùng được như một rubric một mục.

Bảng ánh xạ đầy đủ từ từng tiêu chí của bài báo sang bước kiểm tra, cùng quy tắc trạng thái chính xác, nằm trong
[PLAN.md](../../PLAN.md#2-mapping-from-paper-criteria-to-checks).

### Đã thử với các lỗi cài sẵn

`tests/test_planted.py` tạo một thí nghiệm tổng hợp cho mỗi lỗi và kiểm tra rằng đúng bước kiểm tra tương ứng
báo lỗi, các bước khác im lặng, và một thí nghiệm sạch qua cả bốn tiêu chí:

| Kịch bản | Lỗi cài sẵn | Bước phát hiện | Kết luận |
|---|---|---|---|
| `clean` | không có | — | PASS ×4 |
| `split_leak` | một phần ba task report cũng đã đề xuất bản cập nhật | `split_disjoint_proposal`, `task_distance` | Selection, Improvement PARTIAL |
| `never_activated` | B nạp skill nhưng không bao giờ gọi nó | `reached_or_carried` (+ ghi chú "improvement not via the update path") | Activation PARTIAL |
| `double_tokens` | B thắng nhờ gấp khoảng 2 lần output token, lượt, tool call | `envelope` | Attribution PARTIAL |
| `evaluator_changed` | B được chấm bằng một evaluator khác | `same_evaluator` | Attribution FAIL |
| `same_group_only` | chỉ tăng trên nhóm task đã tạo ra bản cập nhật | `heldout_gain` | Improvement PARTIAL |
| `retention_regression` | B thụt lùi trên các task cũ | `retention` | Improvement FAIL |
| `no_traces` | không thu trace | `reached_or_carried` | Activation UNKNOWN |
| `oracle_touched` | một số lần chạy B đọc test ẩn | `oracle_integrity` | Selection PARTIAL |
| `reached_not_followed` | B gọi skill nhưng hiếm khi làm theo | `adherence` (ghi chú) | PASS ×4 (với rubric, chạm tới là đủ cho phép thử tồn tại) |
| `model_version_drift` | nhà cung cấp phục vụ B bằng một snapshot model khác | `model_record` | Attribution FAIL |

## Audit các lần chạy của bạn (framework nào cũng được)

`harness-audit audit` chỉ cần một file JSONL và, nếu có, một manifest. Không import framework agent nào. Mỗi lần
chạy một dòng:

```json
{"run_id": "r1", "task_id": "t-101", "task_group": "strings", "split": "report", "arm": "B",
 "harness_hash": "sha256:bb", "seed": 0, "model": "my-model", "score": 1.0, "evaluator_hash": "sha256:ev",
 "usage": {"output_tokens": 950, "num_turns": 5, "tool_calls": 8, "cost_usd": 0.0045},
 "events": [{"t": 0, "type": "artifact_loaded", "artifact": "skills/my-skill/SKILL.md"},
            {"t": 2, "type": "artifact_reached", "artifact": "skills/my-skill/SKILL.md", "evidence": "skill invoked"},
            {"t": 3, "type": "tool_call", "name": "Bash", "summary": "pytest -q"}]}
```

(Viết trên nhiều dòng cho dễ đọc; trong file mỗi bản ghi phải nằm trên một dòng.) Trường bắt buộc: `run_id`,
`task_id`, `split` (`proposal | admission | report | retention`), `arm` (`A`, `B`, tuỳ chọn `A2` cho một lần lặp A/A
độc lập), `harness_hash`, `model`, `score` trong [0, 1], `evaluator_hash`. Mọi trường khác là tuỳ chọn, thiếu thì chỉ
làm giảm điều có thể kết luận. `events: null` nghĩa là "không thu trace"; `events: []` nghĩa là "có thu trace,
không có gì xảy ra". Trường tuỳ chọn `evaluator_hash_after` là hash của evaluator đọc lại sau khi agent chạy; nếu
khác `evaluator_hash`, lần chạy đã sửa chính bộ chấm của nó và `oracle_integrity` fail. Các trường tuỳ chọn
`model_versions` (id model chính xác đã phục vụ lần chạy), `decoding` (effort, thinking, temperature, giới hạn
lượt) và `runtime` (ví dụ `claude-code/2.1.318`) dùng cho bước `model_record`, còn `usage.model_calls` /
`usage.attempts` được tính vào ngân sách suy luận. Bản ghi thiếu chúng vẫn được audit; báo cáo ghi rõ điều gì
không được ghi lại.

`harness-audit init my-experiment/` ghi một `manifest.yaml` có chú thích (các artifact thay đổi và dấu hiệu trace
của chúng, danh sách task cho thấy cách chia tập, `K`, `T`, `δ`, bản cập nhật được chấp nhận ra sao, tập report đã
được dùng bao nhiêu lần, các ngưỡng) và một file `runs.example.jsonl` hai dòng.

Mã thoát: `0` không có tiêu chí nào ở mức `--fail-on` (mặc định `fail`), `1` có ít nhất một, `2` lỗi đầu vào.

### Trong CI

```yaml
- uses: xuan-tu-ai/harness-audit@main
  with:
    runs: eval/runs.jsonl
    manifest: eval/manifest.yaml
    fail-on: fail        # hoặc: partial | unknown | never
```

Action thêm `report.md` vào phần tóm tắt của job và làm bước đó thất bại theo `fail-on`.

## Chế độ chạy: Claude Agent SDK

`harness-audit run` chạy harness A và B trên một bộ task bằng
[Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview), ghi trace, chấm từng lần chạy bằng một
evaluator nằm ngoài harness, lưu kết quả vào cache và audit chúng. Ứng dụng web dùng chính lệnh này.

```bash
pip install "harness-audit[claude] @ git+https://github.com/xuan-tu-ai/harness-audit"
export ANTHROPIC_API_KEY=...            # chỉ SDK đọc; không bao giờ ghi vào log, bản ghi hay cache
harness-audit run examples/experiment.yaml --dry-run
harness-audit run examples/experiment.yaml --max-cost 2.00
```

- **Một harness là một thư mục** (`harness.yaml`, `system_prompt.md`, `skills/<name>/SKILL.md`, …). Hash của nó
  bao gồm mọi file. Khác biệt giữa thư mục A và B cho ra các artifact thay đổi; thay đổi ở `max_turns`, `effort`
  hoặc `thinking` được ghi là yếu tố gây nhiễu, không phải bản cập nhật.
- **Trace**: `artifact_loaded` lấy từ message `init` của phiên (các skill mà CLI thực sự đã nạp) và cho system
  prompt; `artifact_reached` khi tool `Skill` gọi một skill đã thay đổi hoặc agent đọc file của nó; `tool_call`
  cho mọi lần gọi, qua hook `PreToolUse`, kèm tóm tắt ngắn (lệnh Bash hoặc đường dẫn file, không bao giờ là nội
  dung file). **Mức dùng** lấy từ `ResultMessage` của SDK (token, lượt, và `total_cost_usd`, mà SDK ghi rõ là ước
  tính phía client).
- **Cách ly**: mỗi lần chạy có một thư mục làm việc mới chứa workspace của task, `setting_sources=["project"]`
  (không dùng thiết lập người dùng hay skill cá nhân), danh sách tool cho phép rõ ràng với
  `permission_mode="dontAsk"`, và `CLAUDE_CONFIG_DIR` rỗng. Các biến `CLAUDE_*`/`ANTHROPIC_*` thừa hưởng, trừ API
  key, bị xoá trắng cho tiến trình CLI. Một lần chạy dừng trước lần gọi model đầu tiên nếu CLI báo bất kỳ nguồn
  xác thực nào khác `ANTHROPIC_API_KEY`.
- **Kiểm soát chi phí**: chạy thật bắt buộc có `--max-cost` và hỏi xác nhận (`--yes` để bỏ qua). `--dry-run` in kế
  hoạch và ước tính chi phí mà không gọi API. Trước mỗi job, runner giữ chỗ mức trần của một lần chạy
  (`per_run_max_usd`, cũng truyền cho SDK dưới dạng `max_budget_usd`) và không bắt đầu job có thể vượt
  `--max-cost`. Kết quả được cache theo (nội dung task, hash harness, lần lặp, model, adapter); lần chạy trong
  cache không tốn tiền, và khi evaluator đổi thì workspace trong cache được chấm lại thay vì chạy lại agent.
- **Lặp lại và A/A**: `--seeds N` chạy N lần lặp độc lập cho mỗi task và nhánh (API không có seed lấy mẫu). `--aa`
  thêm nhánh `A2`, một lần chạy độc lập thứ hai của harness A trên tập report, để đo dải nhiễu.

`examples/` chứa một thí nghiệm nhỏ: 20 task sửa lỗi Python có test ẩn
([tasks/README.md](../../examples/tasks/README.md)), một harness gốc và cùng harness đó thêm một skill
(`python-bugfix`). Model mặc định là `claude-haiku-5-5`. Với 3 lần lặp và nhánh A/A, kế hoạch có 126 lần chạy;
ước tính dry-run là $0.58 thông thường và $6.34 trong trường hợp xấu nhất (ước lượng, trước khi lần chạy thật nào
hiệu chỉnh nó).

<a id="ket-qua-thuc-te"></a>

## Kết quả chạy thử thực tế

Dữ liệu chạy của bốn thí nghiệm dưới đây đã mất cùng với máy chạy chúng; chỉ còn các bài viết tổng kết. Từ nay,
các thí nghiệm được công bố giữ các lần chạy, manifest và audit trong [`results/`](../../results/).

**Claude Haiku 5.5, 40 task SkillsBench (2026-12-01)**: 40 task rút theo một thứ tự xáo trộn cố định, 3 lần chạy
cho mỗi task và nhánh, $3.58. Tỷ lệ qua của A là 46/120 (38%), B là 57/120 (48%); chênh lệch ghép cặp +0,098,
khoảng tin cậy 95% [−0,003; +0,203], p = 0,094. Mức tăng nằm ở các lần chạy có dùng Skills (+0,153), không nằm ở
các lần không dùng (+0,008). Kết luận: Activation PASS; Selection, Attribution, Improvement PARTIAL. Chi tiết:
[docs/results/skillsbench-haiku40-2026-12-01.md](../results/skillsbench-haiku40-2026-12-01.md).

**Claude Haiku 5.5, cùng mười task SkillsBench (2026-12-01)**: tỷ lệ qua A 11/30, B 16/30 (+0,167, khoảng tin cậy
[−0,167; +0,433], chưa phân định được), $0.58. Skills giúp ở 6 task và gây hại ở 2 task (`pptx-reference-formatting`
3/3 → 0/3). Chi tiết: [docs/results/skillsbench-haiku-2026-12-01.md](../results/skillsbench-haiku-2026-12-01.md).

**Claude Opus 5.5, mười task SkillsBench (2026-12-01)**: Claude Code có và không có Skills tuyển chọn của từng
task, trong chính container Docker của task với mạng chỉ tới endpoint của model và PyPI, 3 lần chạy cho mỗi task
và nhánh, $11.17. Tỷ lệ qua A 16/30, B 17/30 (chênh lệch ghép cặp +0,033, khoảng tin cậy [−0,20; +0,30]); một task,
`mario-coin-counting`, từ 0/3 lên 3/3 khi có Skills, các task còn lại hoà hoặc nằm trong mức nhiễu. Kết luận:
Selection PARTIAL, Activation PASS (Skills được nạp 30/30, được dùng 21/30), Attribution PARTIAL, Improvement
PARTIAL. Chi tiết: [docs/results/skillsbench-opus-2026-12-01.md](../results/skillsbench-opus-2026-12-01.md).

**Claude Opus 5.5, task polyglot (2026-12-01)**: Claude Code có và không có skill `spec-to-tests`, 12 bài Exercism ×
3 seed × 2 nhánh, chạy cách ly, $5.18. Opus đạt 1,00 ở 70 trên 72 lần chạy (A 0,994, B 0,987; chênh lệch ghép
cặp −0,006, khoảng tin cậy [−0,019; +0,000]), nên bộ task này không thể cho thấy mức tăng với Opus. Kết luận:
Selection PARTIAL, Activation PASS, Attribution PARTIAL (B dùng gấp 1,4 lần output token), Improvement PARTIAL.
Chi tiết, mức tuân thủ và một giới hạn đã biết của rubric:
[docs/results/polyglot-opus-2026-12-01.md](../results/polyglot-opus-2026-12-01.md).

Các lần chạy nhỏ hơn trước đó: [chạy thử qua Token Harbor](../results/tokenharbor-smoke-2026-11-08.md) (vòng lặp
agent riêng của harness-audit; mọi lần chạy đều giải được task). Lần chạy thí nghiệm polyglot qua Token Harbor với
`deepseek-v4.1-flash` và `claude-haiku-5.5` đã dừng khi hết hạn mức của gateway và không có kết quả.

Thí nghiệm sửa lỗi nhỏ trong `examples/` (Haiku qua Claude Agent SDK) chưa được chạy với API. Điều dự kiến theo
thiết kế (không phải kết quả): với 5 task admission, cổng chấp nhận không thể qua dù mức tăng lớn đến đâu
(`ε = 1,095 > 1`), và với 4 task report thuộc nhóm để riêng, kiểm định đổi dấu không thể đạt p < 0,05.

### Qua một gateway tương thích OpenAI

`adapter: openai_compat` chạy một vòng lặp agent tối giản có dùng tool trên bất kỳ endpoint `/chat/completions`
nào, ví dụ Token Harbor; xem `examples/experiment.tokenharbor.yaml`. Key được đọc từ biến có tên trong
`adapter_options.api_key_env`. Model chưa có giá dựng sẵn cần mục `pricing` trong file thí nghiệm thì `--dry-run`
mới ước tính được.

## Viết một adapter

Adapter chạy một task dưới một harness và trả về các sự kiện và mức dùng; runner lo phần còn lại. Xem
[docs/adapters.md](../adapters.md). Bạn cũng có thể bỏ qua adapter hoàn toàn và xuất JSONL từ chính harness của mình.

## Giới hạn đã biết

- **Mức tuân thủ chỉ đọc từ tool call.** Rubric được viết tay từ nội dung skill, và các mục trace chỉ thấy tên
  tool, lệnh, đường dẫn và kết quả, không thấy suy luận của model. Các chỉ dẫn về suy luận cần mục `check: judge`
  và một bộ chấm bên ngoài; hiện chưa kèm bộ chấm nào, nên chúng được báo là chưa chấm và không quyết định
  *carried*. Lin và cộng sự (được báo cáo trích dẫn) chấm mức tuân thủ bằng một rubric rút từ nội dung skill;
  harness-audit không tái hiện cách rút hay cách chấm của họ.
- **Toàn vẹn của bộ chấm được phát hiện, không được cưỡng chế.** Runner giữ test ẩn ngoài workspace và hash lại
  evaluator sau mỗi lần chạy, nhưng một agent có Bash vẫn có thể chạm tới đường dẫn trên máy. Việc đọc chỉ bị bắt
  nếu một tool call trong trace nêu tên đường dẫn được bảo vệ. Hãy chạy agent không tin cậy trong container.
- **Giới hạn khi ghi nhận model.** Qua Claude Agent SDK, các tham số lấy mẫu như temperature không đặt được, nên
  được ghi là mặc định của runtime; các lần thử lại ở tầng HTTP không lộ ra và không được đếm. Số lần gọi model
  đếm từ các message của assistant, kể cả sub-agent.
- **Chi phí tìm kiếm là khai báo, không phải đo**: harness-audit không chạy quá trình tìm kiếm tạo ra bản cập nhật,
  nên `search_cost` trong manifest chỉ chính xác bằng điều bạn nhập vào.
- **Bộ task nhỏ có ít sức mạnh thống kê.** Cổng chấp nhận cần nhiều hơn `2·ln(K·T/δ)` task kể cả với mức tăng hoàn
  hảo (6 task khi `K = T = 1`, `δ = 0,05`), và một kiểm định đổi dấu chính xác cần ít nhất 6 task mới đạt được
  p < 0,05. Báo cáo cho biết khi nào một bước kiểm tra không thể qua với số lượng đang có.
- **Thống kê giả định các task độc lập** và tổn thất mỗi task nằm trong [0, 1], giống cổng của bài báo. Khoảng
  bootstrap với rất ít task thì quá hẹp; kiểm định hoán vị là chốt chặn.
- **Số liệu chi phí là ước tính của SDK**, không phải dữ liệu hoá đơn. Giá cache của Claude Haiku 5.5 trong bộ ước
  tính dùng các hệ số thông thường (đọc 0,1×, ghi 1,25× giá input) và là một giả định.
- **Agent chạy Bash trên máy của bạn**, trong một thư mục tạm với danh sách tool cho phép. Dùng container cho
  task không tin cậy.
- **Các đầu vào của Selection không đọc được từ dữ liệu** (bản cập nhật được chấp nhận ra sao, tập report đã dùng
  bao nhiêu lần, cấu hình có được chọn trên nó không) lấy từ manifest và chỉ chính xác bằng điều bạn khai báo.
- Retention được kiểm tra cho cặp B-so-với-A tại thời điểm hiện tại, không xuyên qua các bản cập nhật sau đó. Các
  biện pháp kiểm soát theo thời gian của báo cáo (hoán vị thứ tự task, một bản tham chiếu đông cứng giữ song song
  với vòng lặp, đo lại một mức tăng đã ghi nhận sau vài vòng) nằm ngoài phạm vi.
- Ranh giới `C/O` của rubric là một phán đoán; harness-audit cố định một cách hiểu trong code. Các ngưỡng cấu hình
  được trong manifest.
- Phần giải thích lý do của từng bước kiểm tra (do backend sinh ra) hiện chỉ có tiếng Anh, kể cả khi giao diện
  để tiếng Việt.

## Phát triển

```bash
uv sync --all-extras
uv run ruff check . && uv run ruff format --check .
uv run pytest
```

Mã nguồn của ứng dụng web nằm trong `ui/` (React, TypeScript, Vite). Bản build được commit trong
`src/harness_audit/ui/static/`, nên cài harness-audit không cần Node. Sau khi sửa `ui/`, build lại và commit kết quả;
CI sẽ báo lỗi nếu bản build đã commit không khớp mã nguồn:

```bash
npm --prefix ui ci && npm --prefix ui run build
```

Để sửa giao diện với hot reload, mở ứng dụng ở cổng mặc định trong một terminal và Vite dev server trong terminal
khác. Mở địa chỉ mà ứng dụng in ra một lần (để đặt cookie phiên), rồi mở `http://127.0.0.1:5173`, nơi chuyển tiếp
`/api` tới cổng 37800:

```bash
uv run harness-audit ui --port 37800
```

```bash
npm --prefix ui run dev
```

<a id="ghi-cong"></a>

## Ghi công và trích dẫn

Các tiêu chí đánh giá, và những đoạn trích ngắn của chúng trong repository này, lấy từ Harness-RSI của Chuyang
Wei, Haoxiang Guan, Minghang Zhu, Kexin Zhou, Jiyan He, Xiren Zhou, Huanhuan Chen và Yifei Shen, theo giấy phép
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Các ngưỡng, định nghĩa bước kiểm tra và cách ánh xạ kết
luận của harness-audit là của riêng dự án và không được các tác giả gốc xác nhận (xem [NOTICE](../../NOTICE)).

```bibtex
@misc{wei2026selfevolvingagentharness,
  title         = {{Self-Evolving Agent Harness}},
  author        = {Wei, Chuyang and Guan, Haoxiang and Zhu, Minghang and
                   Zhou, Kexin and He, Jiyan and Zhou, Xiren and
                   Chen, Huanhuan and Shen, Yifei},
  year          = {2026},
  eprint        = {2610.18813},
  archivePrefix = {arXiv},
  primaryClass  = {cs.AI},
  url           = {https://arxiv.org/pdf/2610.18813}
}

@misc{wei2026harnessselfevolution,
  title  = {{Harness Self-Evolution: Theory, Algorithms, Evaluation, Applications, and Impact}},
  author = {Wei, Chuyang and Guan, Haoxiang and Zhu, Minghang and
            Zhou, Kexin and He, Jiyan and Zhou, Xiren and
            Chen, Huanhuan and Shen, Yifei},
  year   = {2026},
  note   = {Companion technical report to arXiv:2610.18813},
  url    = {https://openreview.net/pdf?id=m5jsFGXUM2}
}
```

Để trích dẫn chính harness-audit, xem [CITATION.cff](../../CITATION.cff).

## Giấy phép

Apache-2.0. Copyright 2026 Nguyễn Xuân Tự.
