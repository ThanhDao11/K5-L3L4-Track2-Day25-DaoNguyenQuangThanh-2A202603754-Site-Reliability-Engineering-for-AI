# Báo cáo Day 25: SRE cho dịch vụ LLM

Họ tên: Đào Nguyễn Quang Thành · MSSV: 2A202603754 · Máy đo: Python 3.15.2, AMD64 theo `results/baseline.json`; CPU, số lõi và OS trong mẫu chưa được xác minh.

Bản điền theo mẫu `REPORT.md`; phần thiếu bằng chứng và đề xuất vận hành được ghi rõ.

## Phần A: SLI, SLO và baseline

**A1.** SLI là tỷ lệ thành công và phân vị TTFT; SLO là thành công ≥ 99% trong 30 ngày, TTFT p95 ≤ 800 ms. TTFT đo thời gian tới token đầu, TPOT đo thời gian giữa các token tiếp theo; cần theo dõi riêng vì token đầu nhanh chưa bảo đảm phản hồi hoàn thành nhanh.

**A2.** Sắp xếp tăng dần 137 giá trị TTFT thành công trong `results/baseline.requests.jsonl`, lấy vị trí ceil(0,95 × 137) = 131 (đếm từ 1), được p95 = 178,9 ms, khớp `results/baseline.json`. Success/good đều 100%. Phép đo ngắn chưa chứng minh SLO 30 ngày.

**A3.** Budget = 30 × 24 × 60 × 1% = 432 phút. Với lưu lượng đều 300 request/phút: 12.960.000 request, budget 129.600 request lỗi.

## Phần B: Resilience dưới chaos

**B1.** Mỗi ô là success (%) / p95 TTFT (ms) / amplification (lần); null không phải 0 ms mà là không có mẫu thành công để tính.

| Thay đổi và evidence | errors | outage | ratelimit |
|---|---|---|---|
| Starter (`results/before/chaos.json`) | 76,81 / 170,9 / 1 | 0 / null / 1 | 85,19 / 220,0 / 1 |
| Retry (`results/retry/chaos.json`) | 100 / 634,9 / 1,29 | 0 / null / 5 | 96,30 / 3184,6 / 1,457 |
| Breaker (`results/breaker/chaos.json`) | 100 / 1095,3 / 1,29 | 0 / null / 0,725 | 90,12 / 2183,8 / 1,198 |
| Fallback 5 attempts (`results/fallback-attempts5/chaos.json`) | 100 / 1105,8 / 1,29 | 100 / 3744,8 / 1,652 | 97,53 / 3198,7 / 1,481 |
| Fallback 3 attempts (`results/fallback-attempts3/chaos.json`) | 100 / 1094,9 / 1,29 | 100 / 1169,0 / 1,435 | 92,59 / 2089,9 / 1,457 |
| Base 0,2 s (`results/backoff-trial1/chaos.json`) | 100 / 486,3 / 1,29 | 100 / 441,0 / 1,304 | 93,83 / 2123,6 / 1,481 |

Retry giúp errors tăng success nhưng tăng calls và chờ. Khi outage, retry đơn thuần tạo 345 provider calls không thành công; breaker giảm còn 50, vẫn chưa phục hồi. Fallback đưa success outage lên 100%. Giảm 5 xuống 3 attempts giảm p95 outage nhưng làm success ratelimit giảm 97,53% → 92,59%. Lần base 0,2 s có good rate 100% ở errors/outage; ratelimit vẫn chưa đạt SLO.

Theo `evidence/fallback-comparison/README.md`, mốc 5 attempts dùng phép đo mới ngày 11/12/2026 lúc 17:53:18, không dùng transcript cũ đã mất JSON. Hai snapshot so sánh chỉ khác max_attempts. Kết quả chạy ngắn chưa chứng minh SLO 30 ngày.

**B2.** Policy được nhắc trong hướng dẫn (`submission/policy.py`) retry 429 và 503: quota có thể hồi phục sau chờ, lỗi dịch vụ có thể tạm thời. Retry nguyên request 400/401 không sửa dữ liệu/xác thực sai. Retry thêm calls và nguy cơ quá tải; cần giới hạn attempts, jitter và breaker. Policy hiện tại giới hạn 3 attempts mỗi model, không phải tối đa 3 calls tổng khi có fallback.

**B3.** Rat​elimit qua các mốc, từ các tệp chaos.json tại B1:

| Mốc | Success (%) | Good (%) | p95 (ms) |
|---|---:|---:|---:|
| Starter | 85,19 | 85,19 | 220,0 |
| Retry | 96,30 | 82,72 | 3184,6 |
| Breaker | 90,12 | 77,78 | 2183,8 |
| Fallback 5 | 97,53 | 80,25 | 3198,7 |
| Fallback 3 | 92,59 | 81,48 | 2089,9 |
| Base 0,2 s | 93,83 | 80,25 | 2123,6 |

Chờ retry nằm trong TTFT đầu cuối. Policy lấy max(full jitter, retry-after dương): jitter giãn lần thử, retry-after đặt mức chờ tối thiểu provider yêu cầu. Cap 4 s chỉ giới hạn phần backoff tự tính, không giới hạn retry-after lớn hơn. Vì thế giảm base không loại bỏ chờ quota; lần cuối chưa đạt success 99% hoặc p95 800 ms. Thành công nhiều hơn chưa đồng nghĩa đúng hạn nhiều hơn.

## Phần C: Công bằng giữa tenant và load shedding

**C1.** Rate là tốc độ refill token admission mỗi giây; burst là sức chứa tối đa, bucket ban đầu đầy. Mỗi request được nhận lấy một token, khác token LLM.

| Evidence (fairness.json trong thư mục) | Shop success (%) | Shop good (%) | Shop p95 (ms) | Noisy good (%) | Noisy 429 |
|---|---:|---:|---:|---:|---:|
| `results/fairness-before/` | 97,22 | 19,44 | 9896,0 | 10,16 | 4 |
| `results/tokenbucket-trial1/` | 100 | 11,11 | 1825,1 | 5,90 | 176 |
| `results/tokenbucket-trial2/` | 100 | 36,11 | 1323,9 | 12,79 | 186 |
| `results/tokenbucket-trial3/` | 100 | 83,33 | 1078,3 | 29,18 | 191 |
| `results/tokenbucket-trial4/` | 100 | 94,44 | 804,0 | 34,43 | 194 |

Theo cấu hình người học ghi nhận lúc chạy, tokenbucket-trial1 đến trial4 lần lượt dùng rate/burst 10/30 → 10/20 → 10/15 → 10/12; shop good rate tương ứng 11,11% → 36,11% → 83,33% → 94,44%. Rate có đơn vị request/s/tenant, burst có đơn vị request. Không có snapshot policy từng trial để xác minh các cặp này bằng hash; JSON kết quả chỉ lưu hash, không chứa CONFIG. Policy hiện tại dùng 10/12.

Burst lớn có thể dồn tải ban đầu, kéo dài hàng đợi. Tổng rate cần có dư địa so với công suất chung: hai tenant dùng đủ rate hiện tại là 20 request/s, cao hơn max goodput ramp 16,5, chưa chứng minh có dư địa. Shop trial4 thành công 36/36 nhưng chỉ 34/36 đúng hạn, p95 804 ms vẫn chưa đạt SLO. Log `results/tokenbucket-trial4/fairness.requests.jsonl` xác nhận 194 noisy bị tenant_rate_limit; khác request 200 nhưng chậm.

**C2.** So `results/fairness-before/fairness.json` với `results/shedding-trial1/fairness.json`: shop 36 request, success 35 → 36, good 7 → 34; noisy 305 request, success 294 → 111, good 31 → 104. Log `results/shedding-trial1/fairness.requests.jsonl` có 147 request 200 và 194 request 429 với reason tenant_rate_limit, không có 503/shed. Chưa thể quy cải thiện fairness cho shedding. So với tokenbucket-trial4, shop good giữ 94,44%, noisy good 34,43% → 34,10%.

Tại offered 28, bước thử inflight 24/16 tại D1 có goodput 3,00 → 13,67 request/s, success 61,58% → 58,19%. Từ chối sớm có thể giảm hàng đợi cho request còn lại, đánh đổi availability toàn bộ request. Metadata chỉ ghi hash, không ghi max_inflight: nhãn thư mục đầu ghi 24, policy hiện tại 16. Theo hướng dẫn ban đầu, kiểm tra rồi tăng inflight ở các bước riêng không bảo đảm trần concurrency tuyệt đối khi nhiều thread chạy.

**C3.** N replica giữ bucket riêng có thể cấp tổng gần N × rate và N × burst cho cùng tenant. Cần quota chung hoặc chia quota giữa replica, refill/trừ token nguyên tử. GET rồi SET riêng có thể mất cập nhật và cho nhiều request cùng tiêu một số dư. Giới hạn request không kiểm soát trực tiếp input/output token LLM; production cần tính chi phí token và quota provider chung. Đây là phân tích thiết kế, chưa phải triển khai.

## Phần D: Capacity, đầu gối, Little's law

**D1.** So sánh starter (`results/ramp-starter/ramp.csv`) với policy cải tiến inflight 16 (`results/ramp-inflight-trial2/ramp.csv`):

| Offered (request/s) | Goodput starter | Goodput policy inflight 16 |
|---:|---:|---:|
| 4 | 3,50 | 3,50 |
| 8 | 6,33 | 6,33 |
| 12 | 11,83 | 11,83 |
| 16 | 15,83 | 16,17 |
| 20 | 6,17 | 16,50 |
| 24 | 7,00 | 13,33 |
| 28 | 3,17 | 13,67 |

Hai tệp `results/ramp-starter/ramp_meta.json` và `results/ramp-inflight-trial2/ramp_meta.json` đều ghi first_step_below_slo_rps = 16; max goodput lần lượt 15,83 và 16,50 request/s. Tại offered 28, starter giữ 3,17/15,83 = 20,03% goodput cao nhất, policy cải tiến giữ 13,67/16,50 = 82,85%.

Starter bắt đầu vượt p95 800 ms tại offered 16 (854,0 ms); policy cải tiến tới offered 24 mới vượt (859,0 ms). Tuy nhiên, first_step_below_slo_rps dùng good rate < 99%, nên cả hai vẫn có mốc 16: starter good 90,48%; policy good 92,38% dù p95 chỉ 746,3 ms. Cả hai đạt các chỉ số đo mục tiêu tới bậc 12; đỉnh goodput lần lượt tại offered 16/20. Tại offered 28, starter success 100% nhưng good chỉ 10,73%, p95 5483,7 ms; policy success 58,19%, good 46,33%, p95 849,8 ms. Policy giữ được nhiều request đúng hạn hơn dưới tải cao, đánh đổi tỷ lệ thành công và vẫn chưa đạt mọi SLO ở tải này.

Theo kiểm tra file starter với Git do chỉnh ramp trước khi chạy ramp starter, policy dùng chạy starter khớp policy gốc sau chuẩn hóa xuống dòng; policy hiện tại được giữ nguyên. Bước thử trung gian inflight 24 (`results/ramp-inflight24/ramp.csv`, `results/ramp-inflight24/ramp_meta.json`) có max goodput 14,33, goodput tại 28 là 3,00 request/s (20,94% đỉnh); đổi sang inflight 16 nâng các giá trị này lên 16,50 và 13,67 request/s (82,85% đỉnh). Đây là so sánh giữa hai cấu hình cải tiến, tách khỏi so sánh starter ở bảng chính.

**D2.** Lọc `results/capacity-baseline/baseline.requests.jsonl` theo status 200, attempts 1, không fallback: 137 mẫu; mean total_ms = 414,927 ms = 0,414927 s. Dùng thời gian hoàn thành phản hồi để xấp xỉ thời gian chiếm slot; TTFT chỉ tới token đầu, không đại diện toàn thời gian decode.

`vlab/provider.py` định nghĩa main-large có 6 decode slot. Theo Little's law L = λW, công suất xấp xỉ C = 6/0,414927 = 14,46 request/s. Max goodput starter và policy inflight 16 lần lượt là 15,83 và 16,50 request/s. total_ms có overhead/có thể gồm xếp hàng; ramp ngắn và goodput chỉ tính request đúng hạn nên không khớp tuyệt đối công suất ước lượng. Đây chưa phải công suất đã bảo đảm SLO.

**D3.** Với C ≈ 14,46 request/s, phục vụ 60 request/s cần tối thiểu lý thuyết ceil(60/14,46) = 5 replica provider. Để chịu mất một replica vẫn còn đủ công suất lý thuyết, cần 6 replica.

Giả định tải chia đều, replica tương đương, không vướng quota dùng chung hoặc nút thắt khác. Đây là mức tối thiểu lý thuyết; cần dư địa và kiểm chứng bằng tải thực tế để bảo đảm SLO. Không suy ra số replica gateway từ decode slot provider; gateway cần phép đo riêng.

## Phần E: Cảnh báo, runbook, postmortem

**E1.** Rule bắn khi cả cửa sổ dài/ngắn đều vượt ngưỡng, dùng dấu >. Cửa sổ dài xác nhận tiêu budget kéo dài; cửa sổ ngắn xác nhận tình trạng còn diễn ra. `submission/alerts.json` khớp rules trong `results/burn-trial5/alerts.json`:

| Rule | Severity | Dài/ngắn (phút) | Burn | Budget lý thuyết |
|---|---|---:|---:|---:|
| error-rate-5m | page | 90/5 | 6× | 1,25% |
| error-rate-30m | ticket | 90/30 | 1,5× | 0,3125% |

Budget lý thuyết = burn × long_window_min / 43200 × 100%, giả định lưu lượng đều.

| Evidence | Rules: severity, dài/ngắn, burn (budget lý thuyết) | Fast page/ticket delay | Slow page/ticket delay | Chronic page/ticket delay |
|---|---|---|---|---|
| `results/burn-trial1/alerts.json` | page 360/5, 12× (10%) | — / — | — / — | — / — |
| `results/burn-trial2/alerts.json` | page 90/5, 12× (2,5%) | 43 / — | — / — | — / — |
| `results/burn-trial3/alerts.json` | page 90/5, 6× (1,25%) | 21 / — | 64 / — | — / — |
| `results/burn-trial4/alerts.json` | page 90/5, 6× (1,25%); ticket 90/30, 3× (0,625%) | 21 / 10 | 64 / 32 | — / — |
| `results/burn-trial5/alerts.json` | page 90/5, 6× (1,25%); ticket 90/30, 1,5× (0,3125%) | 21 / 4 | 64 / 16 | — / 55 |

Delay tính bằng phút, — là không bắn. Cả năm trial đều noise 0 ở mọi rule; blip không page/ticket, chronic không page. Trial4 thêm ticket nhưng burn 3× chưa bắt chronic lỗi 2% (xấp xỉ burn 2× với budget lỗi 1%). Chỉ đổi severity không đổi điều kiện; trial5 giảm ngưỡng ticket còn 1,5× và bắt chronic sau 55 phút.

Budget thực tế = budget_consumed × 100: fast_burn 4,66%, slow_burn 2,40%, blip 0,29%, chronic 19,13%. Replay có ngày/đêm nên không thay số thực tế bằng công thức lưu lượng đều. Kết quả này chưa chứng minh tối ưu production.

**E2.** Runbook page nhanh — đề xuất, chưa diễn tập:

1. Xác nhận error-rate-5m và hai cửa sổ; ghi SLI xấu, thời điểm phát hiện, tenant/model ảnh hưởng, người trực/người điều phối.
2. Tra log request nêu ở B/C theo correlation_id, tenant, status, reason, attempts, model, fallback, ttft_ms; so success/good/p95 với SLO. Đây là log diễn tập phân loại, không phải log cùng sự cố fast_burn replay.
3. Phân nhánh bằng status và reason: 429 + tenant_rate_limit là admission tenant; 503 + shed là shedding; breaker_open là model bị chặn. Status 429/503 đơn lẻ chưa xác nhận nguyên nhân provider, cần bằng chứng lần gọi tương ứng.
4. Giảm thiểu theo nguyên nhân đã xác nhận, lưu cấu hình trước khi đổi và chỉ đổi một yếu tố mỗi lần. Với tải dồn, giảm rate/burst của tenant gây tải hoặc hạ giới hạn admission để giảm hàng đợi; so goodput, p95 và tỷ lệ từ chối từng tenant trước/sau. Với provider lỗi, giữ breaker chặn model lỗi, chuyển lưu lượng sang fallback đã kiểm tra còn công suất, không tăng attempts để ép gọi model đang lỗi; xác nhận success/good phục hồi và amplification giảm. Với quota provider, giảm tốc độ admission, giữ retry-after và giới hạn retry; kiểm tra số 429 từ provider cùng goodput, tránh nhầm với 429 tenant_rate_limit. Nếu quota tenant đang từ chối nhầm lưu lượng hợp lệ và provider còn dư công suất, khôi phục quota đã xác minh cho tenant đó. Đánh giá trên ít nhất một cửa sổ ngắn đủ mẫu; nếu goodput giảm, p95/ảnh hưởng tenant tăng hoặc fallback quá tải sau thay đổi, hoàn tác thay đổi vừa áp dụng về cấu hình đã lưu. Không chuyển lại provider vẫn lỗi chỉ để hoàn tác: giữ admission bảo vệ và escalate nếu chưa có đích phục vụ khỏe. Khi provider chính phục hồi, chỉ chuyển tải lại từng bước sau probe thành công và theo dõi cùng các chỉ số.
5. Đề xuất escalate tới SRE lead nếu page tiếp diễn qua cửa sổ ngắn sau biện pháp đầu, nhiều tenant ảnh hưởng hoặc fallback cũng lỗi; nhờ chủ dịch vụ/provider theo nhánh nguyên nhân.
6. Chỉ đóng khi page hết, success ≥ 99%, p95 ≤ 800 ms trên cửa sổ đủ mẫu, tải retry/hàng đợi không tiếp tục tăng. Đề xuất theo dõi ít nhất một cửa sổ ngắn và kiểm tra lại cửa sổ dài; thiếu mẫu thì tiếp tục quan sát. Ghi timeline/thay đổi, không đóng chỉ vì một request thành công.

**E3.** Postmortem fast_burn (replay mô phỏng, ≤ 1 trang).

Tóm tắt/tác động: `results/burn-trial5/alerts.json` mô phỏng lỗi 25% trong 60 phút, tiêu 4,66% budget 30 ngày. Không có dữ liệu tenant/model hay khách hàng thực tế bị ảnh hưởng.

Timeline theo phút mô phỏng: bắt đầu 7800; ticket tại 7804 (delay 4); page tại 7821 (delay 21); khoảng sự cố cấu hình kéo dài tới 7860. Mốc kết thúc cấu hình không phải bằng chứng người trực đã can thiệp/phục hồi production; không có thời điểm xác nhận/giảm thiểu thực tế.

Nguyên nhân đã xác nhận là đợt tăng error ratio được cấu hình trong replay. Provider outage, quota hoặc quá tải chỉ là giả thuyết khi chưa có log chứng minh. Làm tốt: rule cuối bắt fast/slow, không page blip/chronic, noise 0. Cần cải thiện: trial1 bỏ lỡ fast/slow; trial2 page fast muộn 43 phút; chưa kiểm chứng hành động vận hành/phục hồi. Đây là vấn đề cấu hình và quy trình, không quy lỗi cá nhân.

Action item đề xuất: SRE phụ trách alerts lưu cấu hình/replay regression trong 2 ngày sau review, xác nhận fast/slow page, chronic ticket, blip không page, noise 0. Chủ dịch vụ diễn tập tra correlation_id và phân loại provider/admission trong 7 ngày, hoàn tất khi giải thích được từng nhánh bằng log. Người trực cùng SRE lead diễn tập runbook trong 7 ngày, lưu timeline nhận cảnh báo, thao tác và chỉ số phục hồi. Các việc này chưa được xác nhận hoàn tất.

## Ghi chú dùng AI

Trong quá trình làm lab, AI hỗ trợ giải thích khái niệm, hướng dẫn thực nghiệm và lệnh chạy, chạy kiểm tra/đối chiếu kết quả, lưu và kiểm tra evidence, hỗ trợ sửa cấu hình theo lựa chọn của người học. AI cũng tính p95, tỷ lệ, budget và công suất, đề xuất runbook/postmortem và chỉnh báo cáo theo phản hồi. Người học lựa chọn cấu hình, thực hiện các phép đo được ghi nhận và rà soát kết luận, tổng hợp nội dung theo mẫu.
