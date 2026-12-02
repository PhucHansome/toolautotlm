# Sơ đồ luồng chi tiết — P4 (bán đồ) & Giao dịch Dồn vàng khoá

> Tài liệu bổ trợ cho `SPECPACK_GoldTLM.md`. Phân tích từ mã nguồn thực tế.
> Đường dẫn tính tương đối so với `ThanLongMobile_PC/`.
> Quy ước toạ độ: 1280×720 tuyệt đối (client game PC).

---

## 1. P4 — Luồng bán đồ tại Bỏ Lương (`tlapp/team/p4_ban_do.py::wait_and_click_phase_4`)

Hàm chính: `wait_and_click_phase_4` (bắt đầu ~L1432). Trả về **status**:
`SOLD` (sell_only) · `SUCCESS` (bán + bước mở rộng) · `PARTIAL` (bán xong nhưng không đóng được shop) · `NO_TRAIN_SPOT` (link chat trỏ về thành) · `HIJACKED` · `STOPPED`.

### 1.1 Sơ đồ tổng

```
wait_and_click_phase_4(client_mode, emu_id, ..., auto_healing, sell_only, confirm_npc)
│
├─(A) PC_OFFICIAL: wait_for_arrival_at_dai_ly(poll 3s, max 120s)
│      ARRIVED/OVERDUE → tiếp · STOPPED/HIJACKED → return ngay
│
├─(B) confirm_npc (P6 hồi sinh / ép bán / bán tay)?
│      └─ _p4_confirm_sell_npc: xác minh SÁT NPC (60s ×2 lần gửi lại @GOTO)
│           ├─ ARRIVED → tiếp
│           └─ khác   → _p4_fail_sell_recover(NOT_AT_NPC)  (trị liệu + về bãi)
│
├─(C) on_map_changed("Đại Lý")
│
├─(D) MỞ SHOP:  tap COORD_SHOP_NPC_720  → sleep 2.0s
│               tap COORD_SHOP_NPC_OPTION_720 → sleep PHASE_4_OPEN_SELL_DELAY(4.0–5.4s)
│
├─(E) _ensure_shop_ban_view()  → view Bán + bán nhanh + lọc Trang bị (có kiểm chứng)
│      None → _p4_fail_sell_recover(SHOP_VIEW)  (trị liệu + về bãi)
│
├─(F) Đọc ví BEFORE:  read_gold_with_retry(tries=3, interval=1.5)
│      None → money_before_reliable = False  (sẽ KHÔNG emit delta)
│
├─(G) VÒNG BÁN  (xem 1.2)
│      not sell_success → _p4_fail_sell_recover(STALL/SHOP_CLOSED/...) (trị liệu + về bãi)
│
├─(H) ĐÓNG SHOP có kiểm chứng: 3 lần { đọc shop_view; nếu còn mở → tap COORD_SHOP_CLOSE_720 }
│      không đóng được → return PARTIAL (KHÔNG trị liệu khi shop còn mở)
│
├─(I) sell_only?  → return SOLD  (trưởng pool: bán xong đứng tại Đại Lý, không về bãi)
│
└─(J) EXTENDED STEPS:  (xem 1.4)  → SUCCESS
```

### 1.2 Vòng bán — máy trạng thái

Điều kiện dừng: `is_global_stop` (STOPPED) · `is_hijacked` (HIJACKED) · quá `PHASE_4_SELL_LOOP_MAX_WAIT` (TIMEOUT) · ví đứng yên > `SHOP_SELL_STALL_TIMEOUT` (STALL).

```
while not is_global_stop():
  ├─ is_hijacked() ? → return HIJACKED
  ├─ quá PHASE_4_SELL_LOOP_MAX_WAIT ? → stop_reason=TIMEOUT, break
  ├─ (wallet_last_ok đọc được) và (now-progress_at) > SHOP_SELL_STALL_TIMEOUT ?
  │      → stop_reason=STALL, break
  │
  ├─ sell_attempts++
  ├─ tap COORD_PHASE_4_SELL_LOOP_CLICK_720 (bấm Bán)
  ├─ sleep PHASE_4_SELL_LOOP_INTERVAL (1s, jitter none)
  │
  ├─ capture nếu tới nhịp:  do_wallet mỗi 1s · do_check(túi) mỗi 3s
  │
  ├─ do_wallet: read_money(quiet)
  │      đọc được  → wallet_last_ok = v; wallet_miss_streak=0
  │      khác lần trước → progress_at = now  (coi là "có tiến triển")
  │
  └─ do_check: _read_shop_view()
        │
        ├─ SHOP ĐÓNG giữa chừng:
        │     ví tăng (before tin cậy) HOẶC empty_streak>0
        │         → sell_success=True; emit delta (nếu before tin cậy & >0); break
        │     ngược lại → stop_reason=SHOP_CLOSED; break
        │
        ├─ Sai view Bán (không ban_tab / equip_filter / quick_on):
        │     _ensure_shop_ban_view(allow_open_retry=False)
        │         None → stop_reason=SHOP_VIEW; break
        │     empty_streak = 0
        │
        ├─ LƯỚI RỖNG:
        │     empty_streak++
        │     nếu empty_streak >= SHOP_EMPTY_CONFIRM_POLLS:
        │         sell_success=True
        │         gold_after = read_gold_with_retry(3×1.5) → fallback ví lúc rỗng / wallet_last_ok
        │         clamp gold_after = max(gold_after, wallet_last_ok)
        │         emit delta nếu (before tin cậy) và (delta >= 0, còn âm thì bỏ)
        │         break
        │
        └─ còn đồ: empty_streak = 0

  (ngoài do_check) ví đứng yên > SHOP_SELL_PROGRESS_TIMEOUT ?
        → tap COORD_SHOP_MODAL_CLOSE_720 (đóng popup Mua đang phủ shop) — vô hại ở view Bán
  (mỗi PROGRESS_LOG_INTERVAL=10s) log tiến trình: số click, panel mở?, ví, lỗi chụp
```

**Quy tắc ví (money):**
- Chỉ emit delta khi **`money_before_reliable == True`** và **delta ≥ 0** (bán phải TĂNG vàng).
- Panel "Bỏ Lương" đóng trước lần chụp sau bán → dùng lại `wallet_last_ok` đọc trong lúc bán; lấy mốc cao nhất.

### 1.3 `_ensure_shop_ban_view` — đưa về view Bán

```
_read_shop_view() → shop_open ?
  ├─ đang mở:  strategies = [ban, ban, x_ban] (+ "npc_ban" nếu allow_open_retry)
  └─ chưa mở: strategies = [npc_ban, npc_ban]   (bấm tab khi chưa mở = click đất → chạy loạn)

mỗi strategy:
  ├─ ban      : tap COORD_SHOP_TAB_BAN_720
  ├─ x_ban    : (nếu chưa từng ở view Bán) tap COORD_SHOP_MODAL_CLOSE_720 → tap tab Bán
  └─ npc_ban  : (lần 2) _p4_close_ui_over_npc → tap NPC → tap option → tap tab Bán
  verify ban_tab → complete_view():
        quick_on chưa bật → tap COORD_SHOP_QUICK_SELL_720 → verify
        equip_filter chưa chọn → tap COORD_SHOP_FILTER_EQUIP_720 → verify
        ok → trả state · không đạt → None
```

### 1.4 Extended steps (đường về bãi) — `PHASE_4_EXTENDED_STEPS`

Danh sách bước cấu hình sẵn (click/paste + delay). Nhánh theo `auto_healing`:

```
Với mỗi step (index, action, cx, cy, delay, text):
  is_chat = (cx,cy) == COORD_PHASE_4_CLICK_CHAT_LINE_720

  no_spot (chưa lưu train_spot):
     ở bước chat (index 9) đọc target → nếu là THÀNH → return NO_TRAIN_SPOT
        (chặn cày trong thành — chỉ dựa link chat ở bước 10)

  click:
    ├─ KHÔNG trị liệu & step 5..9  → BỎ QUA (delay=0)
    ├─ CÓ trị liệu & step == 5:
    │      tap (632,700) link NPC trị liệu → on_chat_target_found (hẹn bật P5 sau 10s)
    │      wait_for_npc_button(icon "..." + đứng yên 2 vòng)
    │         ARRIVED → tap (844,478) → sleep 2s → 3×( tap (450,417) + sleep 2s )
    │         không tới → bỏ trị liệu, đi tiếp
    ├─ CÓ trị liệu & step 6..9 → BỎ QUA (delay=0)
    └─ còn lại (1-4, 10) → tap; nếu là bước chat (10) → on_chat_target_found

  paste: text = step text | get_train_spot() (chặn toạ độ thành) → tap ô chat → type

  Sau step == 9:
    ├─ đọc chat target → PHÓ BẢN? (khớp PHOBAN_CONFIGS)
    │      → _execute_phoban_flow(...) · GATE_NOT_REACHED/STOP/HIJACKED → dừng
    │      → return SUCCESS (bỏ bước 11)
    ├─ lưu _current_train_target (x,y,map) từ dòng chat
    └─ _try_phase_4_branch_teleport(...) (Truyền về gần bãi nếu map trong bảng)
```

> **Vì sao phải đóng shop có kiểm chứng trước khi trị liệu:** bước trị liệu bấm `(450,417)`; nếu shop còn mở ở **view Mua** thì cú click đó mở popup mua và acc đứng im (lỗi 10:27 đã ghi nhận).

---

## 2. Dồn vàng khoá — Giao dịch

### 2.1 Thứ tự cờ / khoá liên-acc (`tlapp/state/runtime.py`)

```
Sub                          Leader                         Shared flags
────────────────────────────────────────────────────────────────────────────
acquire_pool_trip(emu)  ──────────────►  pool_trip_owner() == sub
clear_pool_trade_flags
   [state=?]
                              _pt_leader_round: thấy popup xin GD
                                         → click Xác nhận
   _pt_sub_round: nạp đồ → Khóa
   set state=LOCKED ───────────────────►  wait state in (LOCKED, ABORT)
                                         Khóa (leader)
                                         set leader_locked=True
   _pt_do_trade ───────────────────────  _pt_do_trade (cả 2 bấm Giao dịch)
   cửa sổ đóng → state=AT_FARM ────────►  thấy AT_FARM → thoát vòng nhận
release_pool_trip(emu)  ◄── finally ───  release_pool_trip(owner) + clear flags
```

- **Mỗi lúc đúng 1 phụ ngoài bãi** (`acquire_pool_trip` FIFO).
- Trưởng **hạ `set_pool_leader_ready(False)`** ngay khi rời điểm chờ đi bán → phụ kế không rời bãi sớm.
- `release_pool_trip` nằm trong **`finally`** → chết/hijack/dừng giữa chừng cũng nhả gate, phụ không kẹt.

### 2.2 Phụ — `_run_pool_sub_trip` (`tlapp/bot/p_pool.py`)

```
if không có get_train_spot() → dừng + báo user
try:
  acquire_pool_trip(is_stop_fn) ──► không được → false
  clear_pool_trade_flags
  emit POOL_SUB
  _pool_wait_leader_ready()  ── STOP → false · !=READY → train tiếp (true)
  _pool_stop_train()          ── fail → bỏ lượt (train tiếp)
  _run_phase_3()  (P3 phù về Đại Lý, P4-short đưa sát điểm chờ)
  _pool_stand_at_wait_point()  ── chưa đúng chỗ → _pool_goto_wait_point()
  _pool_wait_leader_at_point() ── chưa tới → _pool_back_to_farm_after_trip(heal=False)
  total = _pt_sub_trade_all()          (xem 2.3)
  set state=AT_FARM
  _pool_back_to_farm_after_trip()      (trị liệu + về bãi)
except _HijackNow:
  _pool_revive_heal_return()  (hồi sinh → trị liệu → về bãi, KHÔNG bán)
finally:
  release_pool_trip()   "🔓 Phụ nhả lượt"
```

### 2.3 Phụ — `_pt_sub_trade_all` / `_pt_sub_round` (`tlapp/bot/p_pool_trade.py`)

```
total=0; rnd=0; fails=0
while not stop:
  rnd++
  emit POOL_TRADE
  (st, placed) = _pt_sub_round()
     ├─ OK      : total += placed
     │            placed < _FILL_MAX (hết đồ giữa chừng) → return total
     │            else → tiếp vòng mới
     ├─ EMPTY   : return total            (tab Trang bị hết đồ)
     ├─ CANCEL  : return total            (game hủy — túi trưởng đầy)
     ├─ FAIL    : fails++; >=3 → return total · else sleep 5s, tiếp
     └─ sleep _ROUND_GAP_S
```

`_pt_sub_round` (1 vòng mời→nạp→Khóa→Giao dịch):

```
clear_pool_trade_flags
if cửa sổ GD còn mở → _pt_close_window
if _pool_auto_state() is True → _pool_set_auto(False)   (auto còn đánh = nút Khóa bị reset)
_pt_sub_open_trade()  ── fail → close, FAIL
chờ _WINDOW_SETTLE_S (cửa sổ hiện xong; bấm sớm = xuyên xuống map)
_pt_select_equip_tab()
placed = _pt_fill_items()   (tối đa _FILL_MAX=9 ô; nút "Đặt lên" đứng yên ≤3px mới bấm)
   placed == 0 → set state=ABORT; close; return EMPTY
_pt_lock_kept(placed)  ── Khóa + đọc nút Giao dịch đỏ; chưa giữ → tắt auto + Khóa lại; fail → FAIL
set state=LOCKED
_pt_wait_leader_lock() (chưa thấy vẫn bấm)
_pt_do_trade(_DO_WAIT_S)
   thấy băng đỏ "GIAO DỊCH TỰ ĐỘNG HỦY" → _pt_cancel_seen=True → CANCEL
   cửa sổ không đóng → close tay → FAIL
   đóng được → OK
```

### 2.4 Trưởng — 2 chế độ

**Chế độ A — trưởng đứng điểm chờ (không train)** `_run_leader_wait_mode`:

```
loop:
  P1 (idempotent — cần có Quân Đoàn trước khi chat @GOTO)
  emit POOL_WAIT
  _pool_leader_take_post()  ── fail → sleep 15s, lặp
  _run_pool_leader_receive()
     loop:
       resume? → P1 → take_post
       force_sell? → bỏ qua ("lệnh bán chỉ áp dụng cho phụ")
       not get_pool_leader_ready() → take_post (về lại điểm chờ)
       owner = pool_trip_owner()
           None / ==self → sleep 2s
           else → _pool_leader_serve(owner)  finally release_pool_trip + clear flags
     except _HijackNow → set leader_ready False → _pool_revive → trị liệu (tại NPC nếu sát) → về điểm chờ
```

**Chế độ B — trưởng cùng train (chu kì riêng)** `_run_leader_train_mode`:

```
loop (vòng trưởng #n):
  _start_scanner(p6=True)
  chu kì 1: P1 → P2(lấy bãi) → turn_on_auto
  chu kì n: turn_on_auto → (force_restart? P1) → P2(về Đại Lý)
  r = _countdown_after_arrival()   (ghi T0 chung cho phụ qua _countdown)
     False→return · SKIP→sleep 2s · RESUME→P1+P2(force_first) rồi tiếp
  ── hết chu kì ──
  _acquire_turn()  (1 seller/lúc)
     P3  → _pool_leader_sell_once()  (P4 sell_only, confirm_by='npc')
           trưởng bán lô của mình → nếu Trị liệu → _pool_sub_heal
  _release_turn()
  _run_pool_leader_cycle_serve():
     _pool_leader_take_post()
     loop: owner=pool_trip_owner()
           có phụ → _pool_leader_serve(owner) (finally release gate)
                     served++ ; đủ total_subs HOẶC im lặng POOL_ROUND_IDLE_S → break
     set leader_ready False
     _pool_return_to_farm() → BACK: đặt _count_anchor_at=now (T0 mới tính từ lúc về bãi)
```

### 2.5 Trưởng — phục vụ 1 phụ `_pool_leader_serve(owner)`

```
set_pool_waiting(False)
loop:
  resume? → P1 → take_post
  pool_trip_owner() != owner → break
  _pt_leader_round():
     ├─ locate popup "xin giao dịch" → click Xác nhận
     ├─ _pt_wait_window(reconfirm=True)
     ├─ chờ state in (LOCKED, ABORT)
     │     ABORT → close, giữ AT_FARM nếu có → return False
     ├─ Khóa + set leader_locked
     └─ _pt_do_trade() → băng đỏ = cancel → False ; đóng cửa sổ = True
  phụ đặt AT_FARM → break
set_pool_leader_ready(False)   (phụ kế không rời bãi)
_acquire_turn() → _pool_leader_sell_once() → _release_turn()
nếu bán dở & shop còn mở → đóng shop
_pool_leader_take_post()  (về lại điểm chờ)
set_pool_waiting(True)
```

### 2.6 Hồi sinh trong pool — `_pool_revive_heal_return`

```
_pool_revive()  (P6)
  ├─ _p6_at_healer? → _p6_heal_here()          (đã sát NPC → bấm tại chỗ)
  └─ else          → _p6_heal_and_return_farm() (chat lại vị trí trị liệu → trị liệu → về bãi)
Trưởng đứng điểm chờ (Đại Lý) → không có bãi: chỉ trị liệu rồi về điểm chờ.
```

---

## 3. Bảng status → hành động tầng trên

| Phase / hàm | Status | Ý nghĩa | Tầng trên làm gì |
|---|---|---|---|
| P4 sell | `SOLD` | sell_only bán xong | trưởng pool đi nhận/bán tiếp |
| P4 sell | `SUCCESS` | bán + đã về bãi | kết thúc chu kì, bật auto lại |
| P4 sell | `PARTIAL` | bán xong, không đóng shop | dừng, tránh trị liệu khi shop mở |
| P4 sell | `NO_TRAIN_SPOT` | link chat trỏ về thành | dừng, không cày trong thành |
| P4 sell | `HIJACKED` / `STOPPED` | P6 chen ngang / user dừng | hồi sinh / thoát |
| `_pt_sub_round` | `OK/EMPTY/CANCEL/FAIL` | kết quả 1 vòng giao dịch | cộng món / dừng lượt / retry |
| `_pool_leader_serve` | `OK/FAIL/STOP` | lượt trọn / bán lỗi / dừng | nhả gate, chờ phụ kế |
| `_pool_return_to_farm` | `BACK/NO_SPOT/FAIL` | về bãi / chưa lưu bãi / không xác nhận | đặt T0 mới / dừng + báo user |