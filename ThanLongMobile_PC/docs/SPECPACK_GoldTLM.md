# SpecPack — GoldTLM (Thần Long Mobile Auto, bản PC)

> Tài liệu đặc tả kỹ thuật + ngân hàng câu hỏi phỏng vấn, phân tích từ mã nguồn thực tế trong `ThanLongMobile_PC/`.
> Đường dẫn trong tài liệu tính tương đối so với thư mục `ThanLongMobile_PC/`.

---

# PART 1 — TỔNG QUAN DỰ ÁN, TECH STACK & KIẾN TRÚC, LUỒNG CHÍNH

## 1.1 Mục đích cốt lõi & bài toán thực

**GoldTLM** là công cụ tự động hoá chạy trên **PC Windows**, điều khiển cùng lúc nhiều cửa sổ game **"Thần Long Mobile"** (client PC Official) để:

- Tự vào game, tạo đội/quân đoàn, gửi `@GOTO` tới bãi train, bật auto-đánh, cày theo **chu kì** (mặc định 10 phút), hết chu kì thì **phù về Đại Lý**, **bán đồ cho NPC Bỏ Lương**, rồi quay lại bãi cày — lặp vô hạn.
- Điều phối **nhiều acc** (1 "trưởng" + tối đa 5 "phụ") theo cơ chế **"Dồn vàng khoá"**: phụ cày riêng, hết chu kì thì mang đồ về giao dịch cho trưởng; trưởng gom đồ bán một lần. Có **hàng đợi FIFO** để mỗi lúc chỉ 1 acc về bán/giao dịch.
- Tự xử lý **Trọng Thương (chết)** (P6) và popup **"Chú ý"** (P5) chen ngang giữa luồng.

**Bài toán kỹ thuật thực sự** (phần khó nhất): điều khiển game **hoàn toàn ngầm, 100% không chiếm chuột, không cướp focus** của người dùng — người dùng vẫn dùng máy bình thường trong khi tool bấm/click/gõ phím vào nhiều cửa sổ game chạy nền. Đây là lý do tồn tại các module `core/controller.py`, `core/inject.py` (Frida hook), `ui/arranger.py`, `ui/win32hooks.py` — không phải "game logic" mà là "điều khiển hệ điều hành".

## 1.2 Người dùng mục tiêu

- Người vận hành tool cày game nhiều acc trên 1 máy Windows (thường 1 trưởng + vài phụ).
- Cần tool chạy nền, không được làm gián đoạn việc khác trên máy.
- Trình độ kỹ thuật trung bình–khá: biết bật game, chọn cửa sổ, bấm Play, đọc log trên UI.

## 1.3 Tech Stack

| Thành phần | Công nghệ | Ghi chú |
|---|---|---|
| Ngôn ngữ | Python 3 | ~36.900 LOC trong `ThanLongMobile_PC/` |
| GUI | **PyQt5** (`QMainWindow`, mixin) | Bảng nhân vật, biểu đồ vàng, tab cấu hình, log |
| Thị giác máy tính | **OpenCV** (`cv2`) template matching + HSV color-ratio | Nhận diện nút/NPC/popup/icon |
| OCR | **pytesseract** (Tesseract) | Đọc tên map, toạ độ, tên nhân vật, ví vàng, link chat |
| Điều khiển cửa sổ Win32 | `ctypes` + `win32gui/win32api/win32con` | PostMessage/SendMessage, SetWindowPos, hooks |
| Hook input (virtual cursor/Ctrl) | **Frida** (`tlapp/core/inject.py`) | Hook `GetCursorPos`, `GetKeyState`… để click/gõ ngầm |
| Đóng gói | **PyInstaller** (onedir) + `build_tools/sign_manifest.py` (Ed25519) | Mã hoá SHA-256 manifest chống sửa file |
| Backend | **Supabase** qua `requests` (RPC) | Đăng nhập, kiểm phiên, phiên bản, báo build |
| Lưu đăng nhập | **Windows DPAPI** (`win32crypt`) | Token đăng nhập lưu mã hoá theo user |

## 1.4 Tổ chức thư mục / module (kiến trúc mixin composition)

```
main.py                      # entry: 3 cổng (integrity → version → login) → MainWindow
config.py                    # toàn bộ hằng số: toạ độ, map, chu kì, ngưỡng
api_client.py                # Supabase RPC client
license_checker.py           # đăng nhập / license
login_dialog.py              # dialog đăng nhập
integrity_check.py           # kiểm manifest chữ ký (chặn khởi động nếu bị sửa)
pc_controller.py             # facade: controller_for_hwnd(hwnd)

tlapp/
├── core/
│   ├── controller.py        # PCController: capture/click/drag/type/ctrl_combo
│   ├── inject.py            # Frida CursorHook (virtual cursor + Ctrl giả)
│   └── capture.py           # PrintWindow/capture fallback
├── team/                    # "TeamManager" — logic từng pha game (LD+PC dùng chung)
│   ├── manager.py           # TeamManager ghép các mixin
│   ├── kernel.py            # constants, import chung (*)
│   ├── core.py              # TMCore: sleep+pump, click/chat primitive, OCR preprocess
│   ├── reads.py             # đọc vàng/tên/map
│   ├── army.py              # quân đoàn/đội
│   ├── templates.py         # template/ROI plumbing
│   ├── p1_quan_doan.py      # P1
│   ├── p2_chat_goto.py      # P2 (chat @GOTO)
│   ├── p3_ve_dai_ly.py      # P3 (phù về Đại Lý)
│   ├── navigation.py        # đọc vị trí + chờ tới đích (dùng chung P2/P3/P4)
│   ├── p4_ban_do.py         # P4 (bán đồ, Phó Bản, gate tới đích)
│   ├── p5_canh_bao.py       # P5 (popup "Chú ý")
│   └── p6_trong_thuong.py   # P6 (Trọng Thương/hồi sinh)
├── bot/                     # "PCAutoThread" — vòng đời auto theo acc
│   ├── flow.py              # PCAutoThread ghép các mixin
│   ├── context.py           # import chung + _HijackNow
│   ├── session.py           # BotCore: run(), classic mode, hijack
│   ├── p1_quan_doan.py…p4_ban_do.py  # wrapper mỗi pha
│   ├── p_pool.py            # BotPool: Dồn vàng khoá (trưởng/phụ)
│   ├── p_pool_trade.py      # BotPoolTrade: giao dịch
│   ├── countdown.py         # đếm ngược chu kì + jitter + mốc chung T0
│   └── trade_card.py        # nhận diện thẻ giao dịch
├── state/runtime.py         # trạng thái toàn cục: hijack, stop, lượt P4, pool trip, train_spot
├── ui/
│   ├── main_window.py       # MainWindow ghép mixin
│   ├── build.py/layout.py/foreground.py/click_block.py/windows.py …
│   ├── handlers/            # build, table, popup, chart, bot_control, bot_signals, initial, system
│   ├── widgets.py           # LineChartWidget (100-step + tooltip)
│   ├── threads.py           # license/session/version/preview/name-scan threads
│   ├── arranger.py          # xếp cửa sổ game 1280×720, click-through
│   └── win32hooks.py        # GameClickBlocker (WH_MOUSE_LL), ForegroundWatcher
└── threads/scanner.py       # PCScannerThread (P5/P6 nền, 4s)
```

**Điểm kiến trúc quan trọng:** dùng **mixin composition** thay vì kế thừa sâu:

- `class PCAutoThread(BotCore, BotP1, BotP2, BotP3, BotP4, BotPool, BotPoolTrade, BotCountdown, QThread)` — mỗi mixin = một nhóm trách nhiệm, gộp thành 1 thread/luồng auto cho 1 acc (`tlapp/bot/flow.py`).
- `class TeamManager(TMCore, TMReads, TMArmy, TMTemplates, TMP1…TMP6, TMNavigation)` — gộp logic từng pha thành 1 "API" duy nhất (`tlapp/team/manager.py`).
- `class MainWindow(UIBuild, UILayout, UIForeground, UIClickBlock, UIWindows, UITable, UIBotControl, UIBotSignals, UIChart, UIPopup, UIInitial, UISystem)` (`tlapp/ui/main_window.py`).

> **Đánh giá thẳng thắn:** mixin composition ở đây **không phải DI sạch** — nhiều method của mixin này gọi thẳng `self.<method>` của mixin khác (coupling ngầm, không rõ hợp đồng). Ưu: tách file dễ đọc, giữ API cũ sau khi tách khỏi file khổng lồ. Nhược: khó test đơn vị, khó suy luận phụ thuộc, `import *` từ `kernel.py`/`context.py` gây "namespace phẳng" khó trace. Hướng nâng cấp: định nghĩa `Protocol`/interface cho từng nhóm trách nhiệm, hoặc chuyển sang **composition qua object** (self.nav, self.shop…) thay mixin.

## 1.5 Quản lý trạng thái

Hai tầng:

1. **Trạng thái toàn cục liên-acc** trong `tlapp/state/runtime.py`: cờ `hijack`, `p6_detected`, `global_stop` (theo `emu_id`), **lượt P4** (`acquire_p4_turn`/`release_p4_turn`), **lượt pool trip** (`acquire_pool_trip`/`release_pool_trip`, FIFO), `pool_leader_ready`, `pool_round` (T0 chung), `train_spot` mỗi acc. Dùng lock/`threading` để an toàn đa luồng.
2. **Trạng thái cục bộ mỗi acc** nằm trong `PCAutoThread` (config dict, `_saved_elapsed`, `_cycle_total`, `money_deltas`, `last_known_gold`…) và trong **dict widget** ở tầng UI (theo `hwnd`).

## 1.6 Lưu trữ dữ liệu / cấu hình

- **Không có DB cục bộ.** Cấu hình/phiên chạy **chỉ trong RAM**: `DEFAULT_SETTINGS` trong `config.py`, config dict dựng từ widget (`_build_config` trong `tlapp/ui/handlers/bot_control.py`), lịch sử vàng trong dict `money_history`.
- **Đăng nhập** lưu bằng DPAPI (`win32crypt.CryptProtectData`) ra file, giải mã khi mở app.
- **Backend Supabase** lưu license/phiên/phiên bản (server-side), không phải nơi lưu cấu hình chạy.
- **File debug** (`debug_*.png`) ghi ra `LOCATION_DEBUG_DIR` để hậu kiểm; dọn đầu phiên (trừ `debug_money_wallet.png`, `pool_trade_*_fail.png`).

> **Khoảng trống thật:** cấu hình mỗi acc (chu kì, trị liệu, tổ đội…) **không được persist** — mở lại app phải cấu hình lại. Đây là thiếu sót thực tế, nên bổ sung lưu JSON/SQLite theo tên nhân vật.

## 1.7 Giao tiếp hệ thống / API / tiến trình nền

**a) Điều khiển game không chiếm chuột** (trái tim của tool) — `tlapp/core/controller.py`, `tlapp/core/inject.py`:

- **Định danh cửa sổ game** bằng **process exe + window class**, KHÔNG bằng title (tránh nhận nhầm tab trình duyệt tên "thần long").
- `capture()` ưu tiên **PrintWindow** (chụp cửa sổ nền không cần foreground).
- `click_720(cx,cy)` = `_click_background`: đổi toạ độ client → screen, **set virtual cursor qua Frida** (hook `GetCursorPos` để game đọc được vị trí chuột giả), rồi `PostMessage` `WM_MOUSEMOVE/WM_LBUTTONDOWN/WM_LBUTTONUP` vào `hwnd` (+ child). Chuột thật không di chuyển.
- `drag_720`, `type_text` (`WM_CHAR` từng ký tự hoặc clipboard+Ctrl+V), `ctrl_combo` (Ctrl giả qua Frida `set_ctrl` + `SendMessageTimeout`).
- **Frida hook** trong `_HOOK_JS`: `GetCursorPos/GetMessagePos/GetCursorInfo/GetForegroundWindow/GetActiveWindow/GetKeyState/GetAsyncKeyState/GetKeyboardState/TranslateMessage` — để game tin là chuột/phím đang ở đúng chỗ dù cửa sổ nền.

**b) Quản lý cửa sổ** — `tlapp/ui/arranger.py` + `win32hooks.py`:

- Mọi cửa sổ game ép về **1280×720 tuyệt đối**, cùng toạ độ; MAIN ở trên cùng nhận chuột thật, các cửa sổ khác xuống dưới + **`WS_EX_TRANSPARENT`** (click xuyên qua). Khi tool ẩn/thu nhỏ/alt-tab → **park offscreen**.
- `GameClickBlocker` (`WH_MOUSE_LL`) chặn click chuột thật rơi vào vùng game đang auto.
- `ForegroundWatcher` (`SetWinEventHook`) phát hiện đổi foreground để ẩn/hiện overlay.

**c) Tiến trình nền trong app:**

- Mỗi acc = 1 **`PCAutoThread(QThread)`** — chạy vòng auto độc lập.
- **`PCScannerThread`** (`tlapp/threads/scanner.py`) quét P5/P6 nền mỗi 4 s.
- Các thread phụ: `LicenseCheckerThread`, `SessionCheckerThread` (180 s), `VersionCheckThread`, `CharNameScanThread`, `SubPreviewThread`.

**d) Backend Supabase** — `api_client.py`: `verify_login`, `check_tool_session` (fail-open khi lỗi mạng), `report_build` (log-only), `check_app_version` (chặn nếu dưới min hoặc force_update).

## 1.8 Luồng chính end-to-end + sơ đồ ASCII

```
┌─────────────────────────── KHỞI ĐỘNG ───────────────────────────┐
│ main.py                                                          │
│  1) integrity_check.py  — verify manifest Ed25519 (sai → thoát)  │
│  2) check_app_version()  — Supabase (dưới min/force → thoát)     │
│  3) LoginDialog → verify_login() → lưu token DPAPI               │
│  4) MainWindow hiện ra; khởi động License/Session/Version thread │
│  5) dọn screenshot debug_*.png + report_build                    │
└──────────────────────────────┬──────────────────────────────────┘
                               │
┌────────────────────────── VẬN HÀNH ────────────────────────────┐
│ UI: quét cửa sổ game → chọn acc (MAIN + tới 5 sub, 1280×720)    │
│ Cấu hình: chu kì (phút), Trị liệu, Tổ đội, Dồn vàng khoá,       │
│           "Setting ban đầu" (auto bấm số 1)                      │
│ Bấm ▶ trưởng  →  tự ▶ phụ (stagger)                              │
└──────────────────────────────┬──────────────────────────────────┘
                               │ mỗi acc spawn PCAutoThread
        ┌──────────────────────┴───────────────────────┐
        │                run() (session.py)             │
        │  reset stop/hijack cờ cũ; clear train_spot    │
        │  (Play mới); đọc tên+vàng; bật scanner P6     │
        └──────────────────────┬───────────────────────┘
                               │
        ┌──────────────────────┴───────────────────────┐
        │  MODE_FULL (classic — acc lẻ)                 │
        │  ┌── vòng lặp vô hạn ──────────────────────┐  │
        │  │ Chu kì 1: P1 (quân đoàn) → P2 (@GOTO bãi)│  │
        │  │           → bật auto train                │  │
        │  │ Chu kì n:  bật auto → P2 (về Đại Lý)      │  │
        │  │ Countdown (jitter, pause bù giờ)          │  │
        │  │ Hết giờ → acquire_p4_turn (FIFO)          │  │
        │  │   P3 (phù về Đại Lý) → P4 (bán Bỏ Lương)  │  │
        │  │   → release turn → quay lại bãi → lặp     │  │
        │  └──────────────────────────────────────────┘  │
        │  MODE_POOL (Dồn vàng khoá)                    │
        │   Trưởng: đứng điểm chờ / cùng-train; nhận phụ│
        │   Phụ: cày → hết chu kì → xin lượt → P3 →     │
        │        tới điểm chờ → giao dịch → trị liệu →  │
        │        về bãi → lặp                          │
        └──────────────────────┬───────────────────────┘
                               │ chen ngang bất kỳ lúc nào
        ┌──────────────────────┴───────────────────────┐
        │ PCScannerThread (4s):                         │
        │  P6 Trọng Thương → set_hijack → thread chính  │
        │     raise _HijackNow → _handle_hijack:        │
        │     hồi sinh → lên ngựa → @GOTO NPC trị liệu  │
        │     → trị liệu → về bãi → bật lại auto        │
        │  P5 "Chú ý" → bấm Xác nhận (không hijack)     │
        └──────────────────────┬───────────────────────┘
                               │
┌──────────────────────── KẾT THÚC / LỖI ─────────────────────────┐
│ stop() (user ⏹) → global_stop → thread thoát vòng, scanner dừng  │
│ Exception → log ERROR → reset cờ → emit finished_ok              │
│ finally: reset stop, emit train_state False, emit money_summary  │
│ ⏹ toàn bộ → popup tổng hợp vàng toàn nhóm                        │
└──────────────────────────────────────────────────────────────────┘
```

---

# PART 2 — ĐẶC TẢ CHI TIẾT TỪNG TÍNH NĂNG

Mỗi mục: **Tên + vị trí code · Mục đích & trigger · Input/điều kiện · Logic từng bước (async/threading/retry) · Output/side-effect · Lỗi & biên (đã xử lý vs thiếu/rủi ro).**

## A. Khởi động, bảo mật & phiên bản

### A1. Cổng toàn vẹn file (integrity gate) — `integrity_check.py`, `build_tools/sign_manifest.py`
- **Mục đích/trigger:** chạy đầu tiên trong `main.py`; chống sửa binary/resource.
- **Input:** file manifest chữ ký Ed25519 + SHA-256 mọi file trong `dist/GoldTLM`.
- **Logic:** đọc manifest → verify chữ ký bằng public key nhúng → so SHA-256 từng file; **1 byte sai** → thoát.
- **Output:** thoát/cho qua; không ghi DB.
- **Lỗi/biên:** nếu build lại sau khi ký mà đổi bất kỳ file trong `dist` → app **từ chối khởi động** (thiết kế cố ý). Khoá ký `signing_key.pem` **offline, gitignored, không ship**. *Thiếu:* chưa có chế độ cảnh báo-rồi-chạy; đang là chặn cứng.

### A2. Cổng phiên bản (version gate) — `api_client.check_app_version`
- **Trigger:** ngay sau integrity.
- **Input:** `APP_VERSION` ("2.5.2") + bản ghi `app_versions` trên Supabase (latest/min/force_update).
- **Logic:** chặn nếu `current < min_required` **hoặc** (`force_update` và `current < latest`).
- **Output:** cho qua/chặn. **Lỗi mạng → cho qua (fail-open)**.
- **Biên:** chính vì fail-open + không nằm trong `force_update` hợp lệ nên 2.5.2 vẫn chạy dù server ghi min 2.5.1.

### A3. Đăng nhập & license — `login_dialog.py`, `license_checker.py`, `api_client.verify_login`
- **Trigger:** sau cổng phiên bản.
- **Input:** tài khoản/mật khẩu + **public IP + machine id**.
- **Logic:** RPC `verify_login`; `CODE_MAP` 1/0/2/3/4 → 200/401/403; trả `role/end_date/days_left/tool_session_token`. Lưu token bằng DPAPI.
- **Output:** mở MainWindow; hiển thị hạn license (`days_left`).
- **Biên:** token hết hạn → `SessionCheckerThread` (180 s) gọi `check_tool_session`; **lỗi mạng fail-open** (valid=True) để không đá user oan khi mạng chập.

## B. Điều khiển cửa sổ & click ngầm (nền tảng)

### B1. Định danh & ép kích thước cửa sổ game — `core/controller.py` (`find_windows`, `ensure_windowed`, `force_client_size`)
- **Mục đích:** lọc đúng cửa sổ game, đưa về client 1280×720.
- **Logic:** khớp **process exe + class**; `ensure_windowed` bỏ fullscreen/borderless; `force_client_size` chỉnh client-rect đúng 1280×720 (bù viền).
- **Biên:** *Rủi ro* — game đổi engine/class → lọc sai. Dùng title làm gợi ý nhưng không quyết định (đã tránh nhầm tab trình duyệt).

### B2. Chụp ảnh nền — `controller.capture()` (PrintWindow-first) + `core/capture.py`
- **Logic:** `PrintWindow(PW_RENDERFULLCONTENT)` trước; fallback BitBlt khi cần; cache ngắn (có `force_refresh`).
- **Biên:** một số máy PrintWindow trả ảnh đen → fallback; *rủi ro* với GPU acceleration.

### B3. Click ngầm `click_720` — `controller._click_background`
- **Logic:** client→screen; **Frida set_virtual** toạ độ; `PostMessage` down/up vào hwnd+child; tắt hook sau.
- **Output:** trả bool; không di chuyển chuột thật.
- **Biên:** cửa sổ đang bị popup che → click "trúng" nhưng không tác dụng (được xử lý gián tiếp bởi verify ở P3/P4). *Rủi ro* — game chống PostMessage sẽ bỏ qua click (đã kiểm tra build 126 không thấy cơ chế chặn client-side).

### B4. Kéo ngầm `drag_720` — dùng cho danh sách cuộn (Unity bỏ con lăn).
### B5. Gõ chữ `type_text` — `WM_CHAR` từng ký tự hoặc clipboard + Ctrl+V.
### B6. `ctrl_combo` (Ctrl giả qua Frida) + `ctrl_combo_real` (khôi phục foreground cũ) — phục vụ copy ô chat P2.

### B7. Xếp cửa sổ & click-through — `ui/arranger.py`
- **Mục đích:** tất cả game 1280×720 cùng chỗ; MAIN trên nhận chuột thật, còn lại `WS_EX_TRANSPARENT` xuyên click; park offscreen khi tool ẩn/thu nhỏ/alt-tab; tôn trọng `_modal_popup`.
- **Logic:** `_place_exact` sửa sai số client-size; vòng lặp run giữ vị trí.
- **Biên:** *Rủi ro* — tranh chấp z-order với cửa sổ khác; đã có `ForegroundWatcher`.

### B8. Chặn click chuột thật vào vùng auto — `win32hooks.GameClickBlocker` (`WH_MOUSE_LL`)
- **Mục đích:** khi auto đang chạy, chuột thật click vào vùng game bị chặn để không phá flow.
- **Biên:** chỉ chặn khi `desired block hwnd` = MAIN đang chạy, không pause.

### B9. Overlay trong suốt — `GameOverlay` + `foreground.py`
- **Mục đích:** hiển thị trạng thái/khung trên cửa sổ game; ẩn/hiện theo foreground.

## C. Đăng ký & khởi động auto (UI orchestration)

### C1. Quét & chọn cửa sổ — `ui/handlers/windows.py`, `ui/threads.py`
- **Logic:** `scan/prune/rescan`, ép 1280×720, gán slot (MAIN + sub), `CharNameScanThread` đọc tên (theo title), `SubPreviewThread` xem trước.
- **Biên:** đọc tên theo title dễ sai nếu title đổi → có thể thay bằng OCR HUD.

### C2. Bắt đầu auto (▶) & cascade — `ui/handlers/bot_control.py`
- **Trigger:** bấm ▶ ở dòng acc.
- **Logic:** dựng config từ widget (`_build_config`); nếu trưởng Dồn vàng khoá → auto-▶ phụ **stagger**; khởi tạo `PCAutoThread`; chart **reset** khi Play mới. Bấm ▶ phụ khi có trưởng → chặn/khoá cấu hình theo luật nhóm.
- **Output:** thread chạy; UI khoá cấu hình; biểu đồ reset.
- **Biên:** *Rủi ro* — khởi tạo nhiều thread đồng thời gây tranh tài nguyên (đã có `_OCR_SEMAPHORE`, FIFO lượt).

### C3. Dừng / Tạm dừng / Bán ngay — `stop()`, `pause()/resume()`, `sell_now()`
- **Logic:** set `global_stop`/`is_paused`/`force_sell`; countdown bù giờ khi pause; `force_sell` → đếm 3-2-1 → về bán.
- **Cascade:** ⏸/▶ tab trưởng → cascade pause/resume cả nhóm; 💰 tab trưởng → cascade sell theo thứ tự tab.
- **Biên:** dừng giữa P6 → cờ `hijack` được reset ở `finally` để lần sau không kẹt.

### C4. "Setting ban đầu" (auto bấm số 1) — `ui/handlers/initial.py`
- **Mục đích:** tự bấm ô kỹ năng 1 tại `(1152,198)` cho từng màn hình khi tick; chạy cả khi không Play.
- **Biên:** selector hiển thị "Main — tên acc (0x…)". *Rủi ro* — toạ độ cứng, lệch nếu HUD đổi.

### C5. Đồng bộ cấu hình từ MAIN — `initial.py`
- **Logic:** dialog sync → `_apply_sync_cfg` đẩy config sang các sub.

## D. Chu kì train (vòng đời auto)

### D1. `run()` — `bot/session.py`
- **Logic:** `set_current_emu`; reset stop; **clear hijack/p6_detected cũ**; nếu MODE_FULL → `clear_train_spot` (Play mới), nếu trưởng-wait → `clear_pool_round`; đọc tên+vàng; bật scanner P6 (P5 chỉ khi di chuyển); phân nhánh mode; `finally` dọn scanner, reset stop, emit `train_state=False`, `money_summary`, `finished_ok`.
- **Biên:** mọi `_HijackNow` lọt ra → vẫn `_handle_hijack`.

### D2. Classic mode vô hạn — `bot/session.py::_run_classic_mode`
- **Logic:**
  - Chu kì 1: P1 → P2 (đọc HUD + lưu `train_spot`) → bật auto.
  - Chu kì n: bật auto → (nếu `force_restart` P1 lại) → P2 về Đại Lý → countdown.
  - Phụ pool + `force_sell` mà chưa có bãi → **dừng + báo user** (không bán ở thành).
  - `_force_sell_cycle` khi đang ở thành; `countdown` trả `SKIP/RESUME/SELL`.
  - Hết chu kì: phụ → `_run_pool_sub_trip`; acc lẻ → `acquire_p4_turn` → P3 → P4 → `release`.
  - `_HijackNow` → `_handle_hijack` → chạy lại chu kì.
- **Output:** cập nhật vàng/train_state qua signal.
- **Biên:** *Rủi ro* — không có bãi train thì dừng hẳn (cố ý an toàn).

### D3. Đếm ngược + jitter + mốc chung — `bot/countdown.py`
- **Logic:** `_countdown` random `±CYCLE_JITTER` (10%); pause bù `start += 0.5`; `force_sell` đếm 3-2-1; đọc lại toggle Tổ đội mỗi vòng (20 s đầu, sau 60 s); `_resume_after_pause` trả RESUME.
- **Mốc chung T0:** trưởng (mode cùng-train) `set_pool_round(total, t0)`; phụ `_pool_round_plan` neo vào T0 + `POOL_SUB_STAGGER_S*(index+1)`, **mỗi T0 dùng 1 lần** (`_pool_round_used_t0`) để tránh đếm 0 s.
- **Neo về bãi:** P6 đặt `_count_anchor_at` khi về bãi → chu kì kế chỉ đếm phần cày thực (bỏ nếu mốc cũ >600 s).
- **Biên:** *Rủi ro* — chỉnh đồng hồ hệ thống / luồng chen ngang lâu có thể lệch mốc (đã có guard 600 s).

## E. Các pha game (TeamManager)

### E1. P1 — Quân đoàn & đội — `team/p1_quan_doan.py`
- **Trigger:** đầu chu kì 1 hoặc `force_restart`.
- **Logic:** mở tab Đội Ngũ → bấm kim cương Quân Đoàn → phân biệt **CASE_1 (popup xác nhận)** vs **CASE_2 (vào thẳng)** → nếu CASE_1 bấm "Xác nhận chủ nhân" → đóng X.
- **Biên:** diamond blind-click log-only. *Rủi ro* — phân biệt case dựa màu/threshold.

### E2. P2 — chat `@GOTO` về bãi/Đại Lý — `team/p2_chat_goto.py`
- **Trigger:** chu kì 1 (lấy bãi) và mỗi lần đổi chỗ.
- **Logic:** mở popup chat (nếu đang mở → đóng trước qua `ensure_chat_popup_closed`); chọn tab **"Đoàn"** có kiểm chứng (`chat_doan_tab_state` đọc dải đỏ) — không thấy hàng tab thì **KHÔNG bấm** (tránh click xuống map); dán `@GOTO_x_y` (Ctrl+A/Copy hoặc click ô + Ctrl+C), gửi; đọc lại dòng đáy (OCR); khi là lệnh `Đi đến` → `wait_for_arrival` tới đích, lưu `train_spot`.
- **Đặc biệt:** `execute_invite_team_14_steps` — 14 bước kêu gọi kênh Thế Giới (toạ độ cứng).
- **Biên:** OCR dòng chat / toạ độ lệch → *rủi ro* thực tế đã có rescue.

### E3. P3 — Phù về Đại Lý — `team/p3_ve_dai_ly.py`
- **Trigger:** hết chu kì acc lẻ / phụ cần về giao dịch.
- **Logic:** vòng lặp **vô hạn** (chỉ thoát khi stop/hijack/đến Đại Lý):
  - Check hijack đầu vòng; chụp frame mới; **check Đại Lý trước** → nếu đang ở Đại Lý → P4-short.
  - Phát hiện UI: menu phải đang mở (`IN_INVENTORY`) → đóng 2 lần; nếu vẫn mở → bỏ vòng (không bấm Mở rộng tránh trúng "Phúc lợi").
  - Bấm 2 điểm pre → xác minh **thanh skill đã mở** (`_has_skill_bar_expanded` bằng template); nếu chưa mở thì bấm "Mở rộng" rồi **xác minh lại**, vẫn thu gọn → **không click 2 ô skill** (tránh chạy loạn) → thử lại.
  - Bấm "Ẩn Độn" → "Phù về Đại Lý"; check Đại Lý **3 lần × 2 s** (force_refresh).
  - Không tới → chuỗi retry R1/R2/R3 + **Stuck Detection**; nếu Stuck xác nhận DAILY → nhảy thẳng P4-short; re-check Đại Lý 3 lần rồi lặp.
- **Output:** về Đại Lý → gọi `execute_phase_4_after_arrival`.
- **Biên:** retry vô hạn có thể kẹt nếu UI lạ — nhưng có exit theo stop/hijack.

### E4. Đọc vị trí & chờ tới đích — `team/navigation.py`
- **Logic:** `_read_current_location_2line` (OCR tên map + toạ độ), chuẩn hoá tiếng Việt, **fuzzy match** map (SequenceMatcher + tokenize + sửa lỗi OCR số↔chữ); `detect_dai_ly_location` (Template + OCR 5-variant weighted vote + chống false-positive map khác + fuzzy "Đại Lý"); `wait_for_arrival_stuck_only` (Stuck Detection: không di chuyển N vòng = tới; rescue click; check icon "..." cho NPC); `wait_for_arrival_at_dai_ly` (gate chờ Đại Lý; PC dùng HUD-reader 2 dòng, OCR hỏng 12 lần → TIMEOUT thay vì treo).
- **Biên:** OCR là điểm yếu cố hữu → *rủi ro* false-negative; đã có multi-variant + stuck fallback + rescue.

### E5. P4 — Bán đồ ở Đại Lý & Phó Bản — `team/p4_ban_do.py`
- **Trigger:** acc lẻ hết chu kì / trưởng pool đi bán.
- **Logic:**
  - `wait_for_npc_button` — chờ nút NPC + **rescue icon "..."** (2 lần re-click, `POOL_NPC_ARRIVE_WAIT_S=90`), xử lý toast "không thể đến được" = đã tới.
  - `wait_and_click_phase_4`: PC chờ về Đại Lý trước; nếu `confirm_npc` (P6/ép bán) xác minh sát NPC (`_p4_confirm_sell_npc`, 60 s ×2 gửi lại @GOTO) → không sát thì `_p4_fail_sell_recover`.
  - Mở NPC Bỏ Lương → option "Người muốn mua gì nào?" → `_ensure_shop_ban_view` (tab Bán + bán nhanh + lọc Trang bị, có kiểm chứng) → đọc ví "before" (3×1.5 s) → **vòng bán**: click bán, poll túi mỗi 3 s, đọc ví mỗi 1 s; dừng khi lưới rỗng 2 lần / hết `PHASE_4_SELL_LOOP_MAX_WAIT` / **stall** (vàng không tăng 30 s → kick popup, 90 s → dừng) / hijack.
  - `_try_phase_4_branch_teleport` (16-map chat→button + drag Côn Lôn Sơn) cho di chuyển nhanh.
  - `_execute_phoban_flow` — vào Phó Bản (Thiên Long Tự id 1000 / Mộ Dung id 1500) + cày.
  - `execute_phase_4_after_arrival` (P4-short) — bước sau khi đã ở Đại Lý.
- **Output:** bán xong → emit delta vàng (qua `on_money_read`) → về bãi.
- **Biên:** modal "Mua" tab có thể treo (đã ghi nhận lỗi lịch sử, fix chờ duyệt); *rủi ro* ví ROI khác theo view.

### E6. P5 — Popup "Chú ý" — `team/p5_canh_bao.py`
- **Trigger:** scanner nền khi di chuyển (10 s sau link), và handler định kỳ.
- **Logic:** **3 template** (title "Chú ý" phải khớp trước → nút Xác nhận xanh + Hủy đỏ); cả 3 khớp → detected → click tâm nút Xác nhận. Thiếu template nút → **fallback patch màu**.
- **Biên:** title sai → skip toàn bộ (tránh nhầm "Thông báo"/"Xa Truyền Chí"); lưu `debug_phase5_detect_*.png` khi không detect.

### E7. P6 — Trọng Thương (hồi sinh) — `team/p6_trong_thuong.py`
- **Trigger:** scanner phát hiện popup Trọng Thương → `set_hijack` + `set_p6_detected`; thread chính `raise _HijackNow`.
- **Logic:** detect → chuỗi 13/14 bước (xác nhận hồi sinh → lên ngựa `_pc_p6_mount_and_goto_healer` → chat `@GOTO` NPC trị liệu → chạy tới icon "..." → trị liệu). `_handle_hijack` **không chờ lượt P4** (popup có đếm ngược) → hồi sinh → trị liệu → về bãi → bật lại auto.
- **Biên:** nếu chưa có `train_spot` → dừng + báo user (tránh cày tại Đại Lý). Mount là **toggle** — chỉ click 1 lần (2 lần = xuống ngựa).

### E8. TeamManager facade — `team/manager.py`
- Alias `run_phase_1/2`… để tương thích API cũ sau khi tách file.

## F. Dồn vàng khoá (pool) & giao dịch

### F1. Vai trò & luật — `bot/p_pool.py` (helpers `_pool_enabled/_pool_role/_pool_leader_wait/...`)
- Trưởng: 2 chế độ — **đứng điểm chờ** hoặc **cùng train** (chu kì riêng, cuối chu kì ra nhận phụ).
- Phụ: cày riêng, hết chu kì xin lượt → về giao dịch.

### F2. Di chuyển tới đích pool — `_pool_travel`/`_pool_arrival_same_map`/`_pool_wait_exact_arrival`/`_pool_click_goto_line`/`_pool_select_doan_tab`/`_pool_detect_phoban_by_chat`
- Dùng chat "Đoàn" + click dòng mới nhất, xác nhận arrival theo toạ độ; toast "không thể đến được" = đã tới; nhận diện Phó Bản theo chat.

### F3. Điểm chờ & "leader ready" — `_pool_goto_wait_point`/`_pool_stand_at_wait_point`/`_pool_leader_take_post`/`_pool_wait_leader_ready`
- Phụ chỉ "phù về" khi trưởng đã đứng điểm giao dịch (cờ `pool_leader_ready`).

### F4. Vòng trưởng — `_run_leader_wait_mode`/`_run_leader_train_mode`/`_run_pool_leader_cycle_serve`/`_pool_leader_serve`/`_pool_leader_sell_once`
- Trưởng nhận đồ theo lượt, gom rồi `_pool_leader_sell_once` (gọi P4 bán, emit delta vàng), nhả gate sau khi bán xong + về điểm chờ.

### F5. Vòng phụ (trip) — `_run_pool_sub_trip`
- Xin `acquire_pool_trip` (FIFO) → chờ `pool_leader_ready` → tắt auto → P3 về Đại Lý → đứng đúng điểm chờ (hoặc chat lại nếu lệch) → chờ trưởng → `_pt_sub_trade_all` → set state `AT_FARM` → trị liệu → về bãi → **finally release gate**.
- **Biên:** phụ không có bãi → dừng + báo; hijack → `_pool_revive_heal_return`.

### F6. Hồi sinh trong pool — `_pool_revive`/`_p6_heal_here`/`_p6_heal_and_return_farm`/`_pool_revive_heal_return`
- Hồi sinh → trị liệu (tại chỗ nếu đã sát NPC, không thì chat lại) → về bãi, **bỏ bước bán**.

### F7. Auto-train HUD (toggle) — `_pool_auto_state`/`_pool_open_auto_bar`/`_pool_set_auto`/`_pool_turn_on_auto`/`_pool_stop_train`
- Mở thanh auto (chờ ~1 s ổn định), đọc trạng thái nút đỏ "Dừng" (140 px) vs gold strip (false-positive 353 px), set on/off; thanh tự đóng 2–3 s.

### F8. Giao dịch — `bot/p_pool_trade.py` (`BotPoolTrade`)
- Định vị template (`_pt_locate/_scaled/_stable`), mở panel → chọn trưởng → mở menu → "Giao dịch"; `_pt_fill_items` (chọn đồ), `_pt_lock`/`_pt_wait_self_lock`/`_pt_lock_kept`/`_pt_do_trade`; `_pt_sub_round`/`_pt_sub_trade_all` (phụ giao hết), `_pt_leader_round` (trưởng nhận). Có `_pt_trade_cancel_banner`, `_pt_find_notice_btn`, `_pt_dump_frame` (debug).
- **Biên:** băng đỏ = hủy → xử lý; *rủi ro* — OCR/template giao dịch nhạy với theme.

### F9. FIFO trip gate — `state/runtime.py::acquire_pool_trip/release_pool_trip/pool_trip_owner`
- Chỉ 1 phụ giao dịch/lúc, hàng đợi FIFO, bảo vệ bằng lock.

## G. Thread nền & tín hiệu UI

### G1. PCScannerThread — `threads/scanner.py`
- Quét 4 s: P6 self-heal (set cờ, không re-arm khi đã detect); P5 handler. Bật khi Play; tắt khi dừng.

### G2. Bot signals → UI — `ui/handlers/bot_signals.py`
- Nhận `train_state`, `countdown`, `gold_update`, `char_info`, `money_sum`, `phase_changed`, `p4_turn`, `finished_ok`; `_on_money_earned` cộng lịch sử; `_on_bot_finished` tắt hết/kết thúc nhóm → **popup tổng hợp vàng toàn nhóm**.

### G3. Bảng nhân vật — `ui/handlers/table.py`
- Dòng/refresh; header "Trị liệu tất cả"; combo chart (pool→trưởng); khoá nút theo luật pool (pause/sell).

### G4. Biểu đồ vàng — `ui/widgets.py::LineChartWidget` + `ui/handlers/chart.py`
- Trục Y **bước 100** (100→200→300…), **hover tooltip** hiện số vàng, **reset khi Play mới** nhưng **giữ khi resume**.

### G5. Popup tổng hợp — `ui/handlers/popup.py`
- Đặt popup topmost, canh vị trí; tổng vàng nhóm/tất cả.

### G6. Cửa sổ nền tảng UI — `build.py/layout.py/foreground.py/click_block.py`
- Splitter dashboard, tab, compact/full layout, main_rect 1280×720 canh giữa, `_set_active` swap cửa sổ nền khi đổi tab.

## H. Thông tin & tiện ích khác

### H1. Đọc tên nhân vật — `char_name_from_hwnd` (title) + OCR HUD.
### H2. Đọc ví vàng — `read_money`/`read_gold_with_retry` (template + OCR, retry).
### H3. Báo build — `report_build` (log-only, không chặn).
### H4. Dọn screenshot đầu phiên — giữ `debug_money_wallet.png`, `pool_trade_*_fail.png`.

---

# PART 3 — NGÂN HÀNG CÂU HỎI PHỎNG VẤN (Recruiter)

> Mỗi câu có **Câu trả lời mẫu** (tự tin, súc tích) và **Bẫy** (câu hỏi đào sâu để lộ hiểu biết thật/chỗ yếu).

## Nhóm 1 — Giới thiệu & Kiến trúc

**Q1. Mô tả kiến trúc tổng thể?**
- Mẫu: Python + PyQt5, tách 3 tầng: (1) **điều khiển OS** (`core/controller`, `inject`, `arranger`, `win32hooks`) — click/capture ngầm không chiếm chuột; (2) **logic game** (`team/` TeamManager theo pha P1–P6); (3) **vòng đời auto & UI** (`bot/` PCAutoThread + `ui/` mixin). Dùng mixin composition để giữ API ổn định sau khi tách file lớn, trạng thái liên-acc tập trung ở `state/runtime.py`.
- **Bẫy:** "Vì sao mixin chứ không service object?" → thừa nhận: để tách nhanh khỏi file khổng lồ, đánh đổi là coupling ngầm; hướng đúng là interface/composition + test.

**Q2. Làm sao click vào game mà KHÔNG chiếm chuột/focus?**
- Mẫu: PostMessage `WM_MOUSEMOVE/DOWN/UP` vào hwnd; nhưng game đọc vị trí chuột qua `GetCursorPos` → hook bằng **Frida** để trả **virtual cursor**; Ctrl giả tương tự qua `GetKeyState`. Chụp bằng **PrintWindow**. Kết quả: chuột thật đứng yên, cửa sổ nền vẫn nhận lệnh.
- **Bẫy:** "Nếu game chống PostMessage thì sao?" → thừa nhận rủi ro; đã kiểm build 126 không thấy chặn; nếu có phải chuyển SendMessage/khác.

**Q3. Tại sao định danh cửa sổ bằng process+class chứ không title?**
- Mẫu: title có thể trùng ("thần long" trên tab trình duyệt) → nhận nhầm, click sai. process exe + class chính xác hơn.
- **Bẫy:** "Đổi engine thì sao?" → lọc sai; cần cấu hình mapping.

## Nhóm 2 — Chi tiết tính năng & luồng

**Q4. Mô tả một chu kì của acc lẻ.**
- Mẫu: chu kì 1 P1→P2(lấy bãi)→bật auto; các chu kì sau P2(về Đại Lý)→countdown(jitter)→hết giờ xin lượt FIFO→P3(phù về)→P4(bán Bỏ Lương)→nhả lượt→về bãi→lặp.
- **Bẫy:** "Hijack P6 chen giữa thì sao?" → `_HijackNow` raise, `_handle_hijack` hồi sinh không chờ lượt, xong chạy lại chu kì.

**Q5. P3 làm gì khi bấm "Mở rộng" mà thanh skill vẫn thu gọn?**
- Mẫu: **không** click 2 ô skill (sẽ trúng đất → chạy loạn); bỏ vòng, thử lại. Đây là guard chống lỗi thực tế.
- **Bẫy:** "Sao biết thanh skill mở?" → template icon skill trong ROI, threshold.

**Q6. Dồn vàng khoá hoạt động thế nào?**
- Mẫu: phụ cày riêng; hết chu kì xin `acquire_pool_trip` (FIFO 1/lúc) → chờ trưởng "leader ready" → P3 về Đại Lý → tới điểm chờ → giao dịch → trị liệu → về bãi → release gate. Trưởng gom rồi bán 1 lần, nhả gate sau khi bán xong.
- **Bẫy:** "Sao phụ phải đứng đúng điểm chờ mới giao dịch?" → giao dịch only khi cùng chỗ; P3 P4-short đưa tới sát điểm chờ (đứng yên 2 vòng).

**Q7. Chu kì chung T0 của phụ hoạt động ra sao?**
- Mẫu: trưởng mở chu kì → `set_pool_round(total, t0)`; phụ `_pool_round_plan` neo vào `t0 + stagger*(index+1)`, mỗi T0 dùng 1 lần; P6 đặt `_count_anchor_at` để đếm phần cày thực.
- **Bẫy:** "Nếu T0 cũ?" → guard >600 s bỏ; đã dùng thì đếm riêng.

**Q8. P4 làm sao tránh "bán mù 300 s" khi panel không mở?**
- Mẫu: log tiến trình mỗi 10 s, stall detection (vàng không tăng 30 s → kick popup, 90 s → dừng), `_ensure_shop_ban_view` kiểm chứng view Bán trước khi bán.
- **Bẫy:** "Ví đọc ở đâu?" → trong panel Bỏ Lương khi mở; ROI khác theo view (điểm yếu đã ghi nhận).

## Nhóm 3 — Hiệu năng, đa luồng, ổn định

**Q9. 12 acc OCR đồng thời thì xử lý sao?**
- Mẫu: `_OCR_SEMAPHORE(2)` giới hạn OCR song song; Tesseract preprocess đa variant nhưng có semaphore; poll túi 3 s/lần thay vì mỗi vòng; clipboard dùng `acquire(timeout=30)` để 1 acc lag không treo acc khác.
- **Bẫy:** "Nút thắt thật?" → RAM 90–95% (theo máy 15.8 GB) chứ không phải CPU; OCR + 6 cửa sổ capture nặng RAM.

**Q10. Làm sao đảm bảo chỉ 1 acc về bán 1 lúc?**
- Mẫu: FIFO `acquire_p4_turn`/`acquire_pool_trip` với lock; release trong `finally`.
- **Bẫy:** "Chết giữa chừng kẹt lock?" → `finally` release + reset cờ; P6 không chờ lượt để không kẹt.

**Q11. Cơ chế stop/pause/hijack khác nhau thế nào?**
- Mẫu: `global_stop` (dừng hẳn, sleep kiểm mỗi 50 ms), `is_paused` (bù `start += 0.5` để giữ tổng chu kì), `hijack` (P6 chen ngang, raise `_HijackNow`), reset cờ ở `run()` đầu phiên để không kẹt từ lần trước.

## Nhóm 4 — Trade-off, "vibe-code", cải tiến

**Q12. Phần nào làm sơ sài/chưa xong?**
- Mẫu thẳng thắn: (1) **không persist cấu hình** (mất khi mở lại) → nên lưu JSON/SQLite theo tên acc; (2) **toạ độ/threshold/chuỗi cứng** nhiều trong `config.py`/`p2` → nên cấu hình hoá/đo động; (3) **phụ thuộc OCR** dễ vỡ khi đổi UI/theme; (4) **mixin coupling** khó test, **không có unit test**; (5) **anon key nhúng client** (đặc thù, chấp nhận vì cần RPC công khai nhưng nên hạn chế quyền RLS); (6) **FIFO 1 máy** — chưa hỗ trợ nhiều máy.

**Q13. Nếu refactor, bạn ưu tiên gì?**
- Mẫu: tách "vision/OCR" thành service có cache + test với ảnh mẫu; định nghĩa interface pha game; persist config; giảm phụ thuộc toạ độ cứng bằng template/anchor; thêm metrics (tỉ lệ thành công từng bước) để phát hiện hồi quy.

**Q14. Rủi ro an toàn/đạo đức kỹ thuật?**
- Mẫu: chỉ điều khiển app người dùng sở hữu trên máy họ, không chiếm chuột, có cơ chế chống sửa binary (integrity); không gửi dữ liệu game lên ngoài ngoài license/phiên bản.

---

## Tóm tắt các điểm "chưa hoàn thiện" (cần nói thật khi phỏng vấn)

| # | Vấn đề | Mức độ | Hướng nâng cấp |
|---|---|---|---|
| 1 | Không persist cấu hình acc | Cao (UX) | Lưu JSON/SQLite theo tên nhân vật |
| 2 | Toạ độ/ngưỡng hardcode | Trung | `config.yaml` + đo động |
| 3 | Phụ thuộc OCR/theme | Cao (độ bền) | Cache template, fallback đa nguồn, test ảnh mẫu |
| 4 | Mixin coupling, 0 unit test | Trung | Interface + pytest cho vision/logic thuần |
| 5 | FIFO 1 máy | Trung | Hàng đợi phân tán nếu đa máy |
| 6 | Anon key client-side | Thấp (đặc thù) | Siết RLS, giới hạn endpoint |

---

*Tài liệu bám đúng mã nguồn hiện có; các phần "chưa cài đặt/sơ sài" đã được chỉ rõ kèm hướng nâng cấp.*

---

## Tài liệu liên quan

- `docs/FLOWS_P4_POOL.md` — Sơ đồ luồng chi tiết **P4 bán đồ** (máy trạng thái vòng bán, `_ensure_shop_ban_view`, extended steps) và **giao dịch Dồn vàng khoá** (thứ tự cờ, phụ/trưởng, `_pt_sub_round`, `_pool_leader_serve`).
- `docs/INTERVIEW_QUESTIONS_GoldTLM.md` — Ngân hàng câu hỏi phỏng vấn mở rộng (7 nhóm, kèm Bẫy + checklist).
- `docs/don_vang_khoa.md` — Quy trình Dồn vàng khoá đã chốt khi triển khai.