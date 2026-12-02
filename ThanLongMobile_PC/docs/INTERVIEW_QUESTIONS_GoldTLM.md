# Ngân hàng câu hỏi phỏng vấn — GoldTLM

> File luyện phỏng vấn, tách từ `SPECPACK_GoldTLM.md`. Vai trò: **Senior Software Architect & Technical Interviewer**.
> Cách dùng: trả lời mẫu học ý chính (không học thuộc lòng), nắm **Bẫy** để không bị đào sâu làm lộ chỗ yếu.
> Nguyên tắc trả lời: chỉ nói đúng cái có trong code; phần chưa xong nói thẳng + nêu hướng nâng cấp.

---

## Nhóm 0 — Mở đầu & tự giới thiệu dự án

**Q0.1. Giới thiệu ngắn về dự án trong 60 giây.**
- Mẫu: GoldTLM là tool tự động hoá game Thần Long Mobile trên PC Windows, điều khiển nhiều cửa sổ game **ngầm, không chiếm chuột, không cướp focus**. Kiến trúc 3 tầng: điều khiển OS (PostMessage + Frida virtual cursor + PrintWindow), logic game theo pha P1–P6, và vòng đời auto đa luồng + PyQt5 UI. Ngoài acc lẻ, có chế độ **Dồn vàng khoá** điều phối 1 trưởng + tối đa 5 phụ với hàng đợi FIFO.
- **Bẫy:** "Điểm khó nhất?" → không phải logic game mà là cơ chế click/gõ ngầm khi cửa sổ nền + độ bền OCR.

**Q0.2. Quy mô & công nghệ?**
- Mẫu: ~36.900 LOC Python, PyQt5, OpenCV, pytesseract, win32 + ctypes, Frida; đóng gói PyInstaller onedir + chữ ký Ed25519 chống sửa.

---

## Nhóm 1 — Kiến trúc & tổ chức code

**Q1.1. Vì sao dùng mixin composition?**
- Mẫu: để tách một file khổng lồ ban đầu thành các file theo trách nhiệm (P1..P6, pool, countdown) mà **giữ nguyên API cũ** (`run_phase_1/2`…) → giảm rủi ro hồi quy khi tách.
- **Bẫy:** "Nhược điểm?" → coupling ngầm (mixin gọi `self.<method>` của mixin khác), `import *` gây namespace phẳng, khó test. Hướng: interface/`Protocol` + composition object.

**Q1.2. Trạng thái liên-acc đặt ở đâu?**
- Mẫu: `tlapp/state/runtime.py` — hijack, global_stop, lượt P4 (FIFO), pool trip (FIFO), leader_ready, T0 chung, train_spot. Bảo vệ bằng lock threading.
- **Bẫy:** "Sao không dùng DB?" → hiện chỉ RAM; đây là thiếu sót (persist config chưa có).

**Q1.3. Ba tầng giao tiếp của tool là gì?**
- Mẫu: (1) điều khiển OS (controller/inject/arranger/hooks); (2) logic game (TeamManager pha P1–P6); (3) vòng đời + UI (PCAutoThread + PyQt5). Ngoài ra Supabase cho license/phiên/phiên bản.

---

## Nhóm 2 — Điều khiển cửa sổ & click ngầm (câu "ăn điểm")

**Q2.1. Làm sao click vào game mà không chiếm chuột/focus?**
- Mẫu: `PostMessage` WM_MOUSEMOVE/DOWN/UP vào hwnd; nhưng game đọc chuột qua `GetCursorPos` → hook Frida trả **virtual cursor**; Ctrl giả qua `GetKeyState`; chụp bằng PrintWindow. Chuột thật đứng yên, cửa sổ nền vẫn nhận lệnh.
- **Bẫy:** "Game chống PostMessage?" → thừa nhận rủi ro; build 126 chưa thấy chặn; nếu có phải đổi cơ chế.

**Q2.2. Vì sao định danh cửa sổ bằng process+class, không title?**
- Mẫu: title trùng ("thần long" trên tab browser) → nhận nhầm. process exe + class chính xác.
- **Bẫy:** "Đổi engine?" → cần mapping/whitelist class.

**Q2.3. Cơ chế xếp cửa sổ & click-through hoạt động ra sao?**
- Mẫu: mọi game 1280×720 cùng rect; MAIN trên nhận chuột thật; các cửa sổ khác `WS_EX_TRANSPARENT` xuyên click; park offscreen khi tool ẩn/alt-tab; tôn trọng `_modal_popup`.
- **Bẫy:** "Z-order tranh chấp?" → `ForegroundWatcher` + arranger loop.

**Q2.4. `GameClickBlocker` để làm gì?**
- Mẫu: `WH_MOUSE_LL` chặn chuột thật rơi vào vùng game đang auto để không phá flow; chỉ chặn khi MAIN đang chạy & không pause.

---

## Nhóm 3 — Vòng đời auto & đa luồng

**Q3.1. Một chu kì của acc lẻ diễn ra thế nào?**
- Mẫu: chu kì 1 P1→P2(lấy bãi)→bật auto; chu kì n P2(về Đại Lý)→countdown(jitter)→hết giờ xin lượt P4 FIFO→P3(phù về)→P4(bán Bỏ Lương)→nhả lượt→về bãi→lặp.
- **Bẫy:** "Làm sao resume đúng chỗ?" → `_saved_elapsed` + giữ `_cycle_total`, cày nốt phần còn lại.

**Q3.2. Stop / Pause / Hijack khác nhau?**
- Mẫu: `global_stop` (dừng hẳn, sleep kiểm 50ms) · `is_paused` (bù `start+=0.5` giữ tổng chu kì) · `hijack` (P6 chen ngang, raise `_HijackNow`). Reset cờ ở `run()` đầu phiên để không kẹt từ lần trước.

**Q3.3. P6 chen ngang giữa lúc bán thì sao?**
- Mẫu: vòng bán kiểm `is_hijacked` → return HIJACKED; tầng trên `_handle_hijack` hồi sinh **không chờ lượt** (popup có đếm ngược), xong chạy lại chu kì.

**Q3.4. Vì sao nhiều acc OCR không làm treo máy?**
- Mẫu: `_OCR_SEMAPHORE(2)`; poll túi 3s/lần thay vì mỗi vòng; clipboard `acquire(timeout=30)`; sleep có check stop.
- **Bẫy:** "Nút thắt thật?" → RAM 90–95% (máy 15.8GB), không phải CPU.

**Q3.5. Đảm bảo 1 acc về bán/lúc thế nào?**
- Mẫu: FIFO `acquire_p4_turn` / `acquire_pool_trip` + lock; release trong `finally` nên chết giữa chừng không kẹt.

---

## Nhóm 4 — Chi tiết pha game (đào sâu)

**Q4.1. P1 phân biệt 2 case quân đoàn ra sao?**
- Mẫu: CASE_1 (popup xác nhận đỏ ≥ ngưỡng + nền be vàng đặc trưng ×2) vs CASE_2 (vào thẳng). CASE_1 bấm "Xác nhận chủ nhân" rồi đóng X.
- **Bẫy:** "Phân biệt dựa gì?" → màu/ngưỡng (có rủi ro khi theme đổi); diamond là blind-click log-only.

**Q4.2. P3 làm gì khi Mở rộng mà thanh skill vẫn thu gọn?**
- Mẫu: **không** click 2 ô skill (trúng đất → chạy loạn); bỏ vòng, thử lại. Đây là guard chống lỗi thật.
- **Bẫy:** "Sao biết thanh skill mở?" → template icon skill trong ROI + threshold.

**Q4.3. P4 chống "bán mù" thế nào?**
- Mẫu: `_ensure_shop_ban_view` kiểm chứng view Bán trước khi bán; vòng bán có stall detection (ví không tăng 30s → kick popup, 90s → dừng), timeout tổng, log tiến trình 10s; đọc ví before/after + quy tắc chỉ emit delta ≥ 0.
- **Bẫy:** "Panel đóng trước khi đọc ví after?" → dùng `wallet_last_ok` đọc trong lúc bán, lấy mốc cao nhất.

**Q4.4. Vì sao phải đóng shop có kiểm chứng trước trị liệu?**
- Mẫu: bước trị liệu bấm (450,417); shop còn mở ở view Mua thì cú click mở popup mua, acc đứng im (lỗi 10:27). Đóng không được → trả PARTIAL, không trị liệu.

**Q4.5. P4 phát hiện Phó Bản ở đâu?**
- Mẫu: sau bước 9 đọc dòng chat, khớp `PHOBAN_CONFIGS` (Thiên Long Tự id 1000 / Mộ Dung id 1500) → `_execute_phoban_flow` theo luật cổng (GATE_NOT_REACHED = dừng, không bấm mù).

**Q4.6. P5 và P6 khác nhau thế nào về cơ chế?**
- Mẫu: P5 "Chú ý" = 3 template (title+nút), bấm Xác nhận, **không hijack**. P6 Trọng Thương = scanner set hijack, thread chính raise `_HijackNow`, hồi sinh → lên ngựa (toggle, click 1 lần) → @GOTO NPC trị liệu → trị liệu → về bãi.
- **Bẫy:** "P5 bật khi nào?" → sau link khoảng 10s (khi di chuyển), P6 chạy ngay.

---

## Nhóm 5 — Dồn vàng khoá & giao dịch (đào sâu)

**Q5.1. Dồn vàng khoá hoạt động thế nào?**
- Mẫu: phụ cày riêng; hết chu kì xin `acquire_pool_trip` (FIFO 1/lúc) → chờ `pool_leader_ready` → P3 về Đại Lý → đứng điểm chờ → giao dịch → trị liệu → về bãi → release. Trưởng gom rồi bán 1 lần, nhả gate sau khi bán xong + về điểm chờ.

**Q5.2. Thứ tự cờ khi giao dịch?**
- Mẫu: sub state `LOCKED` → leader thấy LOCKED/ABORT → leader `leader_locked=True` → cả 2 `_pt_do_trade` → cửa sổ đóng → sub set `AT_FARM` → leader thấy AT_FARM thoát vòng nhận → `finally` release gate.

**Q5.3. Băng đỏ "Giao dịch tự động hủy" xử lý ra sao và vì sao?**
- Mẫu: thấy băng đỏ là **dừng NGAY** (`_pt_cancel_seen`), không bấm Giao dịch thêm, đóng cửa sổ → CANCEL, kết thúc lượt để trưởng bán rồi chu kì sau gửi lại. Vì trước đây coi "cửa sổ đóng = thành công" → phụ gửi lại 9 món vô hạn (livelock).

**Q5.4. Vì sao nạp dưới 9 ô thì dừng lượt?**
- Mẫu: `_FILL_MAX=9`; nếu vòng cuối nạp < 9 = tab Trang bị hết đồ → dừng ngay, phụ set AT_FARM về bãi, không cần dò EMPTY vòng mới.

**Q5.5. Khóa bị reset (nút Giao dịch xám) thì sao?**
- Mẫu: `_pt_lock_kept` đọc nút Giao dịch; chưa giữ → tắt auto (`_pool_set_auto(False)`) + Khóa lại 1 lần; vẫn fail → bỏ lượt. Lý do: auto còn đánh làm nút Khóa reset.

**Q5.6. Trưởng "cùng train" khác "đứng điểm chờ" thế nào?**
- Mẫu: cùng train → cày chu kì riêng, ghi T0 chung (`set_pool_round`), hết chu kì P3→bán lô mình (`sell_only`)→`_run_pool_leader_cycle_serve` nhận phụ (đủ `pool_subs_total` hoặc im lặng `POOL_ROUND_IDLE_S`) → về bãi đặt `_count_anchor_at` (T0 mới). Đứng điểm chờ → P1 rồi chờ phụ, không về bãi.

**Q5.7. Phụ neo nhịp theo T0 của trưởng ra sao?**
- Mẫu: `_pool_round_plan` chờ T0 (tối đa `POOL_ROUND_WAIT_S`), neo `t0 + POOL_SUB_STAGGER_S*(index+1)`, mỗi T0 dùng 1 lần (`_pool_round_used_t0`) tránh đếm 0s; mốc cũ >600s bỏ.

---

## Nhóm 6 — Hiệu năng, độ bền, trade-off

**Q6.1. Phần nào làm sơ sài/chưa xong?**
- Mẫu thẳng thắn: (1) không persist config; (2) toạ độ/ngưỡng hardcode; (3) phụ thuộc OCR/theme; (4) mixin coupling, 0 unit test; (5) FIFO 1 máy; (6) anon key client-side.
- **Bẫy:** "Vì sao để vậy?" → ưu tiên ship flow thật, đo live; nợ kỹ thuật có chủ đích.

**Q6.2. Rủi ro lớn nhất khi vận hành live là gì?**
- Mẫu: OCR false-negative (đọc sai map/dòng chat) và UI game đổi (theme/coords). Giảm thiểu: multi-variant OCR + weighted vote, stuck detection, rescue, verify từng bước; nếu sai thì dừng an toàn hơn bấm mù.
- **Bẫy:** "Có metric không?" → chưa; nên thêm tỉ lệ thành công từng bước để phát hiện hồi quy.

**Q6.3. Nếu refactor, ưu tiên gì?**
- Mẫu: (1) tách vision/OCR thành service có cache + test ảnh mẫu; (2) interface pha game; (3) persist config; (4) giảm phụ thuộc toạ độ cứng; (5) metrics/hồi quy.

**Q6.4. Bảo mật & tính toàn vẹn?**
- Mẫu: manifest Ed25519 chặn sửa binary (khoá ký offline, gitignored, không ship); đăng nhập DPAPI; Supabase RPC có fail-open cho lỗi mạng để không đá user oan. *Thiếu:* anon key client-side (đặc thù), nên siết RLS.

---

## Nhóm 7 — Câu tình huống (behavioral kỹ thuật)

**Q7.1. "Trưởng không tới được điểm bán" — bạn điều tra thế nào?**
- Mẫu: đọc log tiến trình P4 (panel mở?, ví, số click); kiểm gate `wait_for_arrival_at_dai_ly`; kiểm `_p4_confirm_sell_npc` (có sát NPC?); kiểm stall/popup che shop; kiểm OCR dòng chat/target. So khớp build đang chạy (CreationDate + log mới) với source.

**Q7.2. Phụ bị kẹt chờ lượt mãi — nguyên nhân?**
- Mẫu: gate không được release (trưởng chết/lỗi giữa `_pool_leader_serve`); đã bọc `finally release_pool_trip`; `leader_ready` kẹt False (lượt trước không tới điểm chờ) → trưởng `_pool_leader_take_post` lại. Kiểm `pool_trip_owner` + flags.

**Q7.3. Resume sau khi alt-tab/đóng tool?**
- Mẫu: pause bù giờ trong countdown; resume giữ `_cycle_total`, cày nốt; pool resume có luồng riêng (P1 rồi nhận tiếp / phụ cày nốt).

---

## Checklist tự kiểm trước khi trả lời

- [ ] Nói đúng **có/không có trong code**, không bịa tính năng.
- [ ] Mỗi tính năng nêu được **file + hàm** và **trigger**.
- [ ] Nêu được **1 điểm yếu thật** + **1 hướng nâng cấp** cho mỗi chủ đề lớn.
- [ ] Khi bị hỏi "vì sao", trả lời bằng **trade-off** (độ bền vs tốc độ, đơn giản vs sạch).
- [ ] Không nhận "đã có unit test / đã persist config / đa máy" khi thực tế chưa có.