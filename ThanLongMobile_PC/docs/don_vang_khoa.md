# Nghiệp vụ "Dồn vàng khoá" (bản PC)

Trạng thái: NGHIỆP VỤ ĐÃ CHỐT (gồm kích hoạt, chốt 2026-11-22). Luồng giao
dịch 2 acc **ĐÃ KIỂM CHỨNG LIVE** qua 🤝 Test GD (run 2026-11-22 17:08, 6
vòng, toast thành công — xem "Quy trình giao dịch đã kiểm chứng").

Runtime bot đã code **bước 1–4** (2026-11-22 → 2026-11-24): trưởng không
train đứng điểm chờ; phụ P2 gửi điểm chờ, hết chu kì ra điểm chờ; **vòng
giao dịch tự động** dùng đúng chuỗi 12 bước đã kiểm chứng + lượt ra điểm
chờ tuần tự (chỉ 1 phụ ngoài bãi giao dịch); **vòng xoay** phụ giao dịch
xong → trị liệu → về bãi → trưởng nhận gate → chat lên chỗ bán
(@GOTO_2_218_199) → bán tại Bỏ Lương (P4 sell_only) → về điểm chờ → nhả
gate cho phụ kế tiếp. Xem mục "Runtime đã code" + mục cuối.
Chưa code: teleport về bãi sau phụ cuối, mốc T0 +3 s.

Cập nhật **2026-11-24** (xem mục cuối): ▶ trưởng tự ▶ cả nhóm (giãn cách
5 s/acc), khoá toàn bộ cấu hình khi có acc chạy, chặn ▶ ở tab phụ, 💰 của
phụ = về giao dịch, lên ngựa trước khi bấm link chat.

## Mục tiêu

6 acc = 1 nhóm. Toàn bộ **trang bị trong túi** (tab Trang bị, KHÔNG gồm đồ đang mặc)
của 5 tab phụ được dồn về **1 acc nhóm trưởng**; nhóm trưởng là acc duy nhất bán đồ.
Tool chỉ dùng 1 nhóm / 1 nhóm trưởng.

## Quy trình giao dịch đã kiểm chứng (2026-11-22, run `20261122_170806`)

Acc phụ (người giao đồ) thực hiện, trưởng chỉ bấm xác nhận/khóa/giao dịch:

1. **Mở bảng trái** — nếu bảng đang thu gọn (mũi tên vàng ">>" ở mép trái,
   ~(24,462)) thì bấm mũi tên mở ra trước; sau đó click tab **Đội ngũ**
   **(146,215)**. Không có bước này mà bảng thu gọn thì click rơi xuống map,
   nhân vật đi bộ (đã gặp lỗi thật).
2. **Chọn trưởng**: click **avatar dòng đầu** **(22,252)**. Nhân vật chỉ được
   chọn — thẻ mục tiêu nổi (tên + máu + phái + avatar) hiện trên đầu trưởng.
3. **Mở menu hành động**: click **thẻ mục tiêu** — dò **vành tròn vàng** của
   avatar trên thẻ (`tlapp/bot/trade_card.py`, HoughCircles r 29–38 + phủ
   vàng ≥0.45 trong vành + có thanh máu đỏ/vàng bên trái), vùng
   (300,60)–(1080,560). Avatar acc nào cũng khớp — không phụ thuộc ảnh mặt.
   Nếu popup "Đồng bộ PC" che vùng thẻ thì tự bấm X (541,64) trước. Không
   click toạ độ cứng.
4. **Chọn "Giao dịch"**: dò mẫu `templates/trade_giao_dich.png` (0.85, vùng
   (495,185)–(735,465)). Menu vừa mở đã hiện thì click ngay; chưa hiện thì
   **kéo danh sách** (600,330)→(600,200) (game bỏ qua con lăn) rồi dò lại —
   tối đa 3 lần.
5. **Trưởng xác nhận**: trưởng nhận popup "Người chơi … muốn giao dịch với
   bạn. Đồng ý không?" — dò nút **Xác nhận** bằng
   `templates/trade_confirm_btn.png` (0.90, chờ tối đa 20 s), thấy mới click
   (582,445). Cả hai bên mở cửa sổ giao dịch.
6. **Tab Trang bị** trong cửa sổ giao dịch: click **(796,152)**, rồi **kiểm tra
   tab đã mở** (nền tab nâu đậm, kênh B trung bình <70; tab thường nền be
   B ~150) — chưa mở thì bấm lại (cửa sổ mở có animation nên lần đầu có thể
   trượt), tối đa 2 lần.
7. **Nạp đồ tới khi đầy**: click **ô đầu tiên** của danh sách **(694,196)** →
   tooltip món đồ mở ra → dò nút **"Đặt lên"** bằng
   `templates/trade_dat_len.png` — mẫu **chỉ cắt chữ "Đặt lên" (42×26)** vì
   icon phím tắt F8/F4 trong suốt có thể đè bên trái hoặc bên phải nút; ngưỡng
   **0.85**, đa tỉ lệ nhẹ 0.95–1.05 (chờ tối đa 2 s, dò toàn khung vì nút trôi
   theo tooltip; đo 15:13 tâm chữ (1102,463)) → click → lặp lại tới khi ô
   **Bản thân đầy 3×3 = 9 món**. Click ô mà không dò được "Đặt lên" thì
   **thử lại 3 lần** (giãn 0.8 s, mỗi lần click lại ô đầu) trước khi kết luận
   hết đồ — game có thể nuốt cú click khi danh sách còn dồn ô. Trượt đủ 3 lần
   → lưu ảnh `pool_trade_fill_fail.png` (kèm score cao nhất) rồi dừng nạp.
8. **Khóa**: phụ bấm **Khóa (583,624)** trước → trưởng bấm **Khóa (583,624)**.
9. **Giao dịch**: phụ bấm **Giao dịch (430,624)** trước → trưởng bấm
   **Giao dịch (430,624)**.
10. **Toast "GIAO DỊCH THÀNH CÔNG"** hiện ~1–2 s (đang chờ cứng ~5 s rồi
    chụp; chưa dò mẫu toast). Cửa sổ giao dịch tự đóng.
11. **Lặp vòng**: còn đồ → quay lại bước 1 (mời giao dịch mới). Vòng nạp
    **0 món** → bỏ qua Khóa/Giao dịch và dừng — lúc này tab Trang bị đã rỗng.

Bằng chứng run thật (ảnh `screenshots/trade_test/20261122_170806/`,
`r<vòng>_<bước>_<acc>.png`):

- `r1_07_S`: vòng 1 nạp đủ **9/9** món vào Bản thân; chat "… đã đặt lên vật
  phẩm …".
- `r1_12_S`: toast **"GIAO DỊCH THÀNH CÔNG"** hiện trên màn hình phụ, cửa sổ
  giao dịch đã đóng.
- `r2_07_S`: vòng 2 nạp tiếp **9** món.
- `r5_07_S`: vòng 5 chỉ còn **8** món cuối → nạp 8 (ô thứ 9 trống), giao dịch 8.
- `r6_07_S`: vòng 6 túi rỗng (0/9 ô, khớp mẫu ô trống 0.92–1.00) → dừng
  lặp. Run này vẫn bấm Khóa/Giao dịch rỗng ở bước 8–11 (`r6_08..r6_12`);
  code hiện tại đã thêm quy tắc **bỏ qua** các bước đó khi nạp 0 món.
- Tổng: **6 vòng / 44 món** (9+9+9+9+8+0), toàn bộ ~3 phút (17:08→17:11).

## Kích hoạt (chốt lại 2026-11-24)

- Tick **Dồn vàng khoá** + cấu hình nhóm hợp lệ: đúng 1 👑 trưởng + 1–5 phụ.
- Chỉ cần bấm ▶ **ở tab nhóm trưởng**:
  - trưởng vào luồng trưởng (P1 → chat @GOTO → điểm chờ);
  - **tự động ▶ toàn bộ acc phụ của nhóm** — dùng đúng hàng đợi giãn cách
    **5 s/acc** như khi bấm ▶ thủ công từng acc (tránh tranh clipboard).
- **▶ ở tab phụ bị khoá** khi Dồn vàng khoá đang bật (bấm sẽ hiện popup
  "Acc phụ khởi động cùng nhóm — bấm ▶ ở tab nhóm trưởng"). Muốn chạy riêng
  lẻ thì tắt Dồn vàng khoá trước.
- Acc **ngoài nhóm** (vd acc 7) vẫn ▶ chạy bình thường.
- ■ Dừng tab trưởng = dừng toàn bộ thành viên nhóm (giữ nguyên).

## Chế độ "Nhóm trưởng cùng train" (chốt 2026-11-22)

Checkbox mới trong ⚙ Cấu hình nhóm + **select điểm chờ** 2 lựa chọn:
`@GOTO_2_240_217` (mặc định) / `@GOTO_2_207_230`
(`@GOTO_2_209_217` đã bỏ 2026-11-24).

Điểm chờ đã chọn dùng cho cả 3 chỗ:

- lệnh trưởng đi tới điểm chờ (sau mỗi lần bán; và lần đầu nếu không train);
- lệnh @GOTO thứ 2 ở **P2 của tab phụ** — gửi đúng toạ độ đã chọn, thay giá trị
  Đại Lý mặc định (`@GOTO_2_218_199`); **chỉ áp dụng cho P2 của chức năng Dồn
  vàng khoá**, P2 của acc ngoài nhóm giữ nguyên; để phụ có sẵn dòng chat click
  được khi rời bãi;
- lệnh trưởng quay lại điểm chờ sau khi bán.

### Tích "Nhóm trưởng cùng train"

1. Trưởng chạy như acc thường: P1 → P2 lưu bãi → auto train theo chu kì trưởng.
2. Hết chu kì: P3 về Đại Lý → P4 bán + đọc vàng + trị liệu.
3. Sau bán: chat @GOTO điểm chờ → Gửi → tắt chat → click dòng chat → chờ
   **toạ độ tuyệt đối không đổi 2 lần** (stuck 2) = tới điểm chờ.
4. Nhận giao dịch từng phụ theo thứ tự tab (mỗi lúc 1 phụ).
5. Sau mỗi phụ: phụ trị liệu xong → nhả lock → trưởng đi bán: chat nhập điểm
   bán → click dòng chat → tới nơi → bán như P4.
6. Bán xong: chat @GOTO điểm chờ → về điểm chờ → chờ phụ kế tiếp.
7. Hết phụ (tab cuối): chat paste vị trí train lưu ở P2 → đọc xem map có trong
   danh sách teleport → đi tới trạm teleport đã setting → về bãi → bật chu kì
   mới (= mốc T0 mới).

### Không tích ("trưởng không train")

0. **P1 — tạo Quân Đoàn trước** (kênh chat Quân Đoàn phải tồn tại mới gửi
   được lệnh @GOTO). P1 idempotent: đã có quân đoàn thì chỉ mở/đóng cửa sổ.
1. Trưởng đi thẳng tới điểm chờ: chat @GOTO điểm chờ → Gửi → tắt chat →
   click dòng chat → stuck 2. **Trưởng KHÔNG bấm nút Ngựa** — luôn ở trên
   ngựa sẵn (nút là toggle, bấm là xuống ngựa).
2. Lặp: nhận giao dịch từng phụ → phụ trị liệu xong nhả lock → trưởng đi bán
   (chat điểm bán) → bán như P4 → về điểm chờ bằng @GOTO điểm chờ → chờ phụ kế.
3. Không có bước về bãi train.

### Mốc chu kì chung (chỉ chế độ cùng train)

- **T0** = trưởng về tới bãi train + bật chu kì tiếp theo.
- **Chu kì phụ = chu kì trưởng** (cột Chu kì của tab phụ không dùng).
- Phụ đếm từ T0, xếp theo thứ tự tab, **+3 s/acc**: A = T0+3s, B = T0+6s, …
- Phụ ▶ muộn: đếm từ lúc bấm nhưng vẫn giữ thứ tự +3 s theo tab
  (⚠️ chờ xác nhận).
- Trưởng chết: xử lý như P6 hiện tại (hồi sinh → về nhà bán → về bãi); khi về
  bãi + bật chu kì = T0 mới; phụ đang chờ giữ nguyên, chờ tiếp.

### Lock của chế độ này

- Phụ giữ lock **suốt chuyến**: P3 → giao dịch → trị liệu; nhả sau trị liệu
  rồi mới về bãi. Trị liệu theo ô Trị liệu của tab phụ.
- Trưởng chỉ xin lock **đúng lúc đi bán**; không giữ lock khi đứng điểm chờ.

### Luồng thực tế khi TÍCH "cùng train" (chốt 2026-11-25)

Trưởng là mốc thời gian; phụ neo theo **T0 + 3 s × thứ tự tab**.

1. Trưởng: T0 (về bãi + bật auto) → cày đúng chu kì trưởng.
2. Hết chu kì trưởng: P3 về Đại Lý → P4 bán + đọc vàng + trị liệu theo ô
   Trị liệu.
3. Bán xong: **lập tức** chat @GOTO điểm chờ → Gửi → tắt chat → click dòng
   chat (**KHÔNG bấm Ngựa** — trưởng luôn trên ngựa) → stuck 2 → đứng nhận.
4. Phụ hết chu kì (đếm từ T0 + 3 s × thứ tự tab): xin gate → P3 về Đại Lý →
   chat @GOTO điểm chờ → lên ngựa 1 lần → click dòng chat → stuck 2.
5. Giao dịch tuần tự từng phụ: phụ mở Đội ngũ → Giao dịch → trưởng Xác nhận
   → dồn 9 món/vòng tới khi hết túi → Khóa → Giao dịch.
6. Phụ xong: **trị liệu nếu ô Trị liệu bật** → nhả lock → chat @GOTO bãi của
   mình → về bãi (Phó Bản: qua cổng teleport) → cày tiếp; chu kì sau vẫn neo
   T0 (chưa đổi).
7. **Ngay khi phụ báo `AT_FARM`** (bắt đầu di chuyển về): trưởng nhận gate →
   chat `@GOTO_2_218_199` → Bỏ Lương → bán + đọc vàng (**không trị liệu**) →
   chat @GOTO điểm chờ → stuck 2 → nhận phụ kế tiếp.
8. Phụ **cuối cùng của lượt** giao dịch xong: trưởng bán nốt lô cuối → chat
   đọc lại vị trí train đã lưu ở P2 → Phó Bản thì đi cổng teleport → về đúng
   bãi → bật auto train = **T0 mới**; phụ neo lại T0 mới + 3 s × thứ tự tab.

Điều kiện "hết lượt" (chốt 2026-11-25): dùng **cả A và B**.

- **A — đếm đủ N phụ**: N = số phụ trong nhóm (1–5, lấy từ cấu hình
  nhóm). Mỗi phụ tính 1 lần/chu kì khi trưởng nhận xong lượt của phụ đó
  (sau vòng bán của trưởng). Đủ N → về bãi ngay.
- **B — im lặng 5 phút**: không còn phụ nào xin lượt trong 300 s → về bãi
  kèm log WARNING "chưa đủ N phụ". Dành cho phụ chưa ▶ / bị ■ / lỗi.
- Phụ chưa bật hoặc đã ■ thì không tính vào N; phụ giao dịch lỗi nhưng đã
  vào lượt vẫn tính (đã tới điểm chờ).

### Khoá cấu hình (chốt lại 2026-11-24)

- **Bất kỳ acc nào đang chạy** (thủ công hay do ▶ trưởng tự bật cả nhóm) →
  khoá **toàn bộ** thay đổi cấu hình:
  - nút **⚙ Cấu hình** (khoá nhóm/phân vai/điểm chờ);
  - checkbox **Dồn vàng khoá**;
  - ô **Trị liệu / Tổ đội / Chu kì** của từng dòng.
- Mở khoá **chỉ khi không còn acc nào chạy** (bấm ⏹ Dừng hết hoặc ■ từng acc).
- ■ Dừng tab trưởng = **dừng toàn bộ thành viên nhóm**.
- Nhóm chưa chạy thì cấu hình luôn mở lại được.

## UI

- Thanh nhóm: checkbox **Dồn vàng khoá** + nút **⚙ Cấu hình** + nhãn chỉ hiển thị
  **👑 trưởng (n/5 phụ)**; KHÔNG liệt kê tên từng phụ trên thanh.
- Nút **💰 của tab phụ** trong nhóm = **về giao dịch với nhóm trưởng** (không
  bán đồ); của trưởng / acc ngoài nhóm = về bán đồ như cũ. Tooltip đổi theo
  vai trò.
- Dialog cấu hình thêm: checkbox **"Nhóm trưởng cùng train"** (mặc định TẮT)
  + select **điểm chờ** (`@GOTO_2_240_217` / `@GOTO_2_207_230`;
  mặc định `240_217`). `@GOTO_2_209_217` đã bỏ khỏi danh sách (2026-11-24).
- Sau khi bấm Lưu: nút ⚙ Cấu hình **khoá** cho tới khi ■ Dừng tab trưởng;
  ■ Dừng tab trưởng = **dừng toàn bộ thành viên nhóm** (⚠️ nhóm chưa chạy thì
  đề xuất vẫn cho mở lại cấu hình — chờ chốt).
- Dialog cấu hình: bảng tick "Tham gia" + radio 👑 "Trưởng".
  - Tối đa 6 acc; đủ 6 thì khoá checkbox acc thứ 7 (bỏ 1 acc thì slot trống mở
    lại cho acc bất kỳ).
  - Radio 👑 chỉ chọn được trong các acc đã tick; bỏ tick acc trưởng → radio
    trưởng bị xoá ngay (Qt group exclusive phải tạm tắt exclusive mới uncheck
    được).
  - Lưu chỉ bật khi: 1–6 acc được tick, có đúng 1 trưởng và trưởng nằm trong
    nhóm được tick.
- Nút **🤝 Test GD** cạnh ⚙ Cấu hình: chạy thử chuỗi giao dịch giữa trưởng và
  1 phụ (**12 bước**, xem dưới). Cột X/Y sửa được tại chỗ cho các bước có toạ
  độ (panel/click/fill), lưu vào `trade_test_coords.json` (có `_v`; đổi thứ tự
  bước thì file cũ tự bị bỏ qua); mỗi bước tự chụp PrintWindow cửa sổ liên
  quan vào `screenshots/trade_test/<lần chạy>/r<vòng>_<bước>_<acc>.png`. Bước
  thiếu toạ độ → dừng, không click bừa. Checkbox **↻ Lặp vòng tới khi hết
  trang bị** (mặc định bật): sau toast thành công tự mở vòng mới; vòng nào
  nạp **0 món** → bỏ qua Khóa/Giao dịch rỗng và dừng lặp. Dùng để đo live +
  kiểm tra luồng trước khi nối vào bot runtime. Chạy **từng bước**
  (▶ Bước chọn) trước.

### Toạ độ đã đo (client 1280×720, 2026-11-22)

- **Mở danh sách hành động bằng tab Đội ngũ** (bỏ đường click bảng tên ngoài
  map — dễ dính ô Nhiệm vụ): click tab **Đội ngũ** (146, 215) trên panel trái
  → click **avatar dòng đầu** (22, 252) = nhóm trưởng. Chỉ chọn mục tiêu —
  **thẻ mục tiêu nổi** (tên + thanh máu + phái + avatar) hiện ngay trên đầu
  trưởng.
- **Bảng trái thu gọn**: không có tab nào để click — (146,215)/(22,252) rơi
  xuống map làm nhân vật đi bộ. Khi thu gọn có mũi tên vàng **">>"** ở mép
  trái (~(24, 462); bbox đo được x 9..39, y 445..479). Vùng nền bản đồ thay
  đổi nên **dò theo màu vàng đồng** trong ROI (0,430)–(60,490): ≥120 px màu
  khớp → đang thu gọn thì click (22, 462) mở bảng trước rồi mới click tab.
  Đo: bảng thu gọn 266 px khớp; bảng mở / cửa sổ giao dịch 0 px.
- **Thẻ mục tiêu** mới mở menu hành động; thẻ trôi theo vị trí nhân vật trên
  màn hình nên **không dùng toạ độ cứng**. Avatar mỗi acc một khác → dò
  **vành tròn vàng** thay vì mẫu mặt (`tlapp/bot/trade_card.py`): HoughCircles
  `HOUGH_GRADIENT` r 29–38 → **tinh chỉnh tâm ±8 px + bán kính 29–38** quanh
  ứng viên (Hough live lệch tâm tới ~7 px), rồi chấm phủ vàng trong vành ≥0.45
  (vòng 4°, dải r±1.5), phần trong vành ≤0.25, và **dải đỏ/vàng NGANG liền
  mạch ≥60 px** (thanh máu) trong dải 105×50 bên trái vành; ROI
  (300,60)–(1080,560). Đo trên 72 ảnh thật của run `20261122_170806`: chỉ 23
  khung có thẻ được nhận (tâm 607,148; vành 0.47–0.63, r 32–34, dải máu
  102 px); 49 khung không có thẻ → None. Bộ lọc dải máu liền mạch loại sạch
  dương tính giả trên lưới ô đồ của cửa sổ giao dịch (đo được ≤36 px) —
  trước đó vành vuông bo góc của ô đồ từng khớp 0.74. 27–70 ms/khung (tối đa
  ~210 ms khi khung có nhiều ứng viên).
- Menu hành động (x≈505..727, y≈188..462). Game **bỏ qua con lăn**
  (WM_MOUSEWHEEL) → phải **kéo nội dung danh sách lên**: (600, 330) → (600, 200)
  — thao tác dự phòng của bước tìm "Giao dịch".
- Dòng **"Giao dịch"** không cố định vị trí (y≈339 khi có "Xin vào nhóm", y≈354
  ở ảnh trước) → **dò bằng mẫu ảnh**: `templates/trade_giao_dich.png` (90×26),
  vùng dò (495,185,735,465), ngưỡng 0.85. Điểm khớp đo được: 1.000 và 0.963;
  menu chưa kéo chỉ 0.627 → bị loại.
- **Popup xin giao dịch bên trưởng**: "Người chơi … muốn giao dịch với bạn.
  Đồng ý không?" → nút **Xác nhận** (582, 445) / Hủy bỏ (697, 445). Tool dò
  mẫu `templates/trade_confirm_btn.png` (87×30, ngưỡng 0.90, khớp 1.000 với
  popup; ảnh không có popup chỉ 0.42–0.53) trong tối đa 20 s, thấy mới click —
  không click mù vào map.
- **Cửa sổ giao dịch** (sau khi trưởng Xác nhận): tab hàng đầu "Toàn bộ /
  Trang bị / Vật phẩm / Bảo thạch / Thuốc" — **Trang bị** ở (796, 152). Đáy
  cửa sổ: trạng thái khóa (200..350), **Giao dịch** (430, 624), **Khóa**
  (583, 624); hai acc dùng chung toạ độ vì client cùng 1280×720.
- **Nạp đồ vào ô Bản thân**: lưới **3×3 = 9 ô** mỗi bên (borders dò được tại
  x≈195/268/344/418 và 440/510/585/660, hàng y≈182/250/327/400) → tối đa 9
  món/lượt. Danh sách Trang bị: 7 cột × 6 hàng, cạnh trái x≈667, ô cách 60 px
  → **ô đầu tiên (694, 196)**. Click ô đó, tooltip món đồ mở ra; nút
  **"Đặt lên"** là nút xanh gradient cạnh tooltip (đo 15:13: nút
  (1046,444)–(1159,482), chữ "Đặt lên" (1081,450)–(1122,475), tâm chữ
  (1102,463)) nhưng tooltip trôi theo ô được click → **dò mẫu CHỮ**
  `templates/trade_dat_len.png` (42×26, toàn khung, ngưỡng 0.85): khớp
  **1.000** đúng nút trên ảnh lỗi 15:13, cao nhất 174 ảnh còn lại chỉ
  **0.698** (chữ "Chưa Khóa"). Lặp click ô đầu + Đặt lên tới 9 lần; click ô
  không thấy "Đặt lên" → **thử lại 3 lần (giãn 0.8 s)** rồi mới coi như hết
  đồ. Lỗi live 26/11 15:25: nạp 6/9 thì game nuốt cú click ô đầu (ảnh
  `pool_trade_fill_fail.png`: Bản thân 6 món, túi còn ~13) → không thử lại
  thì cả lượt bị bỏ.
- Bước chờ toast: đã xác nhận toast **"GIAO DỊCH THÀNH CÔNG"** hiện thật
  (ảnh `r1_12_S` của run 17:08) nhưng tool chưa dò mẫu toast — đang chờ cứng
  ~5 s rồi chụp. Vòng lặp dựa vào số món nạp được, không dựa vào toast.

## Luồng nhóm trưởng (bấm Play)

Phụ thuộc checkbox **Nhóm trưởng cùng train** (xem mục "Chế độ…"):

1. P1 — tạo Quân đoàn (nhánh "chưa có quân đoàn").
2. **Tích**: P2 lưu bãi như acc thường → train theo chu kì trưởng.
   **Không tích**: không train, đi thẳng tới điểm chờ.
3. Tới **điểm chờ** (điểm chọn trong ⚙ Cấu hình): chat @GOTO → Gửi → tắt chat
   → click dòng chat → chờ **toạ độ tuyệt đối không đổi 2 lần** (stuck 2).
   **Trưởng KHÔNG bấm nút Ngựa** — P3/P4 xong trưởng vẫn ở trên ngựa sẵn
   (nút là toggle, bấm là xuống ngựa); chỉ tab phụ mới cần lên ngựa.
4. Nhận giao dịch từ từng tab phụ (tuần tự, mỗi lúc 1 tab).
5. Sau mỗi tab phụ (phụ đã trị liệu + nhả lock) → đi tới **chỗ bán** (NPC Bỏ
   Lương) bằng link chat → bán như P4 (bán + đọc vàng) → **về điểm chờ** bằng
   @GOTO điểm chờ → chờ tab phụ kế tiếp.
6. **Tích**: hết tab phụ → chat paste vị trí train lưu ở P2 → đọc xem map có
   trong danh sách teleport → đi tới trạm teleport đã setting → về bãi → bật
   chu kì mới (= mốc T0). **Không tích**: dừng ở bước 5.

## Luồng tab phụ

1. Train đủ chu kì. Chế độ **cùng train**: chu kì = chu kì trưởng, đếm từ T0
   + 3 s/acc theo thứ tự tab. Không tích: theo cột Chu kì của tab (như hiện tại).
2. **P2 (mỗi chu kì)**: lưu train_spot; lệnh @GOTO gửi sau đó = **điểm chờ đã
   chọn** (thay giá trị Đại Lý mặc định) để có sẵn dòng chat click được.
3. P3 về Đại Lý (Ẩn Độn + Phù về Đại Lý) → **lên ngựa trước** (nút Ngựa
   ~858,677; bấm 1 lần, chờ tối đa 4 s — nút là toggle, chuyến này chỉ bấm 1
   lần) → **click dòng chat điểm chờ** (đăng ở P2) → tự chạy tới điểm chờ; tới
   nơi = toạ độ tuyệt đối không đổi 2 lần (stuck 2), KHÔNG dùng icon "...".
4. Mở bảng trái: nếu đang **thu gọn** (mũi tên vàng ">>" ở mép trái) thì bấm
   mũi tên mở ra trước → click tab **Đội ngũ** → click **avatar dòng đầu**
   (nhóm trưởng) → **dò & click avatar thẻ mục tiêu nổi** (mẫu ảnh) để mở
   menu → **dò mục "Giao dịch" bằng mẫu ảnh** (menu vừa mở đã hiện thì click
   ngay; chưa hiện thì **kéo danh sách lên tới đáy** — con lăn không tác dụng
   — rồi dò và click).
5. Nhóm trưởng nhận popup "… muốn giao dịch với bạn. Đồng ý không?" → bấm
   **Xác nhận** (tool dò mẫu nút) → cả hai bên mở cửa sổ giao dịch.
6. Đặt đồ lên: tab **Trang bị** → **click ô đầu tiên** của danh sách rồi
   **dò nút "Đặt lên"** trong tooltip và click; lặp lại tới khi ô Bản thân
   đầy (**3×3 = 9 món / lượt**) hoặc tooltip không còn hiện (hết đồ — chỉ
   kết luận sau khi thử lại 3 lần). Hết 9 món mà túi còn đồ → giao dịch xong
   mở lại bảng, làm lượt tiếp.
7. Tab phụ bấm **Khóa** trước → nhóm trưởng bấm **Khóa**.
8. Tab phụ bấm **Giao dịch** trước → nhóm trưởng bấm **Giao dịch** → chờ toast
   "GIAO DỊCH THÀNH CÔNG". Còn đồ → lặp lại bước 4–8 cho tới khi tab Trang bị
   rỗng.
9. Xong giao dịch → **trị liệu** (theo ô Trị liệu của tab) → **nhả lock** → mới
   về bãi train như P4 hiện tại (link train_spot) → chạy lại chu kì.

## Quy tắc tuần tự

- Tối đa **1 tab phụ** rời bãi train / giao dịch tại một thời điểm.
- Tab phụ kế tiếp chỉ bắt đầu P3 khi **cả hai** điều kiện đúng:
  - nhóm trưởng đã bán xong lô vừa nhận;
  - tab phụ trước đã về tới bãi train.
- Nhiều tab hết chu kì cùng lúc → xếp hàng theo thứ tự tab.
- Phụ nhả lock **sau trị liệu** là để trưởng đi bán; việc phụ kế tiếp xuất phát
  vẫn chờ phụ trước **về bãi** (không đổi luật tuần tự). Mốc +3 s/acc ở chế độ
  cùng train chỉ quyết định thứ tự hết chu kì/xếp hàng.

## Chờ nhóm trưởng (chốt 2026-11-22)

- Phụ hết chu kì khi chưa tới lượt (phụ khác đang đi / trưởng chưa bán xong)
  → giữ nguyên đồ, đứng tại bãi train chờ lượt.
- Tới lượt → P3 ra **điểm chờ**; nếu trưởng chưa bật / chưa ra điểm chờ / chưa
  bán xong: **đứng chờ tại điểm chờ KHÔNG giới hạn thời gian** — không timeout,
  không tự về bãi train, không tự bán.

## Vị trí

- Điểm chờ: gần chỗ bán, không có NPC (sẽ đo toạ độ trên client 1280x720 live).
- Điểm bán: chỗ mở bảng Bỏ Lương (P4 hiện tại).
- Nhóm trưởng nhận đồ ở điểm chờ; chỉ rời điểm chờ khi đi bán, bán xong quay lại.

## Điểm chưa chốt

- Nguồn đọc "toạ độ tuyệt đối" để tính stuck 2 khi tới điểm chờ (HUD / link
  chat / minimap) — cần đo live.
- Tab phụ ▶ muộn trong chế độ cùng train: đếm từ lúc bấm nhưng giữ +3 s/thứ tự.
- Phụ hết chu kì: đứng ở bãi chờ (giữ luật 1 phụ ngoài bãi) hay ra điểm chờ
  xếp hàng ngay.
- Khoá cấu hình: nhóm chưa chạy thì có cho mở lại ⚙ Cấu hình không.
- Điểm bán: giữ `goto_sell_command` hiện tại (2,160,160) hay cho chọn trong
  cấu hình.
- Detector toast giao dịch thành công (hiện chờ cứng ~5 s; toast đã thấy thật
  trong run 17:08 nhưng chưa cắt mẫu).
- Xử lý khi tab phụ bị từ chối giao dịch / nhóm trưởng đang bán / timeout.

## Runtime đã code (bước 1–3, 2026-11-22)

Code: `tlapp/bot/p_pool.py` (điểm chờ + gate), `tlapp/bot/p_pool_trade.py`
(vòng giao dịch), cờ dùng chung `tlapp/state/runtime.py`, nối luồng ở
`tlapp/bot/session.py` + `tlapp/bot/p2_chat_goto.py`.

- **Bước 1 — trưởng không train**: `_run_leader_wait_mode` chat @GOTO điểm
  chờ → click dòng chat → stuck 2 → `_run_pool_leader_receive` đứng nhận.
- **Bước 2 — phụ**: P2 gửi điểm chờ thay Đại Lý (chỉ tab phụ trong nhóm);
  hết chu kì → P3 → click dòng chat điểm chờ → stuck 2 (không bán, không
  xin lượt P4).
- **Bước 3 — vòng giao dịch**: phụ mở Đội ngũ → avatar dòng đầu → dò avatar
  thẻ mục tiêu → dò "Giao dịch" (kéo danh sách nếu cần) → trưởng dò popup
  & Xác nhận → phụ tab Trang bị → nạp "Đặt lên" (tối đa 9) → phụ Khóa →
  trưởng Khóa → cùng Giao dịch → chờ cửa sổ đóng (~2.5 s toast) → vòng mới
  tới khi nạp 0 món.
- **Lượt tuần tự (pool trip gate)**: phụ xin gate trước khi rời bãi; phụ
  khác chờ tại bãi. Gate nhả khi phụ xong lượt/lỗi/dừng. Không force-stop
  (spec: chờ không giới hạn). Trưởng chỉ Xác nhận popup khi gate đang có
  chủ → không nhận giao dịch lạ.
- **Đồng bộ Khóa/Giao dịch** (2 luồng cùng process): phụ đặt cờ
  `state=LOCKED` sau Khóa (hoặc `ABORT` khi nạp 0 món); trưởng chờ cờ đó
  rồi mới Khóa, đặt `leader_locked`; phụ chờ `leader_locked` (tối đa 20 s)
  rồi bấm Giao dịch — đúng thứ tự đã kiểm chứng live.

Mẫu ảnh thêm (cắt từ ảnh run `20261122_170806/r1_09_L.png`):

- `templates/trade_window_tabs.png` (72×28, tab "Bảo thạch"), vùng
  (655,125)–(1075,175), ngưỡng 0.85: **1.000** ở mọi ảnh cửa sổ giao dịch
  mở, **≤ 0.197** khi đóng.
- `templates/trade_giao_dich_ready.png` (152×31, nút Giao dịch đỏ), vùng
  (330,590)–(530,660), ngưỡng 0.95: **0.999–1.000** khi đã Khóa (bấm được),
  **≤ 0.776** khi còn xám.

Toạ độ thêm: X đóng cửa sổ giao dịch **(1096,124)** (chỉ có khi cửa sổ mở).

Còn thiếu (bước sau): teleport về bãi sau phụ cuối, mốc T0 +3 s.

## Vòng xoay sau giao dịch (chốt 2026-11-24)

Code: `tlapp/bot/p_pool.py` (di chuyển/trị liệu/bán), `tlapp/bot/p_pool_trade.py`
(nhận lượt → gọi bán), `tlapp/state/runtime.py` (`transfer_pool_trip`),
`tlapp/team/p4_ban_do.py` (tham số `sell_only`).

- **Gate chuyền tay**: phụ giữ gate tới khi về bãi (cờ `state='AT_FARM'`);
  trưởng chờ cờ đó rồi `transfer_pool_trip(phụ → trưởng)` — phụ khác đang
  chờ không chen được. Trưởng bán xong về điểm chờ mới `release_pool_trip`.
- **Phụ** (sau khi giao dịch xong): trị liệu theo ô Trị liệu → **chat lại**
  `@GOTO_2_291_171` (dòng cũ đã trôi khỏi khung 3 dòng) → click đúng dòng
  vừa đăng → icon "..." + đứng yên 2 vòng → NPC (844,478) → (450,417)×3
  giãn 2 s. Sau đó **chat lại** `train_spot` của mình → click đúng dòng →
  đứng yên 2 vòng tại bãi → báo `AT_FARM`, chờ trưởng nhận (tối đa 180 s
  thì tự nhả). Không xác nhận về được bãi sau 2 lần đăng → **dừng acc** để
  không cày trong thành.
- **Trưởng** (sau mỗi lượt nhận): chờ `AT_FARM` (≤180 s) → nhận gate →
  chat `@GOTO_2_218_199` (chỗ bán) → icon "..." → mở Bỏ Lương (843,478) →
  (450,421) → chờ 4.0–5.4 s → `_ensure_shop_ban_view` → đọc ví → vòng bán
  P4 → đóng shop kiểm chứng → **không trị liệu** → chat `@GOTO_2_240_217`
  về điểm chờ → nhả gate cho phụ kế tiếp.
- Phụ xong chuyến quay lại vòng cày (auto + chu kì) thay vì đứng chờ. Lượt
  0 món thì về bãi luôn, không giữ gate (trưởng không có gì bán).
- **Mọi chặng đều chat lại ngay trước khi click**: phụ ra điểm chờ lấy
  `@GOTO` điểm chờ mới đăng (không dùng dòng P2 đã trôi), trị liệu/bãi/chỗ
  bán/điểm chờ của trưởng đều đăng lại từng lần.

### Code chế độ "cùng train" (2026-11-25)

- `runtime.py`: `set_pool_round/get_pool_round/clear_pool_round` — T0 + chu
  kì thực tế (đã random) do trưởng ghi mỗi lần bật countdown.
- `countdown.py`: trưởng ghi T0; phụ đọc `get_pool_round`, chờ tối đa 30 s
  cho trưởng ghi mốc (P1/P2 chu kì 1 lệch nhau), rồi đếm
  `T0 + cycle + 3 s × (index + 1)` (index = thứ tự tab phụ, 0-based).
- `bot_control.py`: config thêm `pool_sub_count` (số phụ) và
  `pool_sub_index` (thứ tự tab phụ).
- `session.py`: trưởng cùng-train chạy `_run_classic_mode`; P4 gọi
  `sell_only=True` (**chỉ bán, không chạy về bãi**), trị liệu theo ô
  Trị liệu bằng `_pool_sub_heal(who='👑 Trưởng')`, rồi
  `_run_pool_leader_cycle_round()`; nhánh `_force_sell_cycle` (💰/chưa có
  bãi) cũng đi luồng này để không cày tại Đại Lý.
- `p_pool.py`: `_pool_leader_train_mode()`, `_run_pool_leader_cycle_round()`
  (điểm chờ → nhận phụ → về bãi, 3 lần thử, không về bãi được thì dừng),
  `_pool_return_to_farm(who=…)` dùng chung cho phụ/trưởng (Phó Bản aware).
- `p_pool_trade.py`: `_run_pool_leader_receive_round()` — A: đủ
  `pool_sub_count` phụ; B: im lặng `POOL_ROUND_IDLE_S=300 s` → WARNING hết
  lượt. Phụ giữ gate quá 300 s không tiến triển → nhả gate + xoá cờ, tính
  đã phục vụ, đi tiếp (tránh chết cứng lượt).
- Chưa kiểm chứng live; nhánh trưởng-không-train (`_run_leader_wait_mode`)
  giữ nguyên vô hạn.

### Sửa lỗi live 15:53 24/11 (log `app_pc.log`)

1. **Trưởng đứng yên, bỏ lỡ lời mời vòng 2**: sau vòng 1 (`✔ Giao dịch
   xong 9 món`, 15:51:44) trưởng vào chờ-phụ-về-bãi tới 180 s nên không
   xác nhận popup vòng kế → phụ `✖ Không thấy cửa sổ giao dịch mở` ×3 →
   `❌ Giao dịch lỗi 3 lần — dừng lượt`. Mỗi vòng là MỘT lời mời mới.
   Sửa: `_pt_leader_round` thoát chờ popup khi cờ phụ = `AT_FARM`;
   `_run_pool_leader_receive` nhận tiếp vòng cho cùng phụ, chỉ gọi
   `_pool_leader_sell_cycle` khi vòng trả False **và** phụ đã `AT_FARM`.
2. **Click dòng chat mù trúng dòng acc khác**: phụ chat `@GOTO_2_291_171`
   nhưng click (632,649) trúng dòng `@GOTO_2_207_230` của trưởng → chạy về
   (207,230) rồi bấm NPC Trị liệu vô tội vạ. Sửa: `_pool_click_goto_line`
   OCR 3 ROI chat (mới nhất trước, 2 lượt thử): khớp toạ độ (±10) thì click
   **(632, tâm dòng khớp)** — giữ x=632 đã kiểm chứng nằm trong link, chỉ
   đổi y; không lượt nào khớp thì click **dòng đáy** `(632,694)` vì dòng
   mình vừa đăng luôn là dòng mới nhất + WARNING kèm số đọc được. Toạ độ
   dòng vừa click được truyền làm **click cứu hộ** cho
   `wait_for_arrival_stuck_only` (`rescue_coord`) và `wait_for_npc_button`
   (`click_coord`) — trước đây cứu hộ cũng bấm mù (632,700)/(632,649).
3. **OCR đọc sai số làm trưởng đăng lại 3 lần**: log 15:49–15:50 đọc dòng
   `(207,230)` thành `(20,2)`/`(9,217)` → bộ lọc cũ chặn click và đăng
   lại, mất ~3 phút. Đã bỏ `_pool_line_matches_wait`; click dùng điểm 2
   (khớp dòng → dòng khớp, không khớp → dòng đáy).
4. **Vòng giao dịch lỗi giữa chừng làm mất lượt bán**: `_pt_sub_trade_all`
   trả `0` khi lỗi 3 lần dù vòng 1 đã giao 9 món → trưởng không đi bán.
   Sửa: chỉ cộng món ở vòng `OK` và trả tổng đã nhận khi bỏ lượt. Phụ về
   bãi thất bại giờ đăng lại + click lại 1 lần trước khi dừng acc.

## Cập nhật 2026-11-24 — 5 yêu cầu vận hành

Code: `tlapp/ui/handlers/bot_control.py` (auto-▶, khoá cấu hình, 💰 phụ),
`tlapp/ui/handlers/table.py` (khoá ô cấu hình, ▶ phụ, tooltip 💰),
`tlapp/bot/p_pool.py` (lên ngựa trước link chat).

1. **▶ tab trưởng tự ▶ cả nhóm**: `_start_auto_worker` gọi
   `_autostart_pool_subs()` sau khi xếp lịch ▶ trưởng → từng phụ đi đúng
   `_start_queue_tail` (+5 s/acc, y như ▶ thủ công). Phụ đang chạy sẵn thì
   bỏ qua (không bấm lại, không popup).
2. **Khoá cấu hình**: `_any_bot_running()` → `_refresh_config_lock()` khoá
   ⚙ Cấu hình + checkbox Dồn vàng khoá; `_refresh_row_buttons` khoá ô
   Trị liệu / Tổ đội / Chu kì. Chỉ mở khi **không còn acc nào chạy**. Đổi
   trạng thái checkbox khi đang chạy → tự revert + popup
   (`_on_pool_toggled`). Bỏ áp dụng Trị liệu/Tổ đội live (trước đây đổi được
   khi đang chạy).
3. **Chặn ▶ tab phụ**: khi Dồn vàng khoá bật, `_start_auto_worker` (không
   phải auto từ trưởng) và nút ▶ của phụ đều bị khoá + popup giải thích.
   Acc ngoài nhóm không bị ảnh hưởng.
4. **💰 tab phụ = về giao dịch**: `_trigger_force_sell` đổi status/log thành
   "🤝 Về giao dịch với trưởng"; `bot.sell_now()` giữ nguyên →
   countdown trả `SELL` → nhánh `_pool_sub_mode` của `_run_classic_mode`
   đưa phụ vào `_run_pool_sub_trip` (không bán, không xin lượt P4).
5. **Lên ngựa trước link chat**: `_pool_mount_once()` trong `p_pool.py` dò
   nút Ngựa (`_pc_p6_mount_visible`, ROI 838,652–882,700) → bấm **(858,677)**
   **1 lần** → chờ thanh "Đang triệu hồi" tối đa 3 s + bù đủ **4 s** rồi mới
   click dòng chat. Nút Ngựa là toggle nên cờ `_pool_mounted` chặn bấm lần 2
   trong cùng chuyến (vd phụ fallback đăng lại @GOTO); reset khi bắt đầu
   chuyến mới và sau hồi sinh P6. Không thấy nút (UI thu gọn) → bỏ qua, log
   cảnh báo; link chat vẫn tự cho nhân vật chạy.

6. **Trưởng không train chạy P1 trước khi chat** (sửa lỗi): nhánh
   `_run_leader_wait_mode` trước đây đi thẳng tới chat @GOTO, bỏ P1 → chưa
   tạo Quân Đoàn thì kênh Quân Đoàn chưa tồn tại, dán lệnh không gửi được.
   Nay chạy P1 một lần mỗi lần ▶ (idempotent; chạy lại sau hồi sinh P6 vì
   chỉ đặt `p1_done` khi P1 xong). Nhánh "cùng train" đã có P1 sẵn trong
   `_run_classic_mode`.

Lưu ý chưa nối: khi code bước "trưởng bán xong quay lại điểm chờ" cần reset
`_pool_mounted = False` trước lần đi tiếp theo (mỗi chuyến 1 lần bấm Ngựa).

## Sửa lỗi vòng giao dịch — 2026-11-24

Run 14:23 hôm nay (2 phụ, nhóm đã cùng tổ đội) hỏng ở "vòng giao dịch":
phụ NV130 ra điểm chờ, tới nơi nhưng 3 lần liền báo "Không thấy avatar thẻ
mục tiêu" rồi nhả lượt. Nguyên nhân đo được + cách sửa:

1. **Mẫu thẻ mục tiêu không dùng được** (`p_pool_trade.py`): avatar mỗi acc
   một khác nên mẫu mặt chỉ khớp đúng 1 acc — đã **bỏ hẳn**
   `trade_card_avatar.png` / `trade_card_face.png`. Thay bằng dò **vành tròn
   vàng** (`tlapp/bot/trade_card.py`, mô tả ở mục "Thẻ mục tiêu" phía trên):
   avatar nào cũng khớp miễn nằm trong viền tròn. Đo trên 72 ảnh run
   `20261122_170806` + ảnh live hôm nay: chỉ khung có thẻ mới khớp (23/72),
   ảnh không thẻ → None; ô đồ trong cửa sổ giao dịch bị loại nhờ dải máu
   liền mạch (thẻ 102 px, ô đồ ≤36 px).
   Ngoài ra `_pt_close_sync_popup` tự đóng popup "Đồng bộ PC" (mẫu
   `templates/sync_popup_close.png`, 26×24, ngưỡng 0.90 trong ROI
   (450,20,830,160); khớp 1.000 tại X (541,64), ≤0.546 khi không có popup) vì
   popup này đè lên thẻ làm cả dò vành trượt.
2. **Click tab Đội ngũ không ăn** (`_pt_open_panel`): trước đây bấm
   (146,215) một lần rồi coi như xong. Nay kiểm tra tab đang mở bằng màu nền
   đỏ trong ROI (100,200,195,238) — đo live: tab mở ~1885 px đỏ, tab đóng 0,
   ngưỡng 300 — bấm lại tối đa 3 lần.
3. **Click chọn trưởng không ăn**: `_pt_open_menu` trong 5 s dò thẻ; nếu
   chưa thấy thì 1.5 s/lần bấm lại avatar dòng đầu (hoặc mở lại bảng nếu tab
   đã đóng) thay vì bỏ luôn.
4. **Đọc dòng chat điểm chờ** (`p_pool.py` + `navigation.py`): trước đây chỉ
   OCR ROI dòng chat ĐẦU (470,638,819,660) — hay là tin cũ, đọc ra (2,4) /
   (68,77) nên trưởng phải gửi @GOTO 3 lần, phụ trượt link. Nay
   `read_chat_lines_location()` đọc cả 3 dòng đang hiện (dòng mới nhất ở
   dưới, cách 22 px) và `_pool_line_matches_wait` thử lại 3 lần (cách 0.8 s).
   Test trên ảnh thật: `sub_now` → (240,217)×2, `r1_02` → (205,232).
5. **Ảnh chẩn đoán**: khi hỏng bước mở bảng / thẻ mục tiêu / menu "Giao
   dịch", bot lưu PrintWindow vào `screenshots/pool_trade_{panel,card,menu}_fail.png`
   để hậu kiểm (VD popup "Đồng bộ PC" che vùng thẻ — thử nghiệm cho thấy khi
   popup đè lên thẻ thì dò vành cũng trượt, nên bước mở menu tự đóng popup
   trước).
6. **Thẻ hiện rõ nhưng vẫn báo "Không thấy thẻ"** (run live 14:56 hôm nay):
   ảnh `screenshots/pool_trade_card_fail.png` chụp đúng lúc thẻ bIUEsKy hiện
   giữa màn hình mà tool không thấy. Đo lại: HoughCircles trả tâm (608,154)
   r 34.6 — **lệch 5–6 px** so với vành thật (607,148, r 32) → độ phủ vàng
   tụt còn **0.31** (dưới ngưỡng 0.45), trong khi dải máu vẫn 102 px. Sửa:
   sau Hough, `_refine_ring` quét tâm ±8 px × bán kính 29–38 (bước góc 12°
   vector hoá numpy) lấy vị trí phủ vàng cao nhất, rồi mới chấm chính xác
   4°. Test lại: frame lỗi → **(607,148, 0.60)**; 72 ảnh run cũ vẫn đúng
   23 khớp / 0 dương tính giả; 27–70 ms/khung (tối đa ~210 ms khi nhiều ứng
   viên).
7. **Nạp 0/9 dù còn đồ** (run live 15:03 hôm nay, phụ NV120): thẻ/menu/giao
   dịch đều khớp (thẻ (607,148) vành 0.60, menu 0.98), nhưng click ô đầu
   (694,196) xong không thấy "Đặt lên" → tool coi như hết đồ. Đo trên ảnh bạn
   gửi (tooltip mở đúng lúc): nút "Đặt lên" **bị icon phím F4 trong suốt đè
   mép phải** → khớp mẫu chỉ **0.868** (ngưỡng cũ 0.90) → trượt. Sửa:
   ngưỡng **0.85** + dò **đa tỉ lệ 0.90–1.15** (nút thật 113×38 vs mẫu
   112×33); kiểm 72 ảnh run cũ vẫn 0 khớp nhầm. Thêm 2 lớp chống lỗi:
   `_pt_select_equip_tab` kiểm tra tab Trang bị đã mở (nền nâu đậm, B<70;
   tab be B~150) và bấm lại tối đa 2 lần — cửa sổ mở animation nên lần bấm
   đầu có thể trượt; khi click ô không thấy "Đặt lên" thì lưu
   `screenshots/pool_trade_fill_fail.png` kèm log cảnh báo để hậu kiểm.
8. **"Nạp 0/9" vẫn lặp lại** (run live 15:13 và harness 15:13:42): ảnh
   `screenshots/pool_trade_fill_fail.png` (15:13:11) chụp đúng lúc **2 tooltip
   đang mở**, nút "Đặt lên" xanh hiện rõ (1046,444)–(1159,482) — tooltip mở
   đúng, chỉ bước dò nút trượt. Nguyên nhân thật: **icon phím tắt F8 trong
   suốt nằm đè BÊN TRONG nút** (vùng sáng 1048–1080) → mẫu cả nút 112×33 chỉ
   khớp **0.754** (< 0.85). Sửa: thay `templates/trade_dat_len.png` bằng mẫu
   **chỉ cắt chữ "Đặt lên" (42×26, cắt từ chính ảnh lỗi)**; dò 3 tỉ lệ
   0.95/1.00/1.05. Kiểm lại: ảnh lỗi → **1.000** đúng chỗ; 174 ảnh còn lại
   cao nhất **0.698** (chữ "Chưa Khóa") → 0 khớp nhầm; ~194 ms/lượt dò.
   (Mục 7 giữ nguyên ngưỡng 0.85 nhưng nguyên nhân thật là icon F8 phủ bên
   trong nút, không phải đè mép phải.)

## Sửa lỗi live 16:10 24/11 — bãi train nằm trong PHÓ BẢN

Code: `tlapp/bot/p_pool.py` (`_pool_sub_return_to_farm`,
`_pool_detect_phoban_by_chat`, `_pool_phoban_key`, `_pool_enter_phoban_and_farm`),
`tlapp/state/runtime.py` (`KNOWN_MAP_IDS`).

Triệu chứng (log `app_pc.log` 16:09:52–16:10:34, phụ Dummy-6): train_spot
`@GOTO_1500_68_59` = "[Phó Bản-Mộ Dung (68, 59)]". Phụ chat lại @GOTO rồi
click **đúng** dòng chat (OCR 69,59 → click (632,694)) nhưng nhân vật vẫn
đứng ở chỗ Trị liệu (291,171) — link Phó Bản bấm từ Đại Lý KHÔNG chạy. Thử
lần 2 vẫn vậy → `⛔ Không xác nhận về được bãi` → dừng acc.

Luật mới (chỉ áp cho bước phụ về bãi; điểm chờ / bán / trị liệu giữ nguyên):

1. Phụ đăng lại `@GOTO` bãi → đọc **3 dòng chat** (mới nhất trước) bằng
   OCR, khớp tên map với `PHOBAN_CONFIGS` (ngưỡng 0.8, giống bước 9 của P4).
   Đường dự phòng theo map id trong `KNOWN_MAP_IDS`: 1000 = Thiên Long Tự,
   **1500 = Mộ Dung** (đọc từ lệnh máy bay live 24/11 13:13 — P4 nhận đúng
   "Phó Bản Mộ Dung" với các bãi `@GOTO_1500_68_59/68_73/67_63/67_72`).
2. Map id ≥ 1000 = Phó Bản (id bãi thường 2..86). Id Phó Bản mà không đọc
   được tên → **không bấm mù**, dừng (tránh cày trong thành).
3. Áp luật teleport có sẵn của P4 — `_execute_phoban_flow` với config
   `PHOBAN_CONFIGS[key]`: chat `goto_npc_cmd` (Mộ Dung `@GOTO_15_160_26`) →
   click link → chạy tới cổng (stuck 2, no timeout) → xác minh HUD ±10 +
   icon "..." (12 s) → NPC (844,478) → map (450,417) → chờ load
   `wait_after_enter` 6 s → chat lại `train_spot` **trong Phó Bản** → click
   link → chốt ARRIVED khi đúng toạ độ (68,59) → post-arrival.
4. Tới bãi mới `set AT_FARM` + `_pool_sub_wait_handoff()` → trưởng nhận
   gate đi bán như vòng xoay cũ.

## Cập nhật 2026-11-24 — 3 yêu cầu vận hành (sau lỗi Phó Bản)

Code: `tlapp/bot/p_pool.py` (`_pool_mount_once`, `_pool_sub_announce_ready_for_sell`,
`_run_pool_sub_trip`), `tlapp/bot/session.py` (`run`, `resume`).

1. **Trưởng không bấm nút Ngựa**: trưởng luôn ở trên ngựa, nút Ngựa là
   toggle nên bấm là XUỐNG ngựa → `_pool_mount_once` trả ngay `True` khi
   `pool_role == 'leader'` (không click 858,677). Phụ giữ nguyên: mỗi chuyến
   1 lần, tổng 4 s.
2. **Phụ trị liệu xong → trưởng nhận lượt bán ngay**: sau khi trị liệu
   (`auto_healing`) và `delivered > 0`, phụ set `state = AT_FARM` + log
   "Đã trị liệu xong — nhả lượt cho trưởng bán ngay" TRƯỚC khi chat @GOTO
   về bãi → trưởng `_pool_leader_sell_cycle` transfer gate và đi bán song
   song lúc phụ chạy về. Phụ vẫn giữ gate tới khi trưởng nhận (sau khi về
   bãi `_pool_sub_wait_handoff` chờ tối đa 180 s nếu trưởng chưa nhận) để
   phụ khác không chen vào.
3. **Trưởng không-train không quét P5/P6 lúc mới ▶**: `run()` chỉ gọi
   `_start_scanner(p5=False, p6=True)` khi KHÔNG phải
   `_pool_leader_wait()`; log "👑 Trưởng không train — không bật quét
   P5/P6". `resume()` cũng bỏ qua scanner cho trưởng. Trưởng đứng Đại Lý
   nên không cần canh Trọng Thương/Chú ý.
   *Cập nhật 26/11*: từ cú bấm link chat đầu tiên (đi tới điểm chờ) trở đi
   trưởng cũng bật P6 ngay + P5 sau 10 s như mọi acc (xem mục cuối file).

## Cập nhật 2026-11-24 — vòng giao dịch cuối không đủ 9 ô thì ngưng

Code: `tlapp/bot/p_pool_trade.py` (`_pt_sub_trade_all`).

Trước: phụ giao xong vòng nào cũng mở vòng mới, tới khi `_pt_fill_items`
nạp được 0 món mới thôi → tốn thêm 1 vòng rỗng (mở cửa sổ, chọn tab
Trang bị, đóng cửa sổ) ở mỗi lượt.

Nay: vòng `OK` mà nạp **< 9 ô** (`placed < _FILL_MAX`) = vòng cuối (túi đã
hết đồ) → cộng số món đã giao, log
"✅ Xong lượt giao dịch: N món / M vòng (vòng cuối k/9 món)" rồi trả tổng
ngay, không mở vòng mới. Phụ đi tiếp: trị liệu → `state = AT_FARM` (báo
trưởng bán) → `@GOTO` về bãi → chờ trưởng nhận gate.

Giữ nguyên: vòng 0 món giữa lượt (`EMPTY`) kết thúc lượt với `total` hiện
có; 3 vòng `FAIL` liên tiếp dừng lượt và trả phần đã dồn được.

## Cập nhật 2026-11-24 17:05 — nhịp click giao dịch ≥1 s + chờ menu đứng yên

Bằng chứng live 16:59 (Dummy-7): dò "Mục Giao dịch" ra **y=348** trong khi
mọi lượt thành công là **y=360** (menu còn trượt sau khi mở) → bấm 3 lần
đều không mở được cửa sổ (3 × 20 s) → dừng lượt 0 món.

Code: `tlapp/bot/p_pool_trade.py`.

1. Nhịp click tối thiểu **1.0 s** (trước là 0.7–0.9):
   - `_STEP_S` 0.8 → 1.0: tab Đội ngũ (146,215), avatar trưởng (22,252),
     thẻ mục tiêu (vành vàng ~607,148), mục "Giao dịch" (~585,360), tab
     Trang bị (796,152), X đóng cửa sổ (1096,124).
   - `_FILL_OPEN_WAIT_S` 0.9 → 1.0 (click ô đồ đầu 694,196 → chờ panel).
   - `_FILL_STEP_S` 0.7 → 1.0 (sau mỗi lần bấm "Đặt lên", 9 ô/vòng).
   - Kéo danh sách menu: chờ 0.5 → 1.0 s.
2. `_pt_locate_stable`: dò mẫu 2 lần cách 0.4 s, chỉ click khi vị trí lệch
   ≤3 px (tối đa 2.4 s). Nếu mục đã thấy nhưng còn trượt → chờ 1 s dò lại,
   **không kéo danh sách**; chỉ kéo khi mục chưa xuất hiện.

Chi phí: khoảng +18–20 s mỗi lượt giao dịch (9 ô × 0.3 s + ~8 click ×
0.2–0.4 s + 1 lần dò ổn định 0.8–1.2 s), lượt ~5 phút → ~5.3 phút. Giữ
nguyên toàn bộ logic gate/queue, thứ tự Khóa → Giao dịch.

## Cập nhật 2026-11-24 20:45 — hàng đợi FIFO + chạy vô hạn khi kẹt về bãi

Bằng chứng live (run 20:13): 4 phụ xin lượt lúc 20:21:06–08; gate nhả
20:27:02, 20:32:53, 20:37:51 nhưng Dummy-22 (PC_303FC) và Dummy-39
(PC_403B6) **không trúng lượt nào** — đứng chờ >17 phút. Nguyên nhân:
`acquire_pool_trip` không có hàng đợi, ai poll trúng nhịp owner=None là
thắng → acc "đen" có thể chờ vô hạn.

Code: `tlapp/state/runtime.py`, `tlapp/bot/p_pool.py`.

1. `acquire_pool_trip` **FIFO** theo thứ tự xin lượt (`_pool_trip_queue`):
   chỉ đầu hàng được nhận khi owner trống; ai bị dừng khi đang chờ thì
   tự rút khỏi hàng. Log có vị trí: `chờ lượt (#2) — <owner> đang giao dịch`.
2. Phụ không xác nhận về được bãi: thay vì kết thúc luồng auto (nút ▶ phụ
   bị khoá trong chế độ dồn nên phải bật lại cả nhóm), giờ **nhả lượt →
   chờ 20 s → thử lại về bãi**, lặp tới khi về được hoặc bị Dừng. Không
   bật auto khi còn trong thành (giữ nguyên an toàn cũ).

## Cập nhật 2026-11-24 20:45 — bảng nhân vật đủ 6 dòng + nhật ký Admin nhỏ lại

Code: `tlapp/ui/handlers/build.py`.

- Bảng nhân vật: `setMinimumHeight(212)` (header + 6 dòng × 30 px) — nhóm
  dồn tối đa 1 trưởng + 5 phụ, không phải bấm ▼ để thấy acc thứ 6.
- "Nhật ký chi tiết (Admin)": khung log 140–250 px (trước chiếm toàn bộ
  phần còn lại ~340 px), chừa chỗ cho bảng và tiến trình.

## Cập nhật 2026-11-24 20:50 — chỉ acc trong nhóm mới ▶ được khi bật dồn vàng khoá

Chốt với user: bật Dồn vàng khoá → **tối đa 6 acc (tuỳ cấu hình: 1 trưởng
+ 1..5 phụ)**. Acc không có trong list cấu hình nhóm thì **không thể ▶**:
nút ▶ xám + tooltip "Acc không thuộc nhóm Dồn vàng khoá…"; lớp chặn
thứ hai trong `_start_auto_worker` hiện popup nhắc vào ⚙ Cấu hình.

Code: `tlapp/ui/handlers/table.py` (`_refresh_row_buttons`),
`tlapp/ui/handlers/bot_control.py` (`_start_auto_worker`). ▶ tab phụ trong
nhóm vẫn khoá như cũ (khởi động từ ▶ tab trưởng).

## Cập nhật 2026-11-24 21:10 — ẩn tiến trình/phụ, biểu đồ chỉ trưởng, bỏ Test GD + tab Hệ thống

Chốt với user (3 mục):

1. **Dồn vàng khoá → "dòng chữ chạy" chỉ của nhóm trưởng.** Ô "📋 Tiến
   trình hoạt động" chỉ nhận `user_log` / `phase_changed` của acc trưởng;
   phụ vẫn ghi vào "📜 Nhật ký chi tiết" (Admin) để còn tra lỗi. Code:
   `bot_control.py` nối signal kèm `hwnd`, `bot_signals.py`
   (`_hide_progress_of`).
2. **Dồn vàng khoá → "📈 Biểu đồ Vàng" chỉ liệt kê nhóm trưởng** (combo
   Acc 1 dòng). Bật/tắt dồn hoặc đổi nhóm ở ⚙ Cấu hình thì combo dựng
   lại ngay. Code: `table.py` (`_rebuild_chart_combo`),
   `bot_control.py` (`_on_pool_toggled`, `_open_pool_config`).
3. **Xoá nút "🤝 Test GD"** và **xoá tab "⚙️ Hệ thống"** (cùng 4 nút test
   hook/chụp/registry/trả cửa sổ + `_refresh_sysinfo`). Đã xoá
   `tlapp/ui/handlers/trade_test.py`, bỏ mixin `UITradeTest`, bỏ
   `_restore_windows_now` và lời gọi `_refresh_sysinfo()` khi quét cửa
   sổ. Còn lại 2 tab: "🎯 Hoạt động chính", "📈 Biểu đồ Vàng".

## Cập nhật 2026-11-24 21:30 — tự bật "Nhặt vật phẩm" khi bắt đầu train

Yêu cầu user: định kì kiểm tra và bật tính năng nhặt đồ của game
game (Auto → Thiết lập → tab Nhặt đồ → ô Nhặt vật phẩm → Lưu thiết lập).

Luồng đo live trên client 1280×720 (acc NhânVật132, 24/11 21:22):

| Bước | Toạ độ client | Chờ |
|---|---|---|
| Mở menu Đánh quái | (1078, 119) | 0.8 s |
| Nút "Thiết lập" (cờ lê) | (961, 120) | 1.0 s |
| Tab "Nhặt đồ" | (130, 256) | 0.7 s |
| Ô "Nhặt vật phẩm" | (212, 175) | 0.5 s |
| "Lưu thiết lập" | (1044, 626) | 0.8 s |

Quy tắc an toàn trong code (`tlapp/bot/session.py`):

- **Chỉ bấm ô khi đang TẮT** — bấm lại khi đã bật sẽ tắt mất. Trạng thái
  đọc bằng pixel: ô có tick xanh (G>110, G>R+40, G>B+30, tỉ lệ >8%).
- **Xác nhận hộp thoại đã mở** trước khi bấm tab/ô/nút lưu: điểm (640,300)
  phải là nền beige (B,G,R đều >200). Không mở được → bỏ qua, chỉ log,
  không bấm mò vào vùng kỹ năng.
- Chạy **1 lần mỗi chu kì LẺ** (1, 3, 5, 7, …) ngay trước lần bật auto
  trong `_turn_on_auto(cycle_no)` — chốt 2026-11-24: chu kì 2/3/4 không
  được bật lại nên user yêu cầu kiểm tra định kì theo chu kì lẻ. Ô đang
  bật thì chỉ log "đã bật sẵn", không bấm.
- P6 (Trọng Thương) chen ngang giữa lúc hộp thoại mở → bấm Lưu để đóng
  hộp thoại rồi mới nhường quyền xử lý hijack.

Toạ độ ở `tlapp/bot/context.py` (`AUTO_SETTINGS_COORD`,
`AUTO_PICKUP_TAB_COORD`, `AUTO_PICKUP_CHECK_COORD`, `AUTO_PICKUP_SAVE_COORD`).
Dry-run thật bằng `_probe/pickup_e2e.py`: dialog mở, nhận "đã bật sẵn",
lưu thành công, auto vẫn chạy (4.7 s).

## Cập nhật 2026-11-24 22:10 — hộp "Quá lâu nhưng đối phương không phản hồi"

Yêu cầu user (ảnh acc NhânVật130):

1. **Phụ**: hộp thoại báo hết thời gian chờ trả lời hiện ra → bấm
   "Xác nhận" rồi **gửi lại lời mời Giao dịch**.
2. **Trưởng**: popup xin giao dịch hiện → bấm Xác nhận; bấm rồi mà popup
   vẫn hiện → **bấm Xác nhận tiếp**.

Đo trên ảnh live (1315×739 → quy về hệ 720): hộp "Thông báo" nằm giữa
màn hình, nút "Xác nhận" **phẳng, viền tối**, bbox ~81×22 tâm **(632,444)**
— khác hẳn mẫu `trade_confirm_btn.png` (nền nút tối + viền vàng), ghép
mẫu chỉ được 0.61–0.87 nên **dò theo màu** thay vì mẫu:

| Thông số | Giá trị |
|---|---|
| Vùng dò nút | x 460–830, y 370–520 (hệ 720) |
| Mask xanh nút | G ≥ 115, G > B+40, G > R+12, close 3×3 |
| Kích thước bbox | w 55–120, h 16–36, tỉ lệ w/h 2.0–4.5 |
| Nền hộp xác nhận | patch 160×16 quanh (cx, cy−90): mean BGR trong (120,130,140)–(235,240,245), lệch chuẩn ≤ 28 |

Code (`tlapp/bot/p_pool_trade.py`):

- `_pt_find_notice_btn(frame)` / `_pt_notice_body(...)` — dò nút + xác
  nhận nền hộp thoại phẳng (loại nút xanh HUD/nền map).
- `_pt_wait_window(..., reconfirm, on_timeout, extend_on_timeout)`:
  - `reconfirm=True` (trưởng): mỗi vòng 0.5 s, nếu thấy mẫu
    `trade_confirm_btn` (bất kể vị trí) → bấm Xác nhận lại, chờ 1 s
    rồi dò tiếp — tới khi cửa sổ giao dịch mở (tối đa 20 s).
  - `on_timeout` (phụ): thấy hộp hết thời gian → bấm Xác nhận, chờ 1 s,
    gọi `_pt_resend_trade()` (mở lại thẻ trưởng → mục Giao dịch).
    `extend_on_timeout=True` → mỗi lần gửi lại được tính lại 20 s.
  - Giới hạn **3 lần gửi lại** (`_NOTICE_MAX_RESEND`); quá số đó thì
    bỏ lượt (không gửi vô hạn).

Dry-run offline `_probe/notice_detector_dryrun.py`: ảnh user → (632,444);
12 ảnh `screenshots/trade_test/20261122_170806` + 6 ảnh
`_probe/pickup_live/game_*.png` → None (không dương tính giả).

## Cập nhật 2026-11-25 — 💰 tab trưởng ép cả nhóm + ⏸/▶ theo nhóm

Yêu cầu user: (1) bấm 💰 ở tab nhóm trưởng thì các acc còn lại trong nhóm
cũng tự "sell" lần lượt theo thứ tự tab (dùng khi phụ chưa tới giờ về giao
dịch); (2) ⏸ phải nhả quyền thao tác tay; ▶ phải gọi lại P1 rồi chat về
điểm chờ của trưởng (trường hợp dừng lúc vừa bán xong / đang chờ giao
dịch) và nếu dừng lúc đang cày thì cả nhóm ngưng đếm, ▶ thì cày nốt thời
gian còn lại.

### 💰 tab trưởng = cả nhóm về giao dịch (`ui/handlers/bot_control.py`)

| Bước | Hành vi |
|---|---|
| 1 | Trưởng **đang train** → `sell_now()` như cũ (trưởng bán trước). |
| 2 | Trưởng **đang đứng điểm chờ** (`bot.pool_waiting`) → KHÔNG tự bán, chỉ log "lệnh bán chỉ áp dụng cho phụ". |
| 3 | Các phụ lần lượt nhận lệnh, giãn `POOL_SELL_CASCADE_S = 2.0 s/acc`, đúng thứ tự tab (`pool_subs`). |
| 4 | Phụ chưa ▶ hoặc đang ⏸ → bỏ qua + log lý do (không tự ▶ lại). |

Phụ nhận lệnh qua chính `_trigger_force_sell` (đặt `force_sell`) → countdown
trả `"SELL"` sau 3-2-1 → `_run_pool_sub_trip` xin hàng đợi FIFO ra điểm chờ.
`bot.pool_waiting` bật trong 2 vòng nhận phụ (`_run_pool_leader_receive`,
`_run_pool_leader_receive_round`) và tắt khi trưởng rời điểm chờ đi bán
(`_pool_leader_sell_cycle`) — nhờ vậy ⏸/💰 ở tab trưởng vẫn MỞ khi đứng
điểm chờ nhưng vẫn KHOÁ khi đang bán (`ui/handlers/table.py`).

Trưởng đang đứng điểm chờ mà lỡ có cờ `force_sell` → vòng nhận tự xoá cờ
và log "lệnh bán chỉ áp dụng cho phụ" (tránh lượt countdown kế bán oan).

### ⏸/▶ tab trưởng = ⏸/▶ cả nhóm

- `⏸` trưởng → pause trưởng rồi cascade pause từng phụ (giãn
  `POOL_PAUSE_CASCADE_S = 0.3 s` để không nghẽn UI thread khi `pause()`
  phải dừng scanner của từng acc).
- `▶` trưởng → reload config + resume trưởng rồi cascade resume các phụ
  đang ⏸.
- Nhóm **không** `clear_train_spot` khi resume (khác acc thường): phụ và
  trưởng cùng-train cần bãi cũ để cày nốt rồi chat về bãi.

### Resume khi đang cày — cày nốt thời gian (`bot/countdown.py`)

- `BotCore._cycle_total` giữ tổng của chu kì đang cày. Khi resume
  (`_saved_elapsed > 0`): dùng lại đúng tổng đó, **không random lại**, và
  **không tính lại mốc T0** (thời gian tạm dừng đã bị trừ khỏi `start`;
  tính lại T0 sẽ làm phụ lệch nhịp khỏi trưởng).
- Log `▶ Cày nốt <n>s` + tiến trình `▶ Cày nốt mm:ss`; kết thúc chu kì
  mới xoá `_cycle_total`.
- Nhánh `RESUME` trong `_run_classic_mode` (`bot/session.py`): với phụ /
  trưởng cùng-train → `_skip_next_p2 = True` và `continue` (cày tiếp),
  KHÔNG lấy bãi mới, KHÔNG chat ra Đại Lý. Acc thường giữ nguyên hành vi
  cũ (P1 → P2 lấy bãi mới).
- `_pt_leader_round` bỏ chờ popup ngay khi thấy cờ resume (chưa bấm gì)
  → nhường cho vòng nhận xử lý.

### Resume khi đang đứng điểm chờ

Cả 2 vòng nhận của trưởng (`p_pool_trade.py`) kiểm tra cờ resume ở đầu
vòng:

1. Log `▶ RESUME — P1 rồi về điểm chờ nhận phụ`.
2. Chạy `_run_phase_1()` (đã có Quân Đoàn → mở rồi đóng X, idempotent).
3. `_pool_go_to_wait_spot()` chat lại `@GOTO` điểm chờ đã cấu hình.
4. Đặt lại `last_progress` (đồng hồ im 300 s của lượt A+B) để pause dài
   không bị tính là "không còn phụ xin giao dịch".

Chưa kiểm chứng live — dry-run offline `_probe` đã chạy 8 kịch bản
(resume cày nốt, resume điểm chờ, 💰 trưởng đang train / đang chờ / phụ
pause, ⏸▶ cả nhóm).

## Cập nhật 2026-11-25 (lỗi live) — phụ chỉ "phù về" khi trưởng đứng điểm giao dịch

Lỗi live: nhấn 💰 ở tab trưởng **và** một tab phụ → hết 3-2-1 cả hai cùng
chạy P3 "phù về Đại Lý" trong khi trưởng còn đang train/bán. Yêu cầu:
trưởng "phù về" (đi bán) thì cả nhóm bị khoá; chỉ khi trưởng bán xong và
**đứng ở điểm giao dịch** phụ mới bắt đầu phù về.

### Cờ chia sẻ `pool_leader_ready` (`state/runtime.py`)

`set_pool_leader_ready(v)` / `pool_leader_ready()` — cùng khoá
`_pool_trip_lock`, mặc định `False`. Chỉ tab trưởng ghi; mọi tab phụ đọc.

Trưởng ghi cờ qua `BotPoolTrade._set_pool_waiting(v)` (gộp luôn
`bot.pool_waiting` cho UI) ở 2 vòng nhận:

| Thời điểm | Cờ |
|---|---|
| Bắt đầu `_run_pool_leader_receive` / `_run_pool_leader_receive_round` (đã tới điểm chờ) | `True` |
| Rời điểm chờ đi bán (`_pool_leader_sell_cycle`, cả 2 vòng) | `False` → `True` khi về lại điểm chờ |
| Resume: rời điểm chờ chạy P1 rồi chat về (`_resume_after_pause`) | `False` → `True` sau khi chat về |
| Hijack: rời điểm chờ hồi sinh P6 rồi quay lại | `False` → `True` sau khi về |
| Kết thúc vòng nhận (về bãi / ■ / lỗi) — `finally` | `False` |
| ⏸ trưởng (thao tác tay, `ui/handlers/bot_control.py`) | `False`; ▶ không bật lại ngay — chờ trưởng về tới điểm chờ |

### Phụ chờ tại bãi (`bot/p_pool.py`)

`_run_pool_sub_trip_inner` gọi `_wait_leader_at_trade_spot()` **trước**
`_pool_sub_go_to_wait()` (tức trước P3):

1. Phụ vẫn xin gate FIFO như cũ → giữ đúng thứ tự phụ, và gate là thứ tự
   vào chuyến (mỗi lúc 1 phụ).
2. Cờ `pool_leader_ready()` = `False` → đứng tại bãi (auto vẫn cày), poll
   1 s/lần, log "⏳ Trưởng chưa bán xong / chưa tới điểm giao dịch — phụ
   chờ tại bãi (không phù về)" + cảnh báo mỗi 60 s.
3. Cờ bật → log "👑 Trưởng đã ở điểm giao dịch (chờ N s) — phụ phù về"
   rồi mới chạy P3 + chat ra điểm chờ.
4. Không timeout (đúng spec "phụ chờ tại bãi tới lượt"); ■ hoặc P6 chen
   ngang vẫn xử lý bình thường (gate nhả trong `finally`).

Vòng nhận cùng-train có timeout B (300 s không phụ nào tiến triển) nên
phụ chờ lâu hơn 300 s vẫn không làm trưởng kẹt cứng: trưởng nhả gate, về
bãi mở chu kì mới, phụ phù về ở lượt kế.

Dry-run offline: T1 trưởng bật cờ sau 3 s (log đúng thứ tự chờ → phù
về), T2 ■ khi đang chờ → dừng sạch, T3 cảnh báo đúng mốc 60/120 s, T4
`_run_pool_sub_trip_inner` chỉ gọi P3 sau khi cờ bật, T5 cờ bật sẵn →
không chờ. Chưa kiểm chứng live.

## Cập nhật 2026-11-25 (lỗi live) — bỏ test "ruột vàng" của thẻ mục tiêu

Lỗi live (run 23:22): cả 5 phụ lần lượt tới điểm chờ đều báo
`✖ Không thấy thẻ mục tiêu (đã chọn trưởng?)` 3 lần rồi
`❌ Giao dịch lỗi 3 lần — dừng lượt (0 món đã dồn)`; trưởng chờ popup
10 phút (`⚠️ Không thấy popup xin giao dịch trong 5 phút`). Nhìn tool như
"click giao dịch sai chỗ" nhưng thực tế click đúng.

### Bằng chứng

Ảnh `screenshots/pool_trade_card_fail.png` (dump lúc timeout): bảng trái
mở, dòng đầu là **blUEsKy** (trưởng) → `_FIRST_AVATAR=(22,252)` đúng;
thẻ mục tiêu nổi của trưởng hiện rõ ở (608,150). Chạy `find_target_card`
trên chính ảnh này:

| Kiểm tra | Giá trị | Ngưỡng | Kết quả |
|---|---|---|---|
| Hough + tinh chỉnh vành | (308,90) r=31 → vành 0.64 | ≥ 0.45 | đạt |
| Dải máu bên trái vành | 102 px | ≥ 60 | đạt |
| Ruột vành tỉ lệ vàng | **0.387** | ≤ 0.25 | **loại** |

Ruột vàng 0.387 vì thẻ này lộ **mặt mộc** của blUEsKy: da BGR (125,157,199)
= HSV (13,95,199) nằm trong `GOLD_LO–GOLD_HI`. Cùng thẻ đó ở run
20261122_170806 nhân vật đeo mặt nạ trắng → ruột 0.06 → đạt. Vậy test
ruột vàng phụ thuộc *chân dung/trang bị*, không phải cấu trúc thẻ.

### Sửa (`bot/trade_card.py`)

Bỏ hẳn test "ruột vành không được vàng" (và hằng `INNER_MAX_RATIO`).
Còn 2 bộ lọc cấu trúc: vành vàng ≥ 0.45 + dải máu đỏ/vàng liền mạch ≥ 60 px.

Đo lại toàn bộ ảnh thật:

- 72 khung `trade_test/20261122_170806`: **không đổi** — 23 khung khớp
  (607,148) vành 0.60, 49 khung None (đúng con số ghi trong docstring cũ).
- Ứng viên bị loại trong cửa sổ giao dịch (ô đồ, avatar preview) có dải
  máu ≤ 43 px → dải máu là bộ lọc quyết định, test ruột vàng không đóng
  góp gì (tắt nó không thêm khung nào khớp sai).
- Toàn bộ `screenshots/*.png`: chỉ thêm đúng 1 khung — ảnh fail nói trên
  giờ khớp (608,150) vành 0.64; các ảnh khác giữ nguyên.

Chưa kiểm chứng live (cần khởi động lại tool để nạp code mới).


## Cập nhật 2026-11-26 — điểm giao dịch phải lệch ≤ 1 px

Yêu cầu: trưởng và phụ chỉ được coi là "tới điểm giao dịch" khi toạ độ
đứng yên lệch đúng điểm chờ **≤ 1 px**. Không nhận "px gần đúng" (±10 như
các chuyến khác).

### Sửa (`bot/p_pool.py`)

- Hằng mới `POOL_TRADE_SPOT_TOL = 1` (cạnh `POOL_ROUND_IDLE_S`).
- `_pool_confirm_arrival(..., tol=COORD_TOLERANCE)`: so toạ độ đứng yên với
  điểm chờ theo `tol` truyền vào (mặc định vẫn ±10 cho các chuyến khác).
  Lệch > tol → log
  `⚠️ Đứng yên tại (x,y) lệch điểm chờ (cx,cy) > N px — thử lại` và trả
  `RETRY` (luồng gọi sẽ chat @GOTO lại).
- `_pool_travel(..., tol=COORD_TOLERANCE)` truyền `tol` xuống
  `_pool_confirm_arrival`.
- Chỉ `_pool_go_to_wait_spot` (điểm giao dịch) gọi
  `tol=POOL_TRADE_SPOT_TOL`; `_pool_return_to_farm` (±10) và các chuyến
  xác nhận bằng NPC (`confirm_by='npc'`) giữ nguyên.

### Dry-run (stub `wait_for_arrival_stuck_only`, điểm chờ 240,217)

| Đứng yên tại | Kết quả |
|---|---|
| (240,217) | ARRIVED |
| (240,218) | ARRIVED (lệch 1 px theo trục y) |
| (239,217) | ARRIVED (lệch 1 px theo trục x) |
| (240,219) | RETRY — lệch > 1 px |
| (238,217) | RETRY |
| (232,222) | RETRY |
| (0,0) | RETRY |

Chuyến về bãi giữ tol 10: (65,73)/(72,75) ARRIVED, (76,73) RETRY — không
đổi hành vi cũ.

### Lưu ý OCR

Toạ độ đọc không được (lx/ly = -1) thì không so được nên vẫn nhận
`ARRIVED` (điều kiện `lx >= 0 and ly >= 0`). Nếu muốn chặn luôn trường
hợp này (bắt đọc lại toạ độ) thì phải sửa thêm — chưa làm vì
`wait_for_arrival_stuck_only` đã trả ARRIVED dựa trên "đứng yên" với
toạ độ hợp lệ trong đa số trường hợp.

Chưa kiểm chứng live (cần khởi động lại tool để nạp code mới).

## Ghi chú — P6 khi chỉ chạy 1 acc

Luồng khi PK (Trọng Thương) với 1 acc thường (không bật Dồn vàng khoá):

1. Scanner P6 (4 s/lần) thấy popup → `_handle_hijack` hồi sinh ngay (popup
   có đếm ngược), `stop_after_revive=True`.
2. PC: `_pc_p6_mount_and_goto_daily` — mở tab Quân Đoàn trong chat → lên
   ngựa (chờ 4 s) → OCR 3 dòng chat tìm link "Đại Lý (x,y)" → bấm link →
   poll đứng yên ≤150 s, yêu cầu map DAILY.
3. Xin lượt bán ưu tiên → `_run_phase_4(healing_snapshot=True,
   confirm_npc=True)` (bán + luôn trị liệu) tại Bỏ Lương; trước cú click
   NPC P4 xác nhận đã sát NPC (icon "..." + đứng yên), chưa tới thì gửi
   lại `@GOTO_2_218_199` (60 s × 2 lần).
4. Vòng kế tiếp: `_turn_on_auto` rồi P2 gửi @GOTO về lại bãi train đã lưu →
   cày tiếp. **Không** đứng chết ở Bỏ Lương.

Các trường hợp có thể dừng lại:

- P4 trả `NO_TRAIN_SPOT` (chưa từng lưu bãi train) / `GATE_NOT_REACHED` /
  `STOPPED` → luồng dừng (đúng thiết kế "không bãi thì không chạy").
- Link "Đại Lý" trong chat không có (vd PK ngay chu kì đầu, tool chưa gửi
  @GOTO Đại Lý lần nào) → fallback bấm dòng chat mới nhất; poll TIMEOUT
  150 s → P4 chờ HUD Đại Lý 120 s rồi xác nhận sát NPC (60 s × 2 lần gửi
  lại `@GOTO_2_218_199`). Vẫn chưa tới → không bán mù: trị liệu (nếu bật)
  + về bãi ngay, chu kì sau bán lại. Có thể mất 1 chu kì nhưng không kẹt
  vĩnh viễn và không bán nhầm khi đứng giữa đường.
- Trưởng Dồn vàng khoá **không** tích "cùng train": `_pool_leader_wait()`
  tắt scanner P5/P6 → nhân vật đứng ở điểm chờ trong thành, không tự hồi
  sinh nếu bị PK (theo thiết kế vì đứng trong thành).
- Trưởng tích "cùng train" mà nhóm **không có phụ** (`pool_sub_count=0`):
  mỗi chu kì bán xong vẫn ra điểm chờ và chờ đủ `POOL_ROUND_IDLE_S` = 300 s
  (điều kiện B) rồi mới về bãi → mỗi chu kì mất thêm 5 phút đứng im.
  Muốn bỏ lượt chờ này khi không có phụ thì phải sửa luồng (chưa làm —
  cần chốt với người dùng vì đổi hành vi nghiệp vụ).

## Cập nhật 2026-11-26 — bán đồ PC: xác nhận sát NPC, cứu hộ khi không mở bảng, thất bại thì trị liệu + về bãi

Chốt với người dùng (26/11): (a) xác nhận sát NPC 60 s × 2 lần gửi lại;
(b) bán thất bại → về bãi NGAY (không đợi chu kì sau); (c) vẫn trị liệu
trước khi về bãi (nếu bật cờ Trị liệu / nhánh P6).

### 1. Trước khi bấm NPC Bỏ Lương (chỉ khi `confirm_npc=True`)

Chỉ bật cho các luồng KHÔNG đi qua P4-short (P4-short đã chờ icon "...")
hoặc chưa chắc vị trí: P6 hồi sinh → P4, `_force_sell_cycle`, MODE_SELL.
Luồng chu kì thường (P3 → P4-short) và trưởng Dồn vàng
(`_pool_travel(confirm_by='npc')`) giữ nguyên, không thêm độ trễ.

1. `wait_for_npc_button(click_coord=(632,700), max_wait=60 s, min_dots=1,
   confirm_polls=2)` — chốt khi icon "..." hiện + đứng yên 2 vòng
   (sau 4 s khởi động chung).
2. Chưa chốt → gửi lại `@GOTO_2_218_199` qua khung chat Quân Đoàn:
   mở chat (425,673) → ô nhập (76,555) → gõ lệnh → Gửi (365,518) → đóng
   popup (409,107) → bấm link mới nhất (632,700) → poll lại 60 s.
3. Tối đa 2 lần gửi lại (tổng 3 lần poll ≈ 190 s xấu nhất). Hết → coi như
   bán thất bại, đi luồng cứu hộ mục 3.

### 2. Bảng Bỏ Lương không mở sau cú click NPC

`_ensure_shop_ban_view`: khi bảng chưa mở, thử mở từ NPC **2 lần** thay vì
1. Trước lần 2: đọc UI state — đang mở túi đồ (`IN_INVENTORY`) thì bấm ô HUD
(1240,352) tối đa 2 lần cho tới khi đóng; khu kỹ năng thì bỏ qua.

### 3. Bán thất bại → (trị liệu) → về bãi ngay

- `sell_only=True` (trưởng Dồn vàng): trả `SELL_OPEN_FAIL` — wrapper sẵn có
  đưa trưởng về điểm chờ (không trị liệu, không về bãi).
- Acc thường: status `SELL_OPEN_FAIL` (không mở được bảng / không tới NPC)
  hoặc `SELL_FAILED` (vòng bán không xác nhận bán xong). Luồng cứu hộ:
  1. Nếu bảng Bỏ Lương còn mở → bấm X (1098,120) tối đa 3 lần tới khi đóng.
  2. Luôn mở chat + gửi `@GOTO_2_291_171` (chỗ trị liệu) rồi đóng popup —
     giống bước 1–4 của flow chuẩn, để dòng @GOTO bãi tụt xuống dòng giữa.
  3. Cờ Trị liệu bật: bấm link mới nhất (632,700) → chờ icon "..."
     (max 300 s) → bấm NPC (844,478) + (450,417) × 3, giãn 2 s.
     Không chờ được icon → bỏ trị liệu, đi tiếp.
  4. Đọc toạ độ dòng chat bãi (`read_chat_target_location`); chỉ bấm link
     giữa (632,649) khi đọc được toạ độ hợp lệ và KHÔNG phải map thành.
  5. Chờ tới bãi: 4 s khởi động + stuck 2 + so toạ độ đích
     (`wait_for_arrival_stuck_only`, rescue (642,696), bắt buộc nhân vật
     đã chạy khỏi anchor). Tới → `execute_post_arrival_steps` (bật auto,
     khôi phục train_spot nếu thiếu). Không tới → trả status, chu kì sau
     bán lại.
- Wrapper `_run_phase_4`: `SELL_OPEN_FAIL` / `SELL_FAILED` → log WARNING +
  thông báo UI "Không bán được lượt này — đã trị liệu + về bãi", trả True
  để luồng chạy tiếp (không còn log sai "✔ P4 hoàn tất (PARTIAL)").

Đã compile + dry-run 11 nhánh bằng stub (xác nhận NPC đạt/trượt 2 lần
gửi lại/STOPPED; cứu hộ sell_only; shop không đóng được; về bãi thành
công; link trỏ thành; trị liệu bật/tắt; arrival TIMEOUT). Chưa test live
— cần khởi động lại tool.

## Cập nhật 2026-11-26 (lỗi live 15:25) — nạp đồ thử lại 3 lần + bật P5 ngay sau trị liệu

Chốt với người dùng (26/11), duyệt từng bước:

### 1. Nạp đồ không bỏ lượt khi game nuốt cú click (duyệt "bước 1")

Lỗi live 15:25: vòng giao dịch nạp **6/9** ô Bản thân thì cú click ô đầu
**bị game nuốt** (danh sách còn dồn ô sau khi đặt món trước, 6 acc tải
nặng) → dò "Đặt lên" trượt ngay lần đầu → tool coi như **hết túi** dù ảnh
`pool_trade_fill_fail.png` cho thấy túi còn ~13 món → cả chuyến chỉ giao
dịch 1 lượt lẻ.

`_pt_fill_items` (`tlapp/bot/p_pool_trade.py`):

- Click ô đầu không thấy "Đặt lên" → **click lại ô đầu tối đa 3 lần**
  (`_FILL_MISS_RETRIES = 3`), mỗi lần cách **0.8 s** (`_FILL_RETRY_SETTLE_S`)
  cho danh sách dồn xong; mỗi lần vẫn dò 2 s × đa tỉ lệ như cũ.
- Trượt đủ 3 lần → lưu `pool_trade_fill_fail.png` + log **score cao nhất**
  (dò ngưỡng 0) để phân biệt "hết túi thật" (score thấp) với "tooltip mở
  sai chỗ" (score gần 0.85) → mới kết luận hết đồ và dừng nạp.
- Vẫn kiểm tra cửa sổ giao dịch trước mỗi lần click lại — cửa sổ đóng giữa
  lúc nạp thì dừng, không click mù vào map.
- Không đổi ngưỡng 0.85, mẫu 42×26, toạ độ ô đầu (694,196), nhịp 1 s/món.

### 2. Bật P5/P6 theo cú click link (đã thay bằng luật 10 s — xem mục cuối)

Bước trung gian (đã bị thay): P5 bật ngay sau trị liệu. Luật chốt 26/11 là
**mọi cú click link chat** → P6 bật ngay, P5 bật sau **10 s khởi động**;
tới nơi → P5 tắt, chỉ còn P6. Chi tiết ở mục
"Cập nhật 2026-11-26 — P5 sau 10 s ở mọi link chat" cuối file.

**Không đụng** luồng teleport: `_try_phase_4_branch_teleport` + bảng
`PHASE_4_BRANCH_COMMON_PRE` / `PHASE_4_BRANCH_FINAL_STEPS` theo từng map là
thiết lập cố ý của người dùng (bằng chứng 13:54 Miêu Cương, 18:42 Hoàng
Long Phủ — logs/app_pc.log:8180, :45378). HUD còn đọc tên map cũ (DAILY)
cho tới khi tới nơi là bình thường, không phải lỗi.

Đã compile OK (`py_compile` cả 2 file). Build đang chạy (khởi động 14:43:50)
vẫn nạp code cũ → cần người dùng khởi động lại tool. Kiểm chứng: chuyến
giao dịch **≥ 12 món** phải chạy nhiều vòng 9 món liên tiếp, và log P5 phải
xuất hiện trong đoạn teleport/chạy bộ.

## Cập nhật 2026-11-26 — P6 bật ngay + P5 sau 10 s ở MỌI link chat

Chốt với người dùng (26/11): "acc chính cũng bật ngay sau khi click vào link
và khởi động 10 s cho tất cả các account trước khi bật P5". Áp dụng cho
**acc thường, phụ và trưởng dồn vàng khoá** (cả nhánh Phó Bản).

### Luật

| Thời điểm | P6 (Trọng Thương) | P5 (Chú ý) |
|---|---|---|
| Trước khi bấm link (Đại Lý / đứng chờ) | theo luồng cũ | tắt |
| **Vừa bấm link chat** | **bật ngay** | tắt, hẹn **10 s** |
| 10 s sau cú bấm (đang chạy/teleport) | bật | **bật** |
| **Tới nơi** (ARRIVED) | bật | **tắt** |

P6 bật ngay từ cú click để không mù popup Trọng Thương khi nhân vật đang di
chuyển (trước đây đoạn chạy link chỉ có P5, chết giữa đường là mù).
P5 chỉ có tác dụng dọn popup "Chú ý" lúc di chuyển → tắt khi đã tới bãi.

### Code

`tlapp/bot/session.py`:

- `P5_LINK_STARTUP_S = 10.0`.
- `_arm_p5_after_link()`: bật/giữ scanner với **P6=True, P5=False** rồi hẹn
  `threading.Timer(10 s)` gọi `_p5_arm_fire(token)`. Timer có **token**
  (`_p5_arm_token`): mọi lần `_stop_scanner()` / `_p5_arrived()` / lần arm
  mới đều tăng token → timer cũ không bật P5 oan. Scanner đang bật P5 sẵn
  thì giữ nguyên (không hạ xuống rồi bật lại).
- `_p5_arm_fire(token)`: token còn khớp + scanner còn sống → P5=True,
  P6=True, log "🔔 Đã khởi động 10s — bật quét P5 (Chú ý)".
- `_p5_arrived()`: tăng token (huỷ hẹn) + P5=False, P6=True.

### Điểm gọi (mọi cú click link chat)

- Acc thường (`tlapp/team/p4_ban_do.py`): (1) link bước 5 nhánh Trị liệu
  `(632,700)`; (2) link bước 10 `COORD_PHASE_4_CLICK_CHAT_LINE_720`; (3)
  link nhánh cứu hộ bán lỗi `(632,700)`; (4) Phó Bản bước 5 và bước 12
  qua tham số `on_link_click` của `_execute_phoban_flow` (caller P4 + pool).
- Pool (`tlapp/bot/p_pool.py`): `_pool_click_goto_line` — cả nhánh click
  đúng dòng ROI lẫn fallback dòng đáy; `_pool_enter_phoban_and_farm` truyền
  `on_link_click`. Tới nơi (`_pool_confirm_arrival`,
  `_pool_travel(confirm_by='npc')`, Phó Bản ARRIVED, `_pool_revive`) gọi
  `_p5_arrived()`.
- B11 P4: bỏ lần bật cũ, chỉ còn `on_arrival_done` → `_p5_arrived()`.

### Hệ quả hijack (do P6 chạy trong lúc di chuyển)

`wait_for_arrival_stuck_only` trả `HIJACKED` khi chết giữa đường → thêm
return sớm `HIJACKED` ở B11 và nhánh cứu hộ P4 (trước đây chỉ có `STOPPED`)
để `_run_phase_4` gọi `_handle_hijack` thay vì báo SUCCESS. Phó Bản và pool
đã có sẵn; `_HijackNow` là `BaseException` nên không bị `except Exception`
nuốt. Trưởng đứng điểm chờ giờ cũng có P6 → chết tại chỗ được hồi sinh qua
`_HijackNow` → `_pool_revive()` (các vòng chờ đã bắt sẵn).

### Giới hạn đã biết

- ⏸ giữa lúc đang chạy link → `_stop_scanner` huỷ hẹn P5; ▶ chỉ bật lại P6
  (giống hành vi trước đây: P5 không tự hẹn lại), P6 vẫn phủ.
- Chưa test live. Build đang chạy (14:43:50) nạp code cũ → **cần khởi động
  lại tool**. Kiểm chứng: từ cú click link, scanner chỉ có P6 (log
  "[Scanner] Bật quét P5/P6" khi thread mới được tạo), rồi ~10 s sau có
  "🔔 Đã khởi động 10s — bật quét P5"; tới bãi thì P5 tắt. Chết giữa đường
  phải ra log HIJACKED + hồi sinh.

## Cập nhật 2026-11-26 (duyệt "duyệt code đi") — phụ/trưởng về bãi có TRUYỀN

Trước: `_pool_return_to_farm` chỉ có 2 nhánh — Phó Bản (12 bước) và
click dòng chat đi bộ. Map thường có trong bảng Truyền của P4 (7 map, kể cả
HOANGLONGPHU) vẫn đi bộ, trong khi acc thường ở bước 9 P4 lại Truyền.

Nay (`tlapp/bot/p_pool.py`, dùng chung cho phụ và trưởng cùng-train):

1. Sau khi chat @GOTO về bãi + lên ngựa, gọi `_pool_read_own_chat_line`
   — đọc 3 dòng chat (mới nhất trước, 2 lượt, giãn 0.6 s) và chỉ nhận dòng
   có toạ độ **khớp bãi của mình ±10 px** (kênh Quân Đoàn dùng chung nhiều
   acc → không lấy dòng của acc khác để chọn map).
2. Có dòng của mình → gọi `tm._try_phase_4_branch_teleport(...,
   chat_info=info)` — **đúng hàm của bước 9 P4**: đối chiếu 7 map
   (`PHASE_4_BRANCH_FINAL_STEPS`, HOANGLONGPHU = 446,526 + 435,416), mở
   mini map → trạm → tắt popup → ô thoại → trạm đích. Không đổi toạ độ,
   không đổi bảng.
3. Không đọc được dòng chat / map không có trong bảng → **đi bộ như cũ**
   (log "⚠️ Không đọc được dòng chat của mình — bỏ Truyền").
4. Sau Truyền vẫn click link và `_pool_confirm_arrival` đối chiếu toạ độ
   như trước; hijack giữa Truyền → `_HijackNow` → hồi sinh như mọi điểm.
5. Lần thử 2 (arrival fail) **không Truyền lại** — đã ở gần bãi.

`_try_phase_4_branch_teleport` thêm tham số tuỳ chọn `chat_info` (P4 cũ
không truyền → vẫn tự đọc chat như trước, hành vi không đổi).

Đã compile OK. Build đang chạy nạp code cũ → cần khởi động lại tool.
Kiểm chứng live: log chuyến về bãi của phụ phải có
`[P4 Branch] ⭐ MATCH Map 'HOANGLONGPHU' → BẮT ĐẦU TELEPORT!` rồi
`🌀 Đã Truyền về gần bãi (HOANGLONGPHU) — click link tới đúng bãi`.

## Cập nhật 2026-11-27 — bảng Truyền mở rộng theo mô tuýp "map chat → nút bấm"

Bảng Xa Truyền Chí đo live trên cửa sổ 1280×720 (PrintWindow, không chiếm
chuột). Toạ độ là TÂM nút:

| Hàng | Trái (x=450) | Phải (x=829) |
|---|---|---|
| y=419 | Lạc Dương | Tổ Châu |
| y=474 | Nam Hải | Thảo Nguyên |
| y=529 | Hoàng Long Phủ | Miêu Cương |
| y=584 | Thạch Lâm | Vô Đi |

Bảng 50 xu: Xác nhận (450,419) — Hủy bỏ (829,419).

`PHASE_4_BRANCH_FINAL_STEPS` (16 map) giờ = (nút đích, Xác nhận):

- Trùng tên: MIEUCUONG→(829,529); NAMHAI→(450,474);
  HOANGLONGPHU→(450,529); QUYNHCHAU→**Nam Hải (450,474)** (trước sai: Vô Đi).
- Cùng khu (đi bộ tiếp): LIEUTAY/THUYKINHHO/TIENVUONGPHAN→Thảo Nguyên
  (829,474); TRUONGBACHSON→Hoàng Long Phủ (450,529);
  HOANGLONGDONG/MAILINH→Vô Đi (829,584);
  DIEMHO/NAMCHIEU/DAOHOANGUYEN/THIENKHANHTHUDONG/BACHSADIEMKHANH→Thạch Lâm
  (450,584).
- CONLONSON: danh sách phải kéo lên 1 hàng (Unity bỏ qua con lăn) —
  `PHASE_4_BRANCH_SCROLL_DRAG = (635,560)→(635,440)` kéo tại rãnh giữa 2 cột
  (không bấm nhầm nút; kéo dư kẹp ở cuối danh sách), chờ 1 s rồi bấm
  (450,585) + Xác nhận. Kích hoạt qua `PHASE_4_BRANCH_SCROLL_MAPS`.
- Khớp tên theo khoá DÀI trước (BACHSADIEMKHANH không bị DIEMHO nuốt).

`_drag_at_720p` thêm vào `tlapp/team/core.py` (PC: `ctrl.drag_720`; LD:
`adb_ctrl.swipe_720p`) — cùng cơ chế đang dùng cho menu giao dịch.

Đã test live kéo trên acc o0 lúc 19:36 27/11 (PostMessage ngầm, không bấm
đích/xác nhận): kéo (635,560)→(635,440) làm danh sách lên đúng 1 hàng —
hàng cuối hiện "Côn Lôn Sơn | Ta chờ đi ngang qua"; kéo ngược 40 px trả
về trang đầu "Lạc Dương | Tổ Châu". Script test: `_probe/live_drag_conlon.py`.

## Chốt 2026-11-28 — Mô hình "trưởng đi nhận đồ tại bãi" (thay mô hình điểm chờ)

Trạng thái: **đã code xong 28/11** (chưa test live) — thay hẳn mô hình điểm
chờ. Cần khởi động lại tool để nạp code mới.

### Nguyên tắc chung

- **Đảo chiều**: trưởng đi tới bãi train của từng phụ. Phụ **suốt quá trình
  không rời bãi** — không P3, không P4, không về Đại Lý, không điểm chờ.
- **Không click nút Ngựa trong suốt quá trình** (kể cả sau khi Truyền 50 xu).
- Bỏ hẳn "điểm chờ" (`@GOTO_2_240_217` / `@GOTO_2_207_230`): trưởng đứng
  **Đại Lý** khi rảnh.
- Trưởng bán tại **Bỏ Lương `@GOTO_2_218_199`** như cũ; phụ không bán.

### Trưởng đi tới bãi của phụ

1. Phụ hết chu kì hoặc bấm **SELL** → phụ chat `@GOTO` vị trí đang đứng
   (train_spot đã lưu ở P2). Trưởng đọc dòng chat đó → biết **map**.
2. Chọn đường đi, đúng thứ tự:
   - **Phó Bản** (map id ≥ 1000) → quy trình Phó Bản;
   - **map thuộc bảng Truyền 16 dòng** → Xa Truyền Chí ở Đại Lý → bấm nút
     theo bảng → Xác nhận 50 xu → click link chat của phụ để vào đúng bãi
     (Côn Lôn Sơn: kéo danh sách trước);
   - **không thấy map** → click link chat, đi bộ.
3. Trưởng tới nơi → phụ **dừng train** → mở Đội ngũ → click trưởng → giao
   dịch như trong thành (9 món/vòng → Khóa → Giao dịch).

### Phụ sau giao dịch

- Đóng giao dịch → **bấm train lại** → mở Cài đặt bật **"tự động nhặt đồ"**
  (đúng thao tác đã chốt trước đó).
- **Đồng hồ chu kì vẫn chạy** — không reset khi giao dịch; hết chu kì mới
  xin lượt tiếp (hoặc bấm SELL tay).

### Trưởng về Đại Lý bán

1. Chat `@GOTO` **trạm truyền** ứng với map đang đứng (bảng 7 trạm dưới).
2. Tới trạm: click dấu **"..."** → hộp **"Xa Truyền Công"** → click
   **Đại Lý** = **hàng 1 bên trái (450,419)** → Xác nhận **50 xu (450,419)**.
   (Chốt 28/11: **mọi trạm** đều đặt nút Đại Lý ở hàng 1 trái.)
3. Về Đại Lý: chat **Bỏ Lương** `@GOTO_2_218_199` → click dòng chat → bán
   như P4 → đọc vàng.
4. Bán xong: đứng Đại Lý chờ phụ kế (hết chu kì / SELL). **Lặp vô hạn**
   tới khi bấm dừng hoặc tắt tool.

### Bảng 7 trạm truyền (chat → trạm ở map)

| chat | trạm ở map |
|---|---|
| `@GOTO_43_134_168` | Thảo Nguyên |
| `@GOTO_85_226_59` | Nam Hải |
| `@GOTO_49_146_209` | Hoàng Long Phủ |
| `@GOTO_64_196_156` | Miêu Cương |
| `@GOTO_60_208_200` | Thạch Lâm |
| `@GOTO_83_157_75` | Vô Đi |
| `@GOTO_75_131_121` | Côn Lôn Sơn |

Đang ở map nào thì chọn trạm của map đó; map không có trạm riêng thì chọn
trạm đại diện gần nhất (vd Trường Bạch Sơn → trạm Hoàng Long Phủ
`@GOTO_49_146_209`).

### Mode 2 — TÍCH "Nhóm trưởng cùng train"

- Phụ chạy y như Mode 1 (P1/P2, không rời bãi, sau giao dịch bật nhặt đồ,
  chu kì vẫn chạy).
- Trưởng có **chu kì riêng**: P1/P2 lưu train_spot của chính nó → train →
  hết chu kì P3/P4 bán → xử lý yêu cầu đã xếp hàng: đi giao từng phụ theo
  đúng luật trên, mỗi lượt giao xong trưởng về trạm → Đại Lý → bán → đi tiếp.
- Phụ giao xong chuyển **"pending"**: không xin lại trong chu kì hiện tại.
- **Phụ CUỐI xin vé** → trưởng train chung tại bãi phụ đó; xong vòng giao
  dịch cuối trưởng đọc lại train_spot của chính nó (lưu ở P2), di chuyển về
  → bắt đầu chu kì mới = **T0 mới**.
- Đồng hồ các phụ **chỉ restart tại T0** (trưởng bắt đầu chu kì mới), không
  reset theo lúc giao dịch.

### Đã chốt bổ sung (28/11)

1. **Mọi trạm**: nút Đại Lý nằm ở **ô đầu tiên (hàng 1 trái, 450,419)** như
   ảnh Côn Lôn Sơn — không cần đo riêng từng trạm.
2. Mode 2: trưởng train chung bãi phụ cuối → xong vòng giao dịch cuối →
   đọc train_spot của mình (lưu ở P2) → về bãi riêng → **T0**.
3. Phó Bản: giữ nguyên `_pool_enter_phoban_and_farm` rồi đi bộ tới đúng bãi.
4. **Túi đầy trước khi hết chu kì: KHÔNG xử lý** (chọn C) — phụ chỉ xin vé
   khi **hết chu kì** hoặc **bấm SELL tay**; không thêm cơ chế đọc "túi đầy".

### Ảnh hưởng code (đã thực hiện 28/11)

- **Bỏ hẳn**: combo "Điểm chờ" + `pool_wait_cmd` (UI + config); `_pool_wait_cmd`;
  override @GOTO thứ 2 ở P2 của phụ; P3/P4 ở phụ; mọi click Ngựa trong
  pooling (`_pool_mount_once`, dòng ngựa trong `_pool_revive`); cờ
  `pool_leader_ready`/`set_pool_leader_ready`/`transfer_pool_trip` (runtime).
- **`tlapp/bot/p_pool.py`**: viết lại theo mô hình mới — `_pool_station_for_map`
  (map bãi → trạm qua bảng Truyền 16 dòng của P4), `_pool_back_to_daily`
  (`"..."` (843,479) → Đại Lý (450,419) → xác nhận 50 xu (450,419) → chờ HUD
  'DAILY' tối đa 60 s), `_pool_travel_to_sub` (chat train_spot → Truyền nếu
  map trong bảng → click dòng chat → chờ tới đúng toạ độ → bật cờ
  `leader_at_sub`), `_pool_leader_serve` (tới bãi → `_pt_leader_round` lặp
  từng vòng 9 món tới khi phụ bật `state=AT_FARM` → về trạm → Đại Lý →
  Bỏ Lương bán → đứng chờ phụ kế), `_pool_sub_wait_leader_arrival` (poll
  cờ 2 s, tối đa 300 s), `_pool_stop_train`/`_pool_resume_train` (toggle
  auto tại chỗ, resume = `_turn_on_auto()` để bật luôn "Nhặt vật phẩm").
- **`tlapp/bot/p_pool_trade.py`**: `_run_pool_leader_receive` (Mode 1, lặp vô
  hạn) và `_run_pool_leader_receive_round` (Mode 2, đủ `pool_sub_count` phụ
  hoặc im 300 s) đều gọi `_pool_leader_serve`; nhả gate + clear cờ phụ trong
  `finally`.
- **`tlapp/bot/session.py`**: thêm cờ `_pool_auto_kept` — phụ vừa trade xong
  (auto đã bật lại trong chuyến) thì vòng lặp **không** bấm toggle auto lần
  nữa và **không** chạy P2 (phụ không rời bãi). Phụ không có bãi train →
  dừng luồng kèm thông báo (không cày/bán trong thành).
- **`tlapp/bot/p2_chat_goto.py`**: xoá override @GOTO điểm chờ của phụ.
- **`tlapp/state/runtime.py`**: giữ POOL TRIP GATE FIFO; bỏ cờ leader-ready
  và chuyền lượt (không còn dùng).

### Chốt bổ sung 28/11 (đợt 2) — tới nơi tuyệt đối + phụ đứng lại đúng bãi

1. **Trưởng chỉ tính "đã tới"** khi HUD đọc được **ĐÚNG toạ độ đích** trong
   lệnh @GOTO (`POOL_ARRIVE_TOL = 0`) **và đứng yên 2 lần liên tiếp**
   (`POOL_ARRIVE_STUCK = 2`, poll 2 s/lần; chờ khởi động 4 s sau khi click
   link). Đứng yên sai chỗ → bấm lại dòng chat tối đa 5 lần
   (`POOL_ARRIVE_MAX_RECLICKS`) rồi đăng lại @GOTO (2 lượt) — hết lượt thì
   bỏ lượt đó. Hàm: `_pool_wait_exact_arrival` (p_pool.py).
   - Áp dụng cho: trưởng tới bãi phụ, trưởng về bãi mình (cùng train), phụ
     tự đứng lại bãi. Bước bán/trạm (NPC cố định có thể đứng chắn điểm) giữ
     sai số `COORD_TOLERANCE` như cũ.
2. **Ngay khi trưởng tới nơi**, phụ: dừng auto tại chỗ → **chat lại
   @GOTO bãi của mình** → đóng popup chat → **click đúng dòng chat vừa
   đăng** → đứng yên đúng toạ độ (cùng luật trên) → **mới mở giao dịch**.
   Hàm: `_pool_sub_stand_on_spot`, gọi trong `_run_pool_sub_trip` sau
   `_pool_stop_train`. Bãi Phó Bản: bỏ qua bước này (chưa hỗ trợ link
   trong Phó Bản), giao dịch tại chỗ. Không xác nhận được toạ độ sau 2 lượt
   → vẫn mở giao dịch tại chỗ (log WARNING) để không treo trưởng.

### Điểm cần kiểm live (đợt test đầu)

1. Toạ độ `..."` (843,479) / Đại Lý (450,419) / xác nhận (450,419) đúng ở
   **cả 7 trạm** (mới kiểm trên ảnh Côn Lôn Sơn).
2. Sau Xa Truyền Công nhân vật đứng ở đâu trong Đại Lý — code đi bộ tới
   Bỏ Lương `@GOTO_2_218_199` trước khi bán; xác nhận không cần thêm bước.
3. Trưởng chỉ Truyền bằng Xa Truyền Chí khi HUD báo đang đứng Đại Lý (NPC
   Xa Truyền Chí chỉ có ở Đại Lý); map khác thì click link đi bộ. Kiểm live
   xem map bãi có trong bảng 16 dòng → có Truyền được từ Đại Lý không.
4. Bãi phụ không nằm trong bảng 16 map của P4 → `_pool_station_for_map`
   không ra trạm → bỏ lượt bán (đứng lại bãi phụ). Cần bảng "map → trạm
   đại diện" nếu định nhận các bãi ngoài bảng.
5. Phó Bản (chốt 28/11 — đợt 3): trưởng **vào** bãi phụ bằng luồng 12 bước
   (`_execute_phoban_flow`) như phụ về bãi; giao dịch xong **ra** bằng
   `_pool_leave_phoban`: bấm mini map (1199,114) → tab "Truyền tống" (975,288)
   → ô ngay dưới tab (972,333) → game tự đưa ra ngoài → poll HUD tới khi
   không còn "PHOBAN" (tối đa 60 s, thử lại 1 lần) → chat vị trí bán
   `@GOTO_2_218_199` + click dòng chat + chờ tới nơi. Phụ trong Phó Bản bỏ
   bước chat lại vị trí (link Phó Bản không dùng được), giao dịch tại chỗ.
   Cần kiểm live: toạ độ tab/ô trên ở từng Phó Bản, và bảng Bản đồ có đóng
   khi teleport xong không (nếu còn mở sẽ chắn ô chat).
6. Mode 2: hiện trưởng phục vụ xong phụ cuối → bán → về bãi mình ngay
   (không train chung ở bãi phụ cuối). Nếu muốn train chung bãi phụ cuối
   trước khi về, cần thêm bước.

## Chốt bổ sung 28/11 (đợt 3) — P6: hồi sinh → trị liệu → về bãi, BỎ bán

Áp dụng cho **mọi mode** (classic, MODE_TRAIN, nhóm dồn vàng — cả phụ lẫn
trưởng). Khi phát hiện Trọng Thương (P6):

1. `handle_phase_6_once(stop_after_revive=True, skip_hijack_mgmt=True)` —
   hồi sinh rồi tự chạy về Đại Lý như cũ (mount 1 lần, click link Đại Lý,
   poll HUD `DAILY` ≤150 s). Chờ 2 s.
2. Xin lượt P4 **ưu tiên** (priority=True) — chỉ để trị liệu + về bãi,
   **không mở NPC bán đồ**.
3. `_pool_sub_heal` — y nguyên như cũ: chat `@GOTO_2_291_171` → chờ NPC
   hiện → NPC (844,478) → hộp thoại (450,417) ×3.
4. `_pool_return_to_farm` — y nguyên như cũ: chat lại `train_spot` → đọc
   đúng dòng chat của mình → (ngoài Phó Bản) `_try_phase_4_branch_teleport`
   → click dòng chat → `_pool_wait_exact_arrival` (đúng toạ độ 0 px, đứng
   yên 2 lần). Phó Bản: vào bằng `_execute_phoban_flow` (12 bước).
5. Về bãi xong → ghi mốc `_count_anchor_at = now` → chu kì mới tính từ
   **lúc tới bãi** thay vì từ lúc bắt đầu chu kì.

Bước bán hàng **bị bỏ hoàn toàn** trong luồng P6 (không có "bán rồi mới
về"). Hàm dùng chung: `_p6_heal_and_return_farm` (p_pool.py).

Hành vi theo từng ngữ cảnh:

| Ngữ cảnh | Sau hồi sinh |
|---|---|
| Classic (`session._handle_hijack`) | xin lượt P4 ưu tiên → trị liệu + về bãi → lượt kế tiếp đếm chu kì từ lúc tới bãi |
| Nhóm — phụ đang đi bán (`_run_pool_sub_trip`) | trị liệu + về bãi mình → bật lại auto tại bãi (`_pool_auto_kept=False`) → lượt kế tiếp đếm từ lúc tới bãi |
| Nhóm — trưởng đang phục vụ (`_run_pool_leader_cycle_round`) | trị liệu + về bãi mình → trả `True` để **bỏ** bước "về bãi" lặp lại cuối vòng |
| Nhóm — trưởng đang chờ nhận phụ (`_run_pool_leader_receive`) / wait mode | chỉ trị liệu tại Đại Lý rồi `_stop_scanner()` (không có bãi để về khi còn chờ) |

- `_pool_in_phoban` được reset `False` ngay đầu bước trị liệu (sau P6 chắc
  chắn đang ở Đại Lý; cờ cũ còn bật sẽ làm lượt trưởng kế bấm mù).
- Trị liệu thất bại → chỉ log WARNING rồi vẫn về bãi (không chặn).
- Không xác nhận được về bãi (`NO_SPOT` / `FAIL`) → dừng acc, báo
  "⛔ Chưa về được bãi — kiểm tra rồi ▶" (tránh cày tại Đại Lý).
- Chu kì mới: `_countdown_after_arrival()` đọc `_count_anchor_at`; mốc cũ
  hơn 600 s thì bỏ và đếm như thường. Trong nhóm, trưởng ghi
  `set_pool_round(total, t0=now-elapsed)` = mốc tới bãi; phụ vẫn theo T0
  của trưởng (+3 s × thứ tự) như thiết kế cũ.

Cần kiểm live: sau hồi sinh P6 trên PC nhân vật có đúng là đang đứng Đại
Lý trước khi chat `@GOTO_2_291_171` không (nếu P6 đổi luồng chạy về, bước
trị liệu sẽ trượt NPC).

## Chốt bổ sung 28/11 (đợt 4) — P6 chạy thẳng tới NPC trị liệu

Thay nhánh "hồi sinh → chạy về Đại Lý → xin lượt P4 → chat lại vị trí trị
liệu" của đợt 3. Người dùng chốt: **bỏ lượt P4**, **vị trí trị liệu =
`@GOTO_2_291_171`** (Y Quán trong Đại Lý).

1. Bước 8 (flow 14 bước) / bước 7 (flow 13 bước) gõ
   `PHASE_6_GOTO_CMD = '@GOTO_2_291_171'` thay cho `@GOTO_2_218_199`.
   Hằng số đặt ở `tlapp/team/kernel.py` (trùng giá trị `POOL_HEAL_CMD`
   bên bot, không import chéo tầng).
2. Sau NPC hồi sinh (737,433) + detect UI (đóng túi nếu mở, chờ 3 s):
   `_pc_p6_mount_and_goto_healer`:
   - Tab Đoàn (761,615), chờ 2 s.
   - Nút Ngựa ROI (838,652)-(882,700), vàng ≥ 0.05 → bấm (860,676), chờ
     4 s; không thấy nút thì bỏ qua (link tự cho lên ngựa).
   - OCR 3 dòng chat (dưới → trên): ưu tiên dòng đọc ra **đúng toạ độ
     (291,171) ± `COORD_TOLERANCE` (10)**; hụt số thì lấy dòng map Đại Lý
     gần nhất; hụt hết thì bấm dòng đáy (651,692). Bấm giữa dải chữ xanh.
   - Chờ **icon "..."** của NPC (`wait_for_npc_button`): khởi động 4 s,
     poll 1 s, cần ≥1 icon + HUD lệch ≤1 px trong 2 vòng liên tiếp, tối
     đa 300 s; đứng yên 2 vòng không thấy icon → bấm lại link (tối đa 5
     vòng đọc toạ độ thất bại → click cứu hộ 1 lần).
3. Thread chính nhận `pc_at_healer` (status `ARRIVED`):
   - `at_healer=True` → `_p6_heal_here`: bấm NPC (844,478) chờ 2 s →
     hộp thoại (450,417) ×3, mỗi lần 2 s. Không chat lại @GOTO.
   - `at_healer=False` (timeout/stop) → fallback `_pool_sub_heal` cũ
     (chat `@GOTO_2_291_171`, click dòng, chờ icon "...").
   - **Không xin lượt P4** (bỏ hẳn `acquire_p4_turn` khỏi nhánh P6).
4. `_pool_return_to_farm` giữ nguyên: chat lại `train_spot` → Truyền nếu
   map có trong bảng 16 → click đúng dòng → chờ **đúng toạ độ 0 px +
   đứng yên 2 lần** (đọc map HUD) → bãi Phó Bản thì vào bằng 12 bước.
5. Tới bãi → ghi `_count_anchor_at` = now → chu kì mới tính từ lúc tới
   nơi (mọi mode); không bán.
6. Trưởng ở wait mode / đang chờ nhận phụ: `at_healer=True` → chỉ
   `_p6_heal_here` tại chỗ rồi `_stop_scanner()`; không thì
   `_pool_sub_heal` như cũ.

Cần kiểm live:
- Bấm link trị liệu từ **Địa Phủ** (sau hồi sinh) có tự chạy về đúng Y
  Quán (291,171) trong Đại Lý không.
- Icon "..." có nằm trong ROI (700,380)-(1050,600) tại NPC trị liệu và
  chốt đúng lúc đứng cạnh NPC không (nếu icon xuất hiện sớm khi còn
  đang chạy, điều kiện HUD lệch ≤1 px sẽ giữ không chốt nhầm).
- Dòng chat bán cũ `@GOTO_2_218_199` còn trong 3 dòng (do acc khác đăng)
  không làm bấm nhầm: OCR ưu tiên toạ độ 291,171; nếu chỉ còn link Đại
  Lý mà OCR hụt số thì vẫn có thể bấm nhầm — theo dõi log
  "📍 Không đọc được đúng toạ độ trị liệu".

## Chốt bổ sung 28/11 (đợt 5) — Trưởng KHÔNG train, Phụ chỉ bật train khi đã dồn hết

Người dùng chốt: **trưởng nhóm không bao giờ bật auto train** (chỉ giao
dịch); **phụ dừng train suốt lúc dồn đồ, chỉ bật lại khi lượt giao dịch
thực sự xong — tức vòng mới không còn vật phẩm để đặt lên**. Nhánh "trưởng
cùng train" bị bỏ hẳn.

1. `p_pool.py`: `_pool_leader_wait()` = pooling + role `leader` (không còn
   điều kiện `pool_train_leader`); xoá `_pool_leader_train_mode()`,
   `_run_pool_leader_cycle_round()`, hằng `POOL_ROUND_IDLE_S`.
   `run()` luôn đưa trưởng vào `_run_leader_wait_mode()` → không chạy
   P1/P2/countdown, không bấm auto. Trưởng chờ tại Đại Lý → tới bãi phụ
   → giao dịch → về bán → chờ tiếp (`_run_pool_leader_receive`).
2. `p_pool_trade.py`: xoá `_run_pool_leader_receive_round()` (vòng nhận
   hữu hạn A/B chỉ dùng cho cùng-train).
   `_pt_sub_trade_all()`: **bỏ kết thúc sớm khi `placed < 9`** — nạp
   thiếu ô chỉ mở vòng mới; chỉ trả về khi gặp vòng `EMPTY` (mở cửa sổ
   giao dịch mà không còn vật phẩm để đặt lên). Lúc đó mới log
   "✅ Xong lượt giao dịch … không còn vật phẩm để đặt lên" và
   `_run_pool_sub_trip` bật lại auto + nhặt đồ ngay tại bãi.
   `_pt_fill_items`: chưa đặt được món nào mà không thấy nút "Đặt lên" →
   log INFO "Không còn vật phẩm để đặt lên" (không lưu ảnh chẩn đoán);
   chỉ WARNING + `pool_trade_fill_fail.png` khi đã đặt >0 món rồi mới hụt
   nút.
3. `countdown.py`: bỏ toàn bộ đồng bộ T0 trưởng/phụ (`get_pool_round`/
   `set_pool_round`, offset +3 s/thứ tự tab, chờ mốc 30 s/900 s) — trưởng
   không train nên không phát mốc. Phụ và acc thường tự random chu kì;
   `_count_anchor_at` (về bãi sau P6) vẫn giữ.
4. `runtime.py`: xoá `set_pool_round`/`get_pool_round`. Trade flags + gate
   FIFO giữ nguyên.
5. UI: bỏ checkbox "Nhóm trưởng cùng train", bỏ `pool_train_leader` /
   `pool_sub_count` / `pool_sub_index` khỏi config; dòng ghi chú trong
   popup cấu hình nhóm nói rõ "Trưởng không train".

Cần kiểm live:
- Trưởng đứng Đại Lý, không bấm auto ở bất kỳ thời điểm nào (kể cả sau
  hồi sinh P6 / resume).
- Phụ: mỗi lượt dồn có thêm 1 vòng rỗng cuối (mở giao dịch → không tìm
  thấy "Đặt lên" → ABORT/EMPTY) → xong mới thấy log bật lại train; nếu
  log bật train khi vòng cuối vẫn còn nạp được món thì coi là lỗi.
- Sau khi phụ chốt vòng cuối, trưởng đóng cửa sổ + đi bán bình thường
  (trưởng chờ state `AT_FARM` do phụ đặt sau khi `_pt_sub_trade_all`
  trả về).

## Chốt bổ sung 28/11 (đợt 6) — Trưởng không bấm auto khi vào bãi phụ; phụ chờ trưởng đi bán

Hai lỗi live sau khi lên build đợt 5:

1. **Trưởng vẫn bị bật auto khi tới bãi phụ nằm trong Phó Bản.**
   Đường đi map thường (`_pool_confirm_arrival`) và nhánh bán không có
   cú bấm auto nào; thủ phạm là luồng vào Phó Bản: `_execute_phoban_flow`
   (`team/p4_ban_do.py`) khi ARRIVED luôn gọi `execute_post_arrival_steps`
   = bấm menu auto (1078,119) + auto đánh (901,115).
   - Thêm tham số `post_arrival_steps=True` cho `_execute_phoban_flow`
     và `_pool_enter_phoban_and_farm`; khi tới bãi mà cờ = False thì
     **không bấm auto** (chỉ log "Bỏ bước bật auto sau khi tới bãi").
   - `_pool_travel_to_sub` (chỉ trưởng đi nhận đồ) truyền
     `post_arrival_steps=False`. Các nhánh khác (P4 tự train, phụ về bãi
     sau P6 qua `_pool_return_to_farm`) giữ mặc định True.
   - Không dùng toggle mù để tắt auto (không có bộ nhận trạng thái auto;
     bấm mù khi auto đang tắt sẽ BẬT lên).

2. **Phụ bật lại train quá sớm** — ngay sau khi dồn hết đồ, trong khi
   trưởng còn đứng ở bãi. Yêu cầu: chỉ bật lại khi trưởng đã nhận xong
   và **bắt đầu rời bãi về bán**.
   - Trưởng: ngay sau log "📦 Phụ giao xong — trưởng đi bán" (trước khi
     rời Phó Bản / về Đại Lý) set cờ `leader_selling` của phụ đó.
   - Phụ: `_run_pool_sub_trip` set `state='AT_FARM'` → chờ
     `_pool_sub_wait_leader_selling()` (poll 1 s) thấy `leader_selling`,
     hoặc trưởng đã nhả gate, hoặc quá `POOL_LEADER_SELL_START_WAIT_S`
     = 60 s (WARNING, vẫn bật lại để không treo) → mới
     `_pool_resume_train()`.
   - `_pt_leader_round` nhánh ABORT: khi clear flags giữ lại
     `state='AT_FARM'` nếu phụ đã set (race đóng cửa sổ ↔ set AT_FARM),
     tránh trưởng chờ popup 5 phút.

Cần kiểm live:
- Trưởng vào bãi phụ trong Phó Bản: log "Bỏ bước bật auto sau khi tới
  bãi (trưởng chỉ nhận đồ)", nhân vật đứng yên (vẫn bị quái đánh) chứ
  không tự lao vào đánh.
- Phụ: log "📦 Giao xong N món — chờ trưởng rời bãi đi bán" rồi mới tới
  "🔔 Trưởng đã rời bãi đi bán — bật lại train + nhặt đồ"; hai log này
  phải theo đúng thứ tự sau log "📦 Phụ giao xong — trưởng đi bán" của
  trưởng.

## Chốt 28/11 (đợt 7) — Bỏ OCR chat khi trưởng đi tới bãi phụ

Đo live: từ "Phụ xin giao dịch — trưởng đi tới bãi" tới khi vào luồng Phó
Bản mất ~11 s vì `_pool_detect_phoban_by_chat` OCR 3 dòng chat × 4 kiểu
tiền xử lý × 2 lượt — dù map id trong train_spot (1500/1000) đã có sẵn
trong `KNOWN_MAP_IDS`. Sau khi chat lệnh, `_pool_click_goto_line` lại OCR
3 dòng chat lần nữa (~4-10 s, hay đọc sai số).

Sửa (p_pool.py):
1. `_pool_travel_to_sub` và `_pool_return_to_farm`: tra `KNOWN_MAP_IDS`
   TRƯỚC — biết key thì vào luồng Phó Bản ngay, **không OCR chat**. Chỉ
   OCR khi gặp Phó Bản có map id lạ (fallback giữ nguyên).
2. `_pool_click_goto_line`: **bỏ hẳn OCR** — vừa tự đăng lệnh nên dòng
   mới nhất (đáy khung 3 dòng) là dòng của mình → click thẳng dòng đáy,
   giống bước 5/12 của luồng Phó Bản (bấm thẳng 632,700). Nếu acc khác
   chen dòng đúng lúc → click lệch; `_pool_confirm_arrival` (đúng toạ độ,
   bấm lại ≤5 lần rồi chat lại) tự sửa.

Log mới: "🖱 Click dòng chat mới nhất (632, y) (bãi x,y)" — không còn
"OCR đọc [...] — không khớp → click dòng đáy".

## Chốt 28/11 (đợt 8) — Phụ dừng auto chậm 0.5 s → đổi 2 s

Ảnh chẩn đoán `pool_trade_menu_fail.png` (12:46:03, phụ Dummy-22, ngay sau
log "⏸ Dừng auto tại chỗ để giao dịch" lúc 12:45:37) vẫn hiện chữ
"TỰ ĐỘNG ĐÁNH..." dưới nhân vật → auto CHƯA tắt. Hệ quả: nhân vật còn
di chuyển/đánh nên menu chuột phải không thấy mục "Giao dịch" 3 lần →
"Giao xong 0 món".

Nguyên nhân: `_pool_stop_train` bấm "Đánh quái" (1078,119) rồi chỉ 0.5 s
sau bấm nút auto (901,115). Khi thanh auto chưa bung kịp (máy chạy 6 acc,
Phó Bản nhiều hiệu ứng), cú bấm thứ 2 rơi vào khoảng không (toạ độ
(901,115) chỉ có nút khi thanh auto đang mở) → auto không tắt.

Sửa: giãn cách 2.0 s trước và sau cú bấm thứ 2 — đúng như chuỗi đã kiểm
chứng live `POST_ARRIVAL_STEPS = ((1078,119,2.0), (901,115,2.0))`
(team/kernel.py). Thống kê log: 15 lượt "Dừng auto" có 6 lượt "Giao xong
0 món" (~40%).

Nếu sau 2 s vẫn còn "TỰ ĐỘNG ĐÁNH..." → cần bộ nhận trạng thái icon
"Đánh quái" (xin 1 ảnh HUD lúc auto ON và 1 ảnh lúc OFF) để lặp bấm đến
khi tắt, không đoán mù nữa.

## Chốt 28/11 (đợt 9) — Chat xong phải bấm qua tab "Đoàn"

Khung chat HUD có hàng tab "T.Bộ Gần Mật Đội TG Bang Phái LSV Đoàn
Riêng" (y≈606–626). Bấm link @GOTO chỉ chạy khi 3 dòng đang hiển thị là
**kênh Quân Đoàn** — dòng đáy mới là lệnh của mình. Ảnh live 13:02:24
(xem tab T.Bộ đỏ, dòng đáy là chat `[Thế giới]` spam) xác nhận: sau khi
gửi/đóng chat panel rơi về "T.Bộ" (toàn bộ kênh) và cú bấm link mù
(632,700) trúng dòng người khác → nhân vật không chạy.

Đo trên khung live 1280x720 (`debug_phase6_detect_PC_*.png`): nút tab
"Đoàn" khi bật là khối đỏ (R>140, G/B<95) tại (747–782, 606–626) — đúng
tâm (762,615); tab tắt thì hết đỏ. Hàng tab nền xám tối luma ≈ 58–72,
map sáng luma ≈ 150–220.

Sửa:
1. `team/kernel.py`: thêm `ROI_CHAT_DOAN_TAB_720`, `ROI_CHAT_TAB_BAR_720`,
   `CHAT_DOAN_TAB_RED_MIN=0.25`, `CHAT_TAB_BAR_LUMA_MAX=105`.
2. `team/p2_chat_goto.py` (dùng chung mọi luồng):
   - `chat_doan_tab_state()`: 1 khung chụp → (tab Đoàn đang bật, có hàng
     tab), tự quy đổi theo kích thước khung (1280x720 → khung native).
   - `select_chat_doan_tab()`: chưa bật → bấm (762,615), chờ 0.6 s, chụp
     lại kiểm tra; chưa đỏ bấm lại ≤3 lần. **Không thấy hàng tab thì
     không bấm** (tránh click rơi xuống map làm nhân vật đi bộ).
   - `execute_combined_chat_3_dots_and_dropdown` (P2): sau bước 10 bấm tab
     mù → kiểm tra lại bằng `select_chat_doan_tab`.
3. `team/p4_ban_do.py` — luồng **Phó Bản 12 bước** tự gõ chat, KHÔNG qua
   `_pool_chat_send` nên trước đây chẳng chọn tab: thêm bước 4b (sau đóng
   chat, trước click link tới cổng) và bước 11b (sau đóng chat, trước
   click link bãi train) gọi `select_chat_doan_tab` — **chỉ chạy khi
   `pool_mode=True`** (mode Dồn vàng khoá; xem đợt 10).
4. `bot/p_pool.py`: `_pool_chat_send` thay cú bấm tab mù cuối chuỗi bằng
   `_pool_select_doan_tab()` → gọi `TeamManager.select_chat_doan_tab`;
   `_pool_click_goto_line` kiểm tra lại tab ngay trước khi click dòng đáy.

Log mới: "📑 Bấm tab chat 'Đoàn' (lần N)" / "📑 Tab chat đang ở 'Đoàn'"
/ "📑 Không thấy hàng tab chat trên HUD — bỏ bấm tab 'Đoàn'" /
"⚠️ Không bật được tab chat 'Đoàn' — link có thể không chạy".

## Chốt 28/11 (đợt 10) — Phó Bản: chọn kênh Quân đoàn (CHỈ mode Dồn vàng)

**Phạm vi (chốt 28/11, theo yêu cầu):** mọi thay đổi chat/tab/link của
hai đợt 9–10 CHỈ áp dụng cho mode **Dồn vàng khoá**. Luồng P4 thường giữ
nguyên 12 bước gốc.

Cách cô lập: `_execute_phoban_flow(..., pool_mode=False)` — chỉ
`BotPool._pool_enter_phoban_and_farm` truyền `pool_mode=True`. Các bước
1b/4b/8b/11b (chọn kênh Quân đoàn, bật tab "Đoàn") nằm trong `if
pool_mode:`. Bước bấm tab đã bỏ khỏi `execute_combined_chat_3_dots_and_
dropdown` (P2 thường). Phần còn lại của đợt 9 nằm trong
`bot/p_pool.py` (đã là code riêng của Dồn vàng).

Quan sát live 13:15–13:19 (ảnh chụp cửa sổ trưởng blUEsKy):
- Popup chat mở, nút kênh **"Quân đoàn"** đỏ; 3 dòng HUD đáy đều là
  `[Quân đoàn] blUEsKy: [Mộ Dung (160, 26)]` → lệnh ĐÃ lên đúng kênh,
  tab "Đoàn" đã bật (đo đúng 747–782 × 606–626).
- Nhân vật đứng yên (131,26); mỗi lượt giao dịch lại gửi lại lệnh, 5 lần
  rescue click (632,700) không nhích → `GATE_NOT_REACHED`, lượt bị trả,
  phụ kế chờ 300 s.
- Nguyên nhân: HUD map = **"PHÓ BẢN - MỘ DUNG"** (đang Ở TRONG bản sao
  Phó Bản), còn link cổng `@GOTO_15_160_26` là map 15 **ngoài** — không
  thể đi tới bằng cách bấm link khi đang trong instance. Vì vậy click
  đúng toạ độ vẫn không chạy.

Việc "đang ở trong Phó Bản thì bỏ bước cổng, đi thẳng tới bãi/điểm
chờ" là quyết định nghiệp vụ — chờ chốt trước khi code.

## Chốt 28/11 (đợt 11) — Phụ phải TẮT AUTO THẬT trước khi Khóa (đọc icon HUD)

**Hiện tượng live 13:23–13:27:** lượt giao dịch treo tới khi bấm ■.
Ảnh `debug_phase6_detect_PC_B07EE.png` (phụ, 13:27:15): 9/9 món đã nạp
nhưng nút phải vẫn là **"Khóa"** (bên mình CHƯA khóa), nút giữa "Giao
dịch" xám → phụ chưa hề bấm Giao dịch. Ảnh trưởng cùng lúc
(`..._302E4.png`): "Đối phương chưa khóa", trưởng đã "Bỏ khóa" + "Giao
dịch" đỏ. Chụp lại 13:30: phụ vẫn hiện vành cam "Đánh quái" + spam
"TỰ ĐỘNG ĐÁNH..." → **auto vẫn BẬT** sau `_pool_stop_train`, nên nút
Khóa bị game reset ngay sau khi bấm.

Nguyên nhân gốc (xác nhận bằng ảnh anh gửi, 13:55): thanh auto mở ra
có **7 nút riêng**: Phó Bản, Nhiệm vụ, PK, **Đánh quái** (901,115 =
BẬT), Thiết lập, **Dừng** (1016,117, dấu X đỏ = TẮT), AUTO (1078,119 =
nút mở/đóng thanh). Code cũ bấm (901,115) cho CẢ bật lẫn tắt — nên
"Dừng" chưa bao giờ được bấm, auto vẫn chạy. Đo tâm nút Dừng từ ảnh
live: dấu X đỏ bbox 1005–1029 × 105–129 → tâm (1016,117).

**Bộ đọc trạng thái auto (chỉ mode Dồn vàng khoá), đo trên ảnh live:**
- ROI icon HUD phải `(1040, 90, 1120, 142)` hệ 720. Nút X của cửa sổ
  giao dịch (1096,124) không che vùng này.
- Auto BẬT = vành cam tròn; TẮT = icon nâu "AUTO" không vành.
- Đếm pixel HSV H∈[8,35], S≥140, V≥170: BẬT 142–588 px trải đủ 4 góc;
  TẮT 27–29 px và **0 góc ≥15 px** (lọc hiệu ứng lửa chỉ ở 1 góc).
- Kết luận BẬT khi tổng ≥90 px **và** ≥3/4 góc có ≥15 px. Đã kiểm
  trên 7 ảnh live: đúng 7/7.

**Sửa:**
1. `bot/p_pool.py`: `_pool_auto_state()` (đọc icon → True/False/None) và
   `_pool_set_auto(want_on)` = mở thanh auto (1078,119) → 2 s → bấm
   ĐÚNG nút: BẬT = "Đánh quái" (901,115), TẮT = "Dừng" (1016,117) → 2 s
   → đọc lại, thử ≤3 lượt (2 nút độc lập nên bấm lặp vô hại).
   Khi thanh auto đang mở, vùng icon HUD hiện nút menu (nâu) → đọc sai:
   `_pool_bar_open()` nhận dấu X đỏ tại (1000..1035, 100..135) — mở
   140 px đỏ, đóng 0–24 px, ngưỡng 60 — và đóng thanh trước khi đọc.
2. `_pool_stop_train` dùng `_pool_set_auto(False)`; 3 lượt vẫn chưa tắt
   → log ERROR + lưu `pool_trade_auto_stop_fail.png` và **bỏ lượt giao dịch**
   (train tiếp), không mở cửa sổ khi còn auto.
3. `_pool_resume_train` dùng `_pool_set_auto(True)` (vẫn bật "Nhặt vật
   phẩm" bằng `_enable_auto_pickup` trước). `_turn_on_auto` của luồng
   thường KHÔNG đổi.
4. `bot/p_pool_trade.py`: sau bấm Khóa, `_pt_wait_self_lock()` chờ 3 s
   đọc nút giữa "Giao dịch": đỏ ⇔ bên mình đã khóa (kiểm trên ảnh live
   22/11 + 28/11: khớp ~1.0 khi đã khóa, trượt khi chưa). Nếu vẫn xám =
   Khóa bị reset → lưu `pool_trade_lock_reset_fail.png`, tắt auto lần nữa rồi
   Khóa lại 1 lượt; vẫn xám thì bỏ lượt (đóng cửa sổ, FAIL). Cờ
   'LOCKED' chỉ set SAU khi xác nhận, trưởng không chờ nhầm.

Lưu ý: "đang ở trong Phó Bản thì bỏ bước cổng" của đợt 10 vẫn chờ chốt.

## Chốt 28/11 (đợt 12) — Không còn cú bấm mù vào thanh auto + Phó Bản cũng chat lại link

**Hiện tượng anh báo:** phụ sau khi giao dịch xong "di chuyển kì" (có cú
bấm mù rơi xuống bản đồ) và thao tác tắt train phải là: mở thanh auto →
bấm **Dừng** (không phải "Đánh quái").

**Đo lại trên 3 ảnh anh gửi (NhânVật132, 15:00:43 / 15:00:53 / 15:01:12):**
- Thanh auto mở có 6 nút; tâm nút **Dừng** (X đỏ) = **(1016..1017, 117)**
  — khớp `POOL_AUTO_STOP_720 = (1016,117)` đang dùng.
- Thanh mở: dấu X đỏ 140 px + dải nền vàng 283–334 px trong ROI
  `(845, 98, 1025, 140)`; thanh đóng: đỏ 0–24 px, vàng 0–24 px.
- Thanh tự đóng ~2–3 s sau cú bấm cuối (ảnh 3 + `pool_trade_card_fail.png`).
- Thanh mở che icon HUD → đọc ra nâu = **tưởng auto TẮT** dù đang bật;
  `_pool_set_auto` cũ đọc ngay sau cú bấm nên dễ sai.

**Sửa (chỉ mode Dồn vàng khoá):**
1. `_pool_bar_open(frame=None)` = X đỏ ≥60 px **hoặc** dải vàng ≥150 px;
   trả False khi `_pt_window_open(frame)` (cửa sổ giao dịch cũng có dải
   vàng 327 px — nếu không loại sẽ tưởng thanh auto mở).
2. `_pool_open_auto_bar()`: đóng/không mở khi cửa sổ giao dịch còn mở;
   bấm icon HUD (1078,119) rồi poll 0.25 s tối đa 3 s tới khi thanh mở;
   không mở được → WARNING, **không bấm nút bên trong** (hết cú bấm mù
   rơi xuống bản đồ).
3. `_pool_close_auto_bar()`: chờ thanh tự đóng tối đa 3 s, còn mở thì
   bấm icon HUD 1 lần rồi chờ tiếp; không đóng được → WARNING.
4. `_pool_auto_tap(want_on)`: chỉ bấm "Đánh quái" (901,115) / "Dừng"
   (1016,117) SAU khi `_pool_open_auto_bar()` xác nhận.
5. `_pool_set_auto()`: đóng thanh trước **mỗi** lần đọc icon HUD; đúng
   trạng thái → xong; sai → bấm 1 lượt, đóng thanh, đọc lại; ≤3 lượt.
6. `_enable_auto_pickup(verify_bar=True)`: mode Dồn vàng khoá mở thanh
   auto bằng `_pool_open_auto_bar()` thay vì bấm (1078,119) rồi chờ mù
   0.8 s rồi bấm (961,120). Mode thường giữ nguyên.
7. `_pool_turn_on_auto(cycle_no)`: `_turn_on_auto` của `session.py` rẽ
   nhánh khi `_pool_enabled()` → dùng chuỗi xác nhận ở trên; mode thường
   vẫn là toggle cũ (1078,119 → 0.5 s → 901,115).

**Phó Bản cũng chat lại link + đứng đúng chỗ (yêu cầu 1):**
- `_pool_sub_stand_on_spot` bỏ nhánh "bãi Phó Bản — giao dịch tại chỗ".
  Thứ tự lượt: chờ trưởng tới → **Dừng** auto → chat lại `@GOTO` đã lưu
  → click đúng dòng chat đáy → đứng yên đúng toạ độ → mở giao dịch.
- Bãi Phó Bản dùng `POOL_PHOBAN_ARRIVE_TOL = 2` px (HUD trong instance
  lệch 1 đơn vị: lưu 67,75 — ảnh live 15:08 hiện 68,75) và chờ tối đa
  `POOL_PHOBAN_ARRIVE_WAIT_S = 45 s`/lượt, tối đa 2 lượt chat+click;
  vẫn không xác nhận được thì mở giao dịch tại chỗ để không treo trưởng.
- Bãi thường giữ nguyên sai số 0 px như chốt đợt trước.

**Kiểm chứng read-only trên NhânVật132 (hwnd 0x807C6, 15:08:35):**
thanh auto đóng (đỏ 0, vàng 0), icon HUD nâu (27 px, 0/4 góc) = auto TẮT,
cửa sổ giao dịch đóng (score 0.11); chat hiện `[Phó Bản-Mộ Dung (68, 75)]`
— khớp dữ liệu `@GOTO_1500_67_75` đã lưu.

## Chốt 28/11 (đợt 13) — Nạp đồ ~1 s/món + checkbox Trị liệu tổng + tab "Setting ban đầu"

### 1) Nạp đồ nhanh (`p_pool_trade.py::_pt_fill_items`)
- Bỏ chờ cứng `_FILL_OPEN_WAIT_S = 1.0 s` sau click ô đầu; dò "Đặt lên"
  NGAY, nhịp `_FILL_POLL_S = 0.15 s` trong tối đa `_DAT_LEN_WAIT_S = 2.0 s`.
- Thấy nút thì đọc lại 1–2 nhịp `_FILL_STABLE_S = 0.10 s` tới khi tâm
  lệch ≤ `_FILL_STABLE_PX = 3 px` (nút còn trượt thì không bấm — tránh
  cú bấm mù rơi ra ngoài nút) rồi mới bấm.
- `_FILL_STEP_S = 0.35 s`, `_FILL_RETRY_SETTLE_S = 0.35 s` (trước 1.0/0.8).
- Giữ `_FILL_MISS_RETRIES = 3` và mốc 2.0 s — cơ chế tự sửa khi game nuốt
  click ô đầu vẫn nguyên.
- Thêm log `⏱ Nạp đồ: N món / X s (Y s/món)` mỗi lượt để đo thực tế.
- Mô phỏng offline (nút hiện sau 0.25 s): 0.75 s/món → thực tế ước
  1.0–1.2 s/món (cũ ~2.4 s/món đo từ log 28/11).

### 2) Checkbox tổng "Trị liệu" trên header bảng
- `chk_heal_all` là con của `horizontalHeader()`, neo góc trái cột
  `COL_HEAL` (`_place_heal_header_cb`, cập nhật theo `sectionResized` /
  `geometriesChanged`); tiêu đề "Trị liệu" dồn phải, cột rộng thêm 18 px.
- Tích = bật Trị liệu cho TẤT CẢ acc; bỏ tích = tắt hết. Mỗi dòng vẫn đi
  qua `_on_healing_changed` nên đẩy cờ sống xuống bot ngay.
- `_sync_heal_all`: checkbox tổng CHỈ tự tích khi mọi acc đều tích
  (9/10 tích → để trống); tắt khi bảng không có acc hoặc đang có bot
  chạy (`_refresh_config_lock` khóa cùng lúc với tick từng dòng).

### 3) Tab "⚙ Setting ban đầu"
- Nhóm "🔢 Nhấn ngầm nút số 1": ô **🎮 Màn hình** (combo chọn màn hình) +
  checkbox **"Nhấn ngầm số 1"** + ô khoảng cách (0.5–3600 s, mặc định
  5.0 s). Tick gắn THEO TỪNG màn hình: màn hình đã tích nhớ riêng và hiện
  tích lại khi chọn lại; màn hình chưa setting thì ô tick trống. Mỗi nhịp
  PostMessage click NGẦM **ô kỹ năng số 1** trên thanh phím tắt góc phải
  (ngay dưới nút AUTO) tại `(1152, 198)` hệ 720
  (`click_mode="background"`, `allow_screen_fallback=False`) trên MỌI màn
  hình đã tích, kể cả khi không phải tab đang xem — không chiếm chuột,
  không cần focus. Timer chạy khi có ≥1 màn hình tích; bỏ tích màn hình
  cuối → dừng. Acc đóng khỏi bảng → tự loại khỏi danh sách (Quét lại).
- Nhãn màn hình trong combo + popup đồng bộ = `_auto_one_tag`:
  `"Main — blUEsK (0x30DA4)"` / `"Sub2 — NhânVật131 (0x807C6)"`
  (slot theo thứ tự bảng + tên nhân vật, chưa quét được thì lấy tên đăng
  nhập trong tiêu đề, cuối cùng mới tới hwnd). Khi quét ra tên nhân vật
  (`_on_char_name_scanned` / `_on_char_info`) → cập nhật lại text item
  đang có. Dòng trạng thái dùng bản ngắn `_auto_one_short` (bỏ `(0x…)`).
- "🔗 Thiết lập đồng bộ…" mở popup giống "Cấu hình Dồn vàng khoá" nhưng
  cột thứ 2 là **"Người điều khiển"** (radio, bắt buộc đúng 1 và phải
  nằm trong nhóm tick "Tham gia"). Lưu → áp dụng ngay vào cùng danh sách
  tick của ô Màn hình; nếu bỏ chọn màn hình đang là Người điều khiển thì
  controller được xoá (invariant: controller ∈ nhóm tick).
- Mất hết màn hình trong bảng → timer tự dừng + tự bỏ tích + WARNING.
- Vị trí click (chốt 28/11 tối, theo ảnh người dùng khoanh đỏ): ô 1 khung
  `1128–1172 × 173–221`, tâm `(1152,198)` — kiểm chứng trên 2 frame thật
  (`trade_test/20261124_151342/r1_01_S.png` lúc thường và `r1_05_L.png`
  lúc mở Giao dịch). Nay cú bấm rơi ĐÚNG ô kỹ năng, không còn rơi xuống
  bản đồ như toạ độ cũ `(995,688)`.
- RỦI RO còn lại: mép phải panel Giao dịch đo được ≈ x1112, ô 1 bắt đầu
  ≈ x1128 → cách ~16 px. Nếu panel đổi kích thước/che lên ô 1 thì cú bấm
  rơi vào panel; khi đó mới cần guard "không bấm khi cửa sổ GD mở".
  Ngoài ra bấm ô 1 lúc GD đang mở chỉ dùng vật phẩm/kỹ năng ô 1 — vô hại.

## Chốt 28/11 (đợt 14) — Tới nơi ở map NGOÀI thành = đứng đúng map

Vấn đề đo từ log live 16:22 (Dummy-4, trưởng đi bãi phụ):
`@GOTO_48_103_115` (Trường Bạch Sơn), HUD đứng yên (108,115) — lệch 5 px.
Luật cũ đòi khớp toạ độ tuyệt đối (`POOL_ARRIVE_TOL = 0`) → bấm lại link
5 lần (1/5…5/5), đăng lại @GOTO, mất ~2 phút; phụ chờ quá 300 s → bỏ lượt.

Luật mới (`p_pool.py::_pool_wait_exact_arrival` + `_pool_arrival_same_map`):
- Đích là map NGOÀI thành (`is_city_map_id(map_id) == False`) VÀ HUD
  (`name_source == 'hud'`) đang đúng map đích (map id suy từ `map_norm`
  bằng `live_map_id_for_name`, fallback `resolve_map_id`) VÀ nhân vật đã
  chạy khỏi chỗ bấm link (>2 px so với mẫu đầu) VÀ đứng yên 2 lần
  (`POOL_ARRIVE_STUCK`) → chốt ARRIVED, log
  "đứng yên trên ĐÚNG map đích … lệch toạ độ … do OCR/auto-walk, tính là tới nơi".
- Đích TRONG thành (Đại Lý map 2, Lạc Dương, Tô Châu…) giữ nguyên: phải
  đúng toạ độ; sai thì bấm lại link tối đa 5 lần rồi RETRY.
- Chưa chạy khỏi chỗ bấm (click link hụt) → không nới, vẫn bấm lại link
  (tránh nhận nhầm "đứng yên tại chỗ xuất phát" là tới nơi).
- Tên map không đọc được / khớp mờ (vd 'KMOODUNG', 'PHOBAMMONUNE') → không
  nới; Phó Bản (1000/1500) đi đường 12 bước riêng, không bị ảnh hưởng.
- RỦI RO: nới theo map nên nếu nhân vật bị kẹt giữa map đích (đứng yên
  nhưng còn xa điểm hẹn) vẫn bị coi là tới — giao dịch có thể hụt, chỉ mất
  lượt chứ không bấm mù thêm.

## Chốt 28/11 (đợt 15) — Phụ đứng sẵn ở bãi vẫn được chốt tới nơi

Vấn đề đo từ log live 16:53–16:54 (phụ PC_807C6, cùng bãi
`@GOTO_48_103_115`):
- `16:53:28` trưởng chốt ARRIVED theo luật đợt 14 tại `(108,115)`.
- `16:53:32…16:54:34` **phụ** chat lại @GOTO → click dòng chat → HUD vẫn
  `(108,115)` → lặp "lệch đích (103,115) — bấm lại dòng chat 1/5…5/5",
  auto cả hai bên đã tắt, phải bấm ■ dừng nhóm.

Nguyên nhân: luật đợt 14 đòi `moved` (đã chạy khỏi chỗ bấm link). Phụ đã
đứng sẵn ở chính bãi của mình nên click link không làm nó nhích (auto-walk
bỏ qua khoảng cách 5 px) → `moved` mãi False → luật nới không chạy, rơi về
đòi toạ độ tuyệt đối và không bao giờ khớp (HUD/OCR đọc 108, đích lưu 103).

Luật mới (`_pool_wait_exact_arrival`):
- Đích map NGOÀI thành (không Phó Bản, id < 1000) + HUD đúng map đích +
  đứng yên 2 lần + **(`moved` HOẶC lệch ≤ `COORD_TOLERANCE` = 10 px mỗi
  trục)** → ARRIVED. Log ghi rõ "đã chạy tới" hay "đã ở sát đích".
- Ca 16:53: lệch 5 px → chốt ngay ở mẫu stuck thứ 2 (~4 s thay vì ~70 s).
- Đích trong thành, Phó Bản (tol 2) giữ nguyên. Bấm link hụt mà đứng xa
  >10 px vẫn bấm lại như cũ (không nhận bừa điểm xuất phát).
- Log hợp lệ đổi thành "… — 3 lần đọc liên tiếp" (trước là "3 lần", dễ
  tưởng ngưỡng là 3 trong khi `POOL_ARRIVE_STUCK = 2`).

## Chốt 28/11 (đợt 16) — Chiều TẮT auto phải đọc 2 lần mới tin

Vấn đề đo từ log live 17:03–17:05 (phụ PC_90B22, bãi
`@GOTO_48_105_112`, ảnh `screenshots/pool_trade_card_fail.png`):
- `17:04:29` phụ log `⏸ Dừng auto tại chỗ để giao dịch` nhưng **không có**
  dòng `🎛 Auto → tắt` (lượt thành công 16:04 có đủ dòng này).
- `17:04:30…17:04:51` phụ vẫn chat lại @GOTO + click link (đúng thiết kế),
  HUD nhảy `(105,112) → (110,120)` — nhân vật còn đánh nhau nên bị đẩy.
- `17:04:58/17:05:11/17:05:24` `✖ Không thấy thẻ mục tiêu (đã chọn trưởng?)`
  → lỗi 3 lượt, bỏ trip. Ảnh chụp 17:05:24 còn **vành cam BẬT** ở icon
  (1080,113) + chữ "TỰ ĐỘNG ĐÁNH..." → auto chưa hề tắt.

Nguyên nhân: `_pool_set_auto(False)` trước đây đọc icon **1 lần**; đọc ra
"nâu" là `return True` và bỏ luôn nút "Dừng". Lượt 17:04 rơi đúng lần đọc
sai (icon nháy/mất vành lúc trúng đòn) nên cả lượt giao dịch chạy trong
trạng thái auto BẬT → camera xoay, thẻ mục tiêu của trưởng không vào khung,
nút Khóa cũng dễ bị reset.

Sửa:
- `_pool_set_auto` (`bot/p_pool.py`): chiều TẮT đọc lại sau
  `POOL_AUTO_OFF_CONFIRM_S = 0.6 s`; chỉ khi **cả 2 lần đều "nâu"** mới bỏ
  qua nút "Dừng". Lần 2 ra BẬT hoặc không đọc được → đi đúng đường cũ (mở
  thanh đã xác nhận → "Dừng" (1016,117) → đọc lại, tối đa 3 lượt).
  Chiều BẬT giữ nguyên (đọc 1 lần BẬT là trả ngay).
- `_pt_sub_round` (`bot/p_pool_trade.py`): trước khi mời trưởng, đọc lại
  icon; còn BẬT → tắt lại + log `⚠️ Auto vẫn đang đánh trước khi mở giao
  dịch — tắt lại`; không tắt được → `FAIL` vòng đó. Chặn trường hợp auto
  bật lại giữa lượt (hồi sinh, game tự bật).
- Cơ chế tắt auto này thuộc **phụ** (phụ mới train); trưởng không bao giờ
  bật auto nên `_pt_leader_round` không có bước này.
- Kiểm: harness offscreen 5 ca (tắt+tắt → không bấm; tắt+BẬT → bấm Dừng;
  tắt+None → bấm Dừng; bật → bấm ngay không chờ; vẫn BẬT sau 3 lượt →
  False) đều đạt; `compileall` sạch.

## Chốt 28/11 (đợt 17) — REVERT về mô hình ĐIỂM CHỜ (2 mode)

Mô hình "trưởng đi tới bãi từng phụ rồi giao dịch tại chỗ" (đợt 12–16) bị
user bác: trưởng phải chạy nhiều chặng, dễ lỡ nhịp và khó kiểm soát. Quay
lại đúng spec 2026-11-22/25: **trưởng ở nhà (Đại Lý), phụ mang đồ về.**

### Luồng chuẩn (cả 2 mode)

1. Trưởng đứng **điểm chờ** `pool_wait_cmd` (mặc định
   `@GOTO_2_240_217`, lựa chọn 2 `@GOTO_2_207_230`) → bật cờ
   `pool_leader_ready`.
2. Phụ hết chu kì (hoặc 💰): xin gate `acquire_pool_trip` (FIFO) → **chờ
   cờ sẵn sàng, vẫn cày** → tắt auto có xác nhận → P3 về Đại Lý → chat
   `@GOTO` điểm chờ + click dòng chat → đứng đúng điểm (±`COORD_TOLERANCE`).
3. Trưởng `_pt_leader_round()` nhận đủ lượt → phụ đặt
   `state='AT_FARM'` → phụ trị liệu (theo ô Trị liệu) → chat `@GOTO`
   `train_spot` → về bãi → ghi `_count_anchor_at` (chu kì mới tính từ lúc
   về bãi).
4. Trưởng hạ `pool_leader_ready` **ngay khi rời điểm chờ** → xin lượt bán
   P4 (`_acquire_turn`, `sell_only=True`) tại `@GOTO_2_218_199` → về lại
   điểm chờ → bật cờ → phụ kế.
5. Gate `release_pool_trip` ở `finally` cả 2 phía (phụ: hết trip; trưởng:
   hết lượt phục vụ) → không kẹt chờ vô hạn.

### Mode 1 — trưởng KHÔNG train (`pool_train_with_leader = False`)

- `_run_leader_wait_mode`: P1 → `_pool_leader_take_post` → vòng nhận vô
  hạn `_run_pool_leader_receive` (p_pool_trade). Mỗi lượt:
  `_pool_leader_serve(owner)` = chờ `AT_FARM` → hạ cờ → bán → về điểm chờ.
- Không bật quét P5/P6 khi đứng điểm chờ; hồi sinh P6 thì trị liệu tại
  chỗ rồi về lại điểm chờ (không có bãi).
- Lượt trước lỗi giữa đường (cờ đã hạ) → vòng nhận tự
  `_pool_leader_take_post()` lại thay vì chờ cờ mãi.

### Mode 2 — trưởng CÙNG train (`pool_train_with_leader = True`)

- `_run_leader_train_mode`: P1 → P2 → auto → countdown (ghi mốc
  `set_pool_round(total, t0)` khi mở chu kì mới) → hết chu kì P3 + bán lô
  của mình (`sell_only`) → `_run_pool_leader_cycle_serve` (nhận các phụ
  đã xếp lượt, đủ `pool_subs_total` hoặc im lặng `POOL_ROUND_IDLE_S=300 s`)
  → `_pool_return_to_farm` → chu kì mới (T0 mới).
- Phụ neo nhịp theo T0: `_pool_round_plan` chờ tối đa
  `POOL_ROUND_WAIT_S=30 s` cho trưởng ghi mốc; bắt đầu đếm tại
  `t0 + POOL_SUB_STAGGER_S(3 s) × (index+1)` (index = thứ tự tab phụ,
  0-based) và cày `total` giây của trưởng. Mỗi mốc T0 chỉ dùng 1 chu kì
  (`_pool_round_used_t0`); sau trip, chu kì mới tính từ lúc về bãi.
  Không có mốc / mốc quá hạn → đếm chu kì riêng (không chặn cày).
- Trưởng Play mới → `clear_pool_round()` (mốc cũ không còn đúng).

### Cấu hình UI (⚙ Cấu hình nhóm)

- `pool_train_with_leader` (checkbox "Nhóm trưởng cùng train"),
  `pool_wait_cmd` (combo 2 điểm chờ), `pool_index` (0-based thứ tự phụ),
  `pool_subs_total` (số phụ) → `_build_config`.
- Điểm chờ: combo **editable** — chọn preset hoặc user tự gõ
  `@GOTO_2_x_y`; `normalize_wait_cmd` bắt buộc map id **2 = Đại Lý**
  (`MAP_GOTO_DB`), sai định dạng/khác thành → nút 💾 Lưu bị khoá + báo
  lỗi; bot cũng tự fallback `@GOTO_2_240_217` nếu config lọt giá trị sai.
- Phụ: `goto_command` = `pool_wait_cmd` (P2 chỉ chat, không di chuyển);
  trưởng: `goto_command = @GOTO_2_218_199` như acc thường.
- Tooltip dòng nhóm hiện mode + điểm chờ. Cấu hình khoá khi có acc chạy.

### Code chạm

- `bot/p_pool.py`: `POOL_WAIT_CMDS/_CMD_DEFAULT`, `_pool_wait_cmd`,
  `_pool_goto_wait_point`, `_pool_leader_take_post`,  `_pool_leader_serve`
  (nhận → bán có `_acquire_turn` → về điểm chờ), `_pool_wait_leader_ready`,
  `_pool_wait_leader_at_point`, `_pool_back_to_farm_after_trip`,
  `_run_pool_sub_trip`, `_run_leader_wait_mode`, `_run_leader_train_mode`,
  `_run_pool_leader_cycle_serve`.
- `bot/p_pool_trade.py`: `_run_pool_leader_receive` (điểm chờ + tự lấy lại
  điểm khi cờ tắt).
- `bot/countdown.py`: `_pool_round_plan`, `_countdown(total_override)`,
  trưởng mode 2 ghi `set_pool_round`.
- `bot/session.py`: dispatch 2 mode, bỏ `_pool_auto_kept`/`_pool_in_phoban`,
  `clear_pool_round` khi trưởng Play mới.
- `ui/handlers/{build,bot_control}.py`: 2 field cấu hình mới + hint.
- ĐÃ XOÁ: `_pool_travel_to_sub`, `_pool_sub_wait_leader_arrival`,
  `_pool_sub_wait_leader_selling`, `_pool_sub_stand_on_spot`,
  `_pool_resume_train`, `POOL_LEADER_TRAVEL_WAIT_S`.

### Kiểm

- `compileall tlapp` sạch; harness offscreen đợt 17 (17 ca): mode 1/2,
  mốc chung đúng offset +6 s, dùng lại mốc → chu kì riêng, mốc quá hạn,
  override không ghi đè mốc, trưởng mode 2 ghi mốc, mode 1 không ghi —
  tất cả đạt. Harness auto-off (5 ca) vẫn đạt.
- Cần user khởi động lại tool (không tự restart) rồi chạy live để xác
  nhận 2 mode.

## Chốt 2026-11-28 23:5x (đợt 14) — nạp < 9 ô là hết đồ + chờ cửa sổ hiện xong + đồng bộ setting

### 1) Nạp dưới 9 ô = hết đồ → ngưng lượt NGAY (quay lại luật 24/11)

Code: `tlapp/bot/p_pool_trade.py::_pt_sub_trade_all`.

Bằng chứng live 23:27 (trưởng Dummy-797 / phụ Dummy-799): trưởng đầy túi →
phụ giao "thành công" 8/9 món nhưng đồ bị **trả lại túi phụ** → vòng sau
nạp đúng 8 món nữa, lặp vô hạn (~30 s/vòng): trưởng không bán, phụ không
về bãi. Đếm cả log: 237 lượt `Nạp 9/9` bình thường, 9 lượt `Nạp 8/9` lặp.

Luật chốt: vòng `OK` có `placed < _FILL_MAX (9)` = tab Trang bị hết đồ →
cộng món đã giao, log `✅ Xong lượt giao dịch: … vòng cuối chỉ nạp N/9 món
(hết đồ)` và trả tổng. Phụ: trị liệu → `state=AT_FARM` → về bãi; trưởng
thấy `AT_FARM` → đi Bỏ Lương bán (`sell_only`) → về điểm chờ.

Bỏ hẳn luật 28/11 chiều ("nạp thiếu 9 ô có thể do dò sót → chờ vòng EMPTY
mới kết thúc") — chính nó gây lặp vô hạn khi trưởng đầy túi. Đánh đổi:
nếu thiếu ô do dò sót "Đặt lên" thì đồ còn lại nằm ở phụ, lượt sau giao
tiếp (ảnh `pool_trade_fill_fail.png` 23:22).

### 2) Chờ cửa sổ giao dịch hiện xong 2 s trước khi bấm (phụ)

Code: `p_pool_trade.py::_pt_sub_round` + `_WINDOW_SETTLE_S = 2.0`.

Bằng chứng 23:27:47 (1 s sau khi trưởng bấm Xác nhận): `_pt_window_open`
khớp mẫu khi cửa sổ **còn trượt vào** → cú bấm tab Trang bị (796,152)
xuyên qua cửa sổ xuống map → nhân vật chạy từ (194,229) tới (218,267),
cửa sổ tự đóng giữa lúc nạp (2/9 món), vòng sau mất thẻ trưởng
(`pool_trade_card_fail.png`).

Nay: sau khi thấy cửa sổ → chờ `_WINDOW_SETTLE_S` (2 s, trong khoảng user
yêu cầu 1–3 s) → kiểm tra cửa sổ còn mở (không thì đóng sạch + `FAIL` để
thử lại vòng) → mới bấm tab Trang bị / ô đầu tiên.

### 3) UI: checkbox "Đồng bộ setting màn hình con theo màn hình chính"

Code: `ui/handlers/{build,initial,bot_control,table}.py`.

- Checkbox mới `chk_sync_cfg` trong nhóm **🔗 Đồng bộ màn hình con**
  (tab "Setting ban đầu").
- Tick → mọi acc con đang có trong bảng nhận **Trị liệu / Chu kì / Tổ đội**
  của màn hình chính (`main_hwnd` — tab đang hiển thị).
- Đang tick mà đổi setting ở màn hình chính → acc con đổi theo ngay; đổi ở
  acc con thì không lan ngược. Quét lại cửa sổ → tự áp lại.
- Khoá checkbox khi có acc đang chạy (giống ⚙ Cấu hình nhóm).

### Kiểm

- `py_compile` sạch 5 file; harness `test_sub_trade_full.py` 6 ca đạt
  (8→dừng, 9+EMPTY, 9+8→dừng, 9+9+EMPTY, 7→dừng, FAIL×3);
  `test_skip_panel_round.py` 2 ca đạt; `test_sync_cfg.py` 5 ca đạt.
- Cần user **khởi động lại tool** (không tự restart) rồi chạy live.

## Case "trưởng đầy túi → game hủy giao dịch" (quan sát live 29/11 14:27)

**Hiện tượng (ảnh chụp cửa sổ phụ 14:27:08):**

- Cửa sổ giao dịch báo `Người chơi: o0NVT0o đã khóa` + `Vui lòng đợi đối
  phương phản hồi` + **`Túi đồ của người chơi o0NVT0o không đủ chỗ trống`**
  (o0NVT0o = trưởng).
- Băng đỏ: **`GIAO DỊCH TỰ ĐỘNG HỦY VÌ DỮ LIỆU GIAO DỊCH KHÔNG ĐỒNG BỘ`**
  + `Điều khiển: Chưa khóa`.

**Vì sao xảy ra:** trưởng chỉ bán ở cuối chuyến phụ. Chuyến này phụ 0x10432
giao 9 món/lượt liên tục; trưởng nhận OK ~9 lượt (81 món) từ lần bán cuối
14:16:40 → túi trưởng đầy → game hủy giao dịch và tự đóng cửa sổ.

**Lỗi tool:** `_pt_do_trade` coi "cửa sổ đóng = thành công", nên hủy giao
dịch bị đọc nhầm thành `✔ Giao dịch xong 9 món` (log 14:27:09/14:27:11) →
phụ giữ nguyên đồ, lặp 9 món vô hạn, trưởng không bao giờ tới bước bán
(kẹt vĩnh viễn). Cuối chuyến phụ log "117 món đã dồn" là số đếm ảo.

**Chốt hướng (user 29/11):** trưởng **chỉ bán khi game hiện thông báo
"Không đủ ô trống" / "GIAO DỊCH TỰ ĐỘNG HỦY…"** (không bán định kỳ K lượt,
không bán mỗi lượt). Triển khai **log-only 1 chuyến trước**.

**Đã code (giai đoạn 1 — log-only):** `p_pool_trade.py`

- `_CANCEL_BANNER_ROI = (450, 90, 835, 112)` hệ 720; pixel đỏ tươi
  `r≥150, g≤95, b≤95`; cần `≥120 px` và trải ngang `≥250 px`.
- `_pt_trade_cancel_banner(frame)` + hook trong `_pt_do_trade`: khi thấy →
  log `🧯 Game báo HỦY giao dịch tự động … — log-only` + dump
  `pool_trade_cancel_fail.png` (mỗi lượt 1 lần). **Chưa đổi kết quả trả về.**
- Đo trên ảnh live: băng đỏ 2333 px / trải 377 → nhận; ảnh thường khác
  (fill_fail 828/133, lock_reset 670/117) → không nhận.

**Giai đoạn 2 (chờ log-only xác nhận):** hủy lượt đó là FAIL → trưởng đi
bán ngay lô đang giữ → về điểm chờ; phụ chờ cờ `leader_selling` rồi gửi
lại lượt (không tính vào 3 lần fail).

**Quan sát thêm 14:31 (cần theo dõi):** sau khi chuyến kết thúc, P4 sell
của trưởng báo `lưới rỗng 2/2 sau 6 lần click` + `💰 +0 vàng` dù túi vừa
bị game báo đầy → nghi P4 sell đọc nhầm view (họ P4 Mua-tab freeze).

## Phụ tới điểm chờ: bỏ bước chat lại @GOTO (chốt 29/11)

**Hiện tượng (log live 29/11 14:21–14:22, phụ PC_1042A):** P3 chạy xong
chân P4-Short, phụ đã đứng yên tại `(240,217)` — đúng toạ độ điểm chờ
(`✔ P3 hoàn tất (SUCCESS)` lúc 14:22:14). Nhưng luồng vẫn gọi
`_pool_goto_wait_point` → chat lại `@GOTO_2_240_217`, click dòng chat
(14:22:21) rồi chờ xác nhận tới nơi lần nữa (14:22:33) mới bắt đầu giao
dịch — tốn thêm ~19 s mỗi lượt mà nhân vật không di chuyển.

**Lý do code cũ:** `_run_pool_sub_trip` gọi `_pool_goto_wait_point` vô
điều kiện sau P3 (thời điểm P3 chưa có chân P4-Short là bắt buộc).

**Chốt mới (user 29/11):** mode này chỉ cần tới nơi = đứng yên 2 lần đọc
liên tiếp + đúng toạ độ là qua bước giao dịch.

- Thêm `_pool_stand_at_wait_point` (p_pool.py:563): đọc HUD tối đa 8 s,
  đúng `@GOTO` điểm chờ, **chỉ cho lệch 1 px** (user chốt 29/11: sai số
  10 px quá lớn) ở 2 lần đọc liên tiếp → `True`.
- `_run_pool_sub_trip` (p_pool.py:1464): P3 xong → nếu đã đứng sẵn điểm
  chờ thì vào `_pool_wait_leader_at_point` → giao dịch luôn; chỉ khi chưa
  đúng vị trí mới rơi về `_pool_goto_wait_point` (chat lại như cũ — nhánh
  dự phòng, vd P4-Short bị trượt link hoặc dòng chat mới nhất không phải
  điểm chờ).

**Lưu ý an toàn:** P4-Short bấm dòng chat đáy HUD (điểm cố định 638,695)
— nếu dòng mới nhất là lệnh khác (vd trưởng vừa chat chỗ bán
`@GOTO_2_218_199`) thì phụ chạy lệch; bước kiểm tra toạ độ sẽ trượt và
nhánh chat lại tự sửa. Trưởng giữ nguyên: sau bán vẫn phải chat về điểm
chờ vì đang đứng ở NPC Bỏ Lương.

## Bug 29/11 14:45 — mọi phụ mất lượt vì `_pool_close_auto_bar` báo lỗi oan

**Hiện tượng:** sau khi thêm bước kiểm tra nhặt đồ vào mỗi lần bật auto,
cả 5 phụ lần lượt `⚠️ Thanh auto không đóng lại được` → `⛔ Không tắt được
auto sau 3 lượt — bỏ lượt giao dịch` → trưởng bán chay `+0 vàng`.

**Chứng cứ:** ảnh chẩn đoán `screenshots/pool_trade_auto_stop_fail.png`
chụp đúng lúc báo lỗi (14:45:36, PC_1042C) cho thấy **thanh auto đã đóng**
— cú bấm cuối trong `_pool_close_auto_bar` đóng được thanh nhưng hàm return
`False` ngay, không đọc lại.

**Sửa (p_pool.py `_pool_close_auto_bar`):** sau cú bấm cuối vẫn chờ đọc
lại tới `POOL_AUTO_BAR_WAIT_S`; chỉ báo lỗi khi vẫn thấy thanh mở.

**Sửa kèm (session.py `_enable_auto_pickup`):** mở "Thiết lập auto" bằng
poll 0.3 s × 2.5 s (thay vì đọc 1 lần sau 1 s), trượt thì bấm lại "Thiết
lập" 1 lần khi thanh auto còn mở; nếu vẫn thất bại thì đóng thanh auto còn
sót để mode thường không bấm icon HUD đóng oan nó.

## Giai đoạn 2 — hủy giao dịch = dừng lượt (chốt 29/11, sau live 14:49)

Live 14:49 xác nhận băng đỏ thật: ảnh `pool_trade_cancel_fail.png` của
trưởng hiện đủ 4 dòng — "Người chơi: o0NVT0o đã khóa", "Túi đồ của người
chơi o0NVT0o không đủ chỗ trống", "GIAO DỊCH TỰ ĐỘNG HỦY VÌ DỮ LIỆU GIAO
DỊCH KHÔNG ĐỒNG BỘ". Trước khi sửa, phụ vẫn log "✔ Giao dịch xong 9 món" và
mở vòng mới → lặp vô hạn (vòng 1..4 bị hủy liên tiếp trong 14:49–14:50).

**Code (p_pool_trade.py):**
- `_pt_do_trade` thấy băng đỏ → đặt cờ `_pt_cancel_seen`, chụp ảnh, **dừng
  ngay**: không bấm Giao dịch thêm lần nào, đóng cửa sổ, return False
  (user chốt 29/11: hiện băng đỏ là dừng liền, không chờ cửa sổ tự đóng).
- `_pt_sub_round` kiểm cờ TRƯỚC kết quả → trả `('CANCEL', placed)` —
  `placed` món KHÔNG sang trưởng.
- `_pt_sub_trade_all` gặp `CANCEL` → dừng lượt, không cộng món, không mở
  vòng mới; phụ set AT_FARM → trưởng bán → chu kì sau phụ gửi lại.
- Trưởng: `_pt_leader_round` thấy cờ → log "kết thúc lượt nhận" + return
  False thay vì log "Nhận xong".

**Vẫn mở:** P4 sell của trưởng đọc `lưới rỗng 2/2 sau 6 lần click` rồi
`+0 vàng` dù game báo túi trưởng đầy (lặp lại 14:46, 14:47) → kiểm tra túi
trưởng đầy đồ gì (trang bị hay vật phẩm khác) trước khi chọn cách xử lý.

## "Không mở được Thiết lập auto" — nguyên nhân & gia cố (29/11)

Log live 29/11 (trưởng): 14:45:38, 14:46:35, 14:46:42, 14:48:11 đều báo
`⚠️ Không mở được Thiết lập auto — bỏ qua nhặt vật phẩm` chỉ ~1 s sau câu
"Kiểm tra nhặt vật phẩm". Truy code bản đang chạy có 3 điểm chưa ổn:

1. **Đọc hộp thoại 1 lần sau 1 s** — 6 acc bật auto cùng lúc, hộp thoại còn
   trượt mở → đọc trượt (pixel (640,300) chưa beige). Đã đổi sang poll
   0,3 s × 2,5 s.
2. **Bấm "Thiết lập" khi thanh auto còn đang bung** → trượt nút (thanh đã
   qua phép dò dải vàng nhưng nút còn dịch). Nay trượt thì bấm lại.
3. **Retry cũ chỉ chạy khi thanh auto CÒN mở** — game tự đóng thanh sau
   ~2–3 s không bấm, nên đúng lúc cần retry thì thanh đã đóng → `break`
   luôn. Nay mỗi lượt retry gọi `_pool_open_auto_bar()` (mở lại thanh có
   xác nhận) rồi mới bấm Thiết lập.

Code: `_open_auto_settings()` trong `tlapp/bot/session.py` (dùng chung cho
cả mode thường và Dồn vàng khoá — bỏ tham số `verify_bar`). Nhánh thường
trước đây bấm icon HUD mù có thể ĐÓNG thanh đang mở; nay cũng đi qua
`_pool_open_auto_bar()` nên không toggle mù.

**Điểm chưa chắc (cần ảnh khi lỗi):** toạ độ (961,120) và phép dò
(640,300) đo 24/11; nếu lỗi tái diễn, hàm sẽ chụp
`debug_auto_settings_fail.png` — ảnh cho biết hộp thoại có mở mà dò nhầm
(pixel/ROI sai) hay thanh auto không mở (toạ độ nút/thanh sai, hoặc popup
"Đồng bộ PC" chen lên). Chưa đổi toạ độ nào khi chưa có ảnh chứng minh.

## Toast "Vị trí này không thể đến được!" = ĐÃ TỚI ĐÍCH (chốt 29/11)

**Hiện tượng (ảnh live 15:03, phụ NhânVật131):** nhân vật đứng đúng
(240,217) — đúng @GOTO điểm chờ — nhưng tool vẫn chat lại @GOTO 3 lần, game
hiện toast cyan **"Vị trí này không thể đến được!"**, không giao dịch, rồi
cuối cùng bỏ lượt. User chốt: game chỉ báo câu này khi bấm link tới **đúng
chỗ nhân vật đang đứng** → tức là đã tới nơi, chat/bấm lại vô nghĩa.

**Nguyên nhân code:** hai chỗ đòi "2 lần đọc liên tiếp TRÙNG KHỚP TUYỆT
ĐỐI" (`last == (x, y)`) — OCR toạ độ nhảy ±1 px là trượt:
- `_pool_stand_at_wait_point` → không nhận ra đã đứng sẵn → chat lại.
- `_pool_wait_exact_arrival` → không bao giờ đếm đủ "đứng yên" → chờ hết
  giờ hoặc bấm lại link (mỗi lần bấm sinh toast).

**Code (p_pool.py):**
- Mẫu `assets/pool_toast_unreachable.png` = cắt từ ảnh live, **nhị phân
  theo màu chữ cyan** (HSV 80..105, S≥60, V≥160) nên không phụ thuộc nền;
  dò trong ROI (440,60)-(840,140), ngưỡng 0,70 (đo: ảnh thật 0,86; 6 ảnh
  không có toast cao nhất 0,47).
- `_pool_toast_unreachable()` + `_pool_wait_unreachable_toast()`: poll
  0,3 s × 2 s **ngay sau cú bấm link của chính mình** (toast chỉ sống vài
  giây nên không dính toast cũ) → thấy toast = `ARRIVED` luôn.
- `_pool_travel`: sau `_pool_click_goto_line` → thấy toast thì log
  `game báo 'Vị trí này không thể đến được!' — đã ở đích` và vào bước
  tiếp theo, không chờ OCR.
- `_pool_wait_exact_arrival`: sau mỗi lần bấm lại link (rescue) cũng dò
  toast, thấy là `ARRIVED` — không bấm lại tiếp.
- Đếm "đứng yên" đổi từ so tuyệt đối sang **lệch ≤1 px** ở cả
  `_pool_stand_at_wait_point` và `_pool_wait_exact_arrival` (bù nhiễu OCR,
  không nới ngưỡng đích: `_pool_stand_at_wait_point` vẫn đòi đích ≤1 px).

## P4-Short kẹt vì chờ icon NPC dù đứng đúng đích (live 29/11 15:16)

**Hiện tượng (log live, thread Dummy-18):** nhân vật đứng yên (240,217) =
đúng điểm chờ, OCR đọc ổn định từng 2 s, nhưng tool ở nhánh
`[P4 Short]` chờ icon "..." (`wait_for_npc_button`): `icon 0/1, đứng yên
0/2`, rồi ~10 s lại log `🔁 Chưa thấy icon '...' → click lại (638,695)`,
lặp qua poll #59+. Mỗi cú bấm lại link (dòng chat đáy = @GOTO điểm chờ)
sinh đúng toast **"Vị trí này không thể đến được!"** — nhưng code mới chỉ
dò toast ở `_pool_travel`/`_pool_wait_exact_arrival`, nhánh này không đi
qua đó nên không bao giờ thoát.

**Vì sao icon không hiện:** điểm chờ (240,217) không phải chỗ có NPC; link
đáy chat trỏ đúng chỗ nhân vật đang đứng nên game báo "không thể đến
được" — không có gì để chạy tới, icon NPC không bao giờ xuất hiện.

**Code (chốt 29/11, theo luật user "toast = đã tới nơi"):**
- `tlapp/team/kernel.py`: mẫu/ROI/ngưỡng toast dời về kernel
  (`TEMPLATE_UNREACHABLE_TOAST_PATH`, `ROI_UNREACHABLE_TOAST_720`,
  `UNREACHABLE_TOAST_THRESHOLD = 0.70`).
- `tlapp/team/p4_ban_do.py`: `TMP4.detect_unreachable_toast(frame)` dùng
  chung một mẫu; `wait_for_npc_button` thay giấc chờ cứng 4 s bằng
  `_startup_wait()` poll 0,3 s **dò toast trong lúc chờ** (toast chỉ sống
  ~2 s sau cú bấm link, chờ hết 4 s mới đọc là trượt) → thấy toast trả
  `ARRIVED` (`reason='UNREACHABLE_TOAST'`). Nhánh bấm lại link (stuck/OCR
  cứu hộ) cũng dò toast sau cú bấm → `ARRIVED`, không bấm lại nữa.
  (Sau khi chốt phạm vi: dò toast + chốt đứng yên chỉ chạy ở
  `stuck_arrive=True` = mode dồn vàng khoá; luồng thường vẫn đòi icon
  "..." + đứng yên như trước.)
  Tiếp cận NPC thật vẫn đòi icon "..." + đứng yên: chưa tới đích thì
  không có toast.
- `tlapp/bot/p_pool.py`: `_pool_toast_unreachable()` gọi lại
  `self.tm.detect_unreachable_toast()` (bỏ bản trùng).
- Hệ quả: P4-Short trả `SUCCESS` → `_run_phase_3` xong → phụ vào
  `_pool_stand_at_wait_point` thấy đúng điểm chờ → giao dịch luôn.
- Ảnh/log chứng minh cần sau khi restart: dòng
  `[P4 Short] ✅ Game báo 'Vị trí này không thể đến được!' — nhân vật đã ở
  đích; chốt ARRIVED` thay cho chuỗi `🔁 Chưa thấy icon '...'`.

## Chốt cuối 29/11: đứng yên 2 vòng = ĐÃ TỚI NƠI — CHỈ mode dồn vàng khoá

User chốt lần 2 sau khi xem log/ảnh: "đã đến nơi mà stuck 2 lần nghĩa là
đã đến nơi rồi, kể cả có lệch (PC)", rồi giới hạn phạm vi: "tất cả những
gì chúng ta đang trao đổi ở đây là áp dụng cho mode dồn vàng khoá mà thôi".
Vì vậy `wait_for_npc_button` có **2 chế độ**, chọn bằng tham số
`stuck_arrive` (mặc định `False`):

**`stuck_arrive=True` — CHỈ mode dồn vàng khoá** — đích nào cần icon thì
theo bảng sau (user chốt chiều 29/11):

| Đích trong mode dồn vàng khoá | Chốt tới nơi |
|---|---|
| Điểm chờ Đại Lý (240,217 / 207,230) — không NPC | đứng yên 2 vòng (lệch ≤1 px) là tới, **không cần icon** |
| **Bỏ Lương** (218,199) | đứng yên 2 vòng **+ icon "..." 2 vòng** (`require_icon=True`) |
| **Trị liệu** (291,171) | đứng yên 2 vòng **+ icon "..." 2 vòng** |
| **Truyền** (trạm Xa Truyền Chí) | đứng yên 2 vòng **+ icon "..."** (xem ghi chú dưới) |

- Pool **không bấm lại link khi đứng yên** ở mọi đích (lỗi live 15:16:
  phụ đứng đúng (240,217) mà bị bấm lại link 59 lần); chỉ còn cứu hộ OCR
  khi 5 vòng không đọc nổi toạ độ VÀ không thấy icon.
- Bỏ Lương: `_pool_travel(confirm_by='npc')`; Trị liệu: như cũ
  `confirm_by='npc'`. Cả hai truyền `require_icon=True`.
- Truyền: `_try_phase_4_branch_teleport(..., require_icon=True)` →
  `wait_for_arrival_stuck_only(..., require_icon=True)`: sau khi chọn
  trạm, đứng yên mà chưa thấy icon "..." thì chờ thêm; tối đa 4 lượt
  chốt (mỗi lượt = 2 vòng đứng yên) không thấy icon thì **vẫn nhận đứng
  yên** để không treo luồng (log cảnh báo rõ).
- Toast "Vị trí này không thể đến được!" được dò trong 4 s khởi động (và
  sau cú cứu hộ OCR) làm đường tắt: thấy toast → `ARRIVED` ngay
  (`reason='UNREACHABLE_TOAST'`), không chờ đủ 2 vòng.
- Bật ở đâu: `tlapp/bot/p3_ve_dai_ly.py` → `execute_phase_4_after_arrival(
  ..., stuck_arrive=self._pool_enabled())` (điểm chờ phụ + trưởng mode
  cùng train); `tlapp/bot/p_pool.py::_pool_travel(confirm_by='npc')` →
  `wait_for_npc_button(..., stuck_arrive=True, require_icon=True)` (Bỏ
  Lương của trưởng + Trị liệu của phụ); `_pool_return_to_farm` →
  `_try_phase_4_branch_teleport(..., require_icon=True)` (Truyền).

**`stuck_arrive=False` — mọi luồng THƯỜNG (giữ nguyên như trước 29/11):**
P4-Short của acc thường, P4 NPC bán, P4 Trị liệu (bước 5 + bán lỗi),
P6-Trị liệu, các nhánh `team/p3_ve_dai_ly.py`:

- Chốt khi icon "..." hiện **2 vòng liên tiếp** (`confirm_polls =
  NPC_ACTION_DOT_CONFIRM_POLLS`) **VÀ** toạ độ HUD đứng yên 2 vòng
  (`reason='NPC_ICON'`).
- Icon nhấp nháy sáng/mờ → khi chưa thấy icon, chụp thêm 1 frame sau
  0,35 s và lấy kết quả tốt hơn.
- Đứng yên 2 vòng mà **không** thấy icon → bấm lại link 1 lần (có thể kẹt
  giữa đường) — đúng hành vi cũ, chính là vòng lặp ở live 15:16 nhưng
  luồng thường vẫn cần nó vì đích thật luôn có icon NPC.
- Không dò toast trong chế độ này.

Hằng `NPC_ACTION_DOT_CONFIRM_POLLS = 2` được giữ lại trong kernel; hằng
`NPC_ACTION_DOT_MIN_COUNT = 1` dùng chung. Bộ dò toast đã kiểm chứng trên
ảnh live: khớp **0,925** tại khung (554,96)-(725,116); 4 frame không có
toast trả `False`. Mô phỏng bằng hàm giả:
- pool điểm chờ, không icon: 3 vòng poll → `ARRIVED/STUCK`, **0 tap**;
- pool NPC (Bỏ Lương/Trị liệu), có icon: `ARRIVED/STUCK_NPC_ICON`,
  **0 tap**; không icon → `TIMEOUT`, **0 tap** (không bấm link);
- Truyền: có icon → `ARRIVED` sớm; không icon → `ARRIVED` sau 4 lượt
  chốt (bounded), không treo;
- pool + toast lúc khởi động → `ARRIVED/UNREACHABLE_TOAST`, **0 tap**;
- thường, không icon: có `🔁 ... click lại` rồi `TIMEOUT` (đúng cũ);
- thường, có icon + đứng yên: `ARRIVED/NPC_ICON`, **0 tap**.

Log cần thấy sau restart:
- Pool: `[P4 Short] ✅ Đứng yên 2 vòng ... chốt ARRIVED` (hoặc toast) —
  không còn `🔁 ... click lại` khi phụ đứng đúng điểm chờ.
- Thường: `[P4 Short] ✅ Đã tới NPC — icon '...' 2/2 vòng + đứng yên
  2/2 vòng ...` như trước.

## Chốt 2026-11-29 — mở Thiết lập auto khi auto ĐANG BẬT (o0NVT0o)

Triệu chứng live 15:11–15:34 (6 acc): `🔁 Chưa thấy Thiết lập auto — mở
lại thanh, bấm lại` → `⚠️ Không mở được Thiết lập auto`, kéo theo
`⚠️ Thanh auto không đóng lại được` + `⚠️ Chưa xác nhận được auto đánh
quái`. Nghi vấn ban đầu là click quá nhanh; đo live trên o0NVT0o (0x10440,
PostMessage, không chiếm chuột) cho thấy 3 nguyên nhân thật:

1. `_pool_bar_open` báo "thanh mở" OAN khi thanh ĐÓNG: tín hiệu "dải vàng"
   (845,98)-(1025,140) đo được **353 px** vàng do đường chỉ dẫn vàng trên
   nền đá Đại Lý cắt qua ROI (ngưỡng cũ 150). Thanh mở thật: X đỏ nút
   "Dừng" = **140 px**, đóng 0–4 px. → Bỏ tín hiệu vàng, `_pool_bar_open`
   chỉ dùng X đỏ (ngưỡng 60). Hệ quả cũ: tool tưởng thanh đã mở nên KHÔNG
   mở, bấm Thiết lập (961,120) rơi xuống bản đồ; tắt auto cũng đi vòng
   đóng/mở thanh 9 s rồi báo lỗi.
2. Hộp thoại Thiết lập vừa hiện vẫn trượt mở; bấm tab/Lưu ngay bị nuốt
   (bấm Lưu sát lúc hộp thoại hiện → không đóng; hộp thoại còn mở thì
   bước sau lại thấy "thanh auto không đóng"). → `_open_auto_settings`
   chờ thêm `AUTO_DIALOG_SETTLE_S = 1.0` sau khi thấy hộp thoại; "Lưu
   thiết lập" phải chờ hộp thoại đóng hẳn (`_wait_auto_dialog_closed`,
   poll 0.2 s × 3 s).
3. Cú bấm mở thanh auto có lúc bị game nuốt (6 acc cùng lúc) → sau trọn
   3 s vẫn thấy thanh ĐÓNG thì bấm lại lượt 2 (chỉ bấm lại khi đã xác
   nhận đóng nên không có cú thứ 2 đóng mất thanh vừa mở).

Mốc chờ sau mỗi cú bấm (đúng yêu cầu "popup cần 1–3 s"): mở thanh →
poll 0.25 s × 3 s; bấm Thiết lập → poll 0.3 s × 3 s + settle 1 s; bấm
tab → 1.0 s; bấm ô Nhặt vật phẩm → 0.8 s; bấm Lưu → poll đóng 3 s;
bấm Dừng/Đánh quái → 2.0 s rồi đọc lại icon HUD.

Kiểm chứng live trên o0NVT0o (code mới, script `_probe/settings_fix_e2e.py`):
- auto BẬT, thanh ĐÓNG → `_enable_auto_pickup` mở được Thiết lập + Lưu
  trong **5,6 s** (mở thanh ~2,7 s gồm settle), không còn log `🔁`.
- `_pool_set_auto(False)` → tắt auto xác nhận trong **3,2 s**;
  `_pool_set_auto(True)` → bật lại **3,2 s**.
- Trạng thái cuối: thanh đóng, auto BẬT (đúng như lúc đo), tab Nhặt đồ
  hiển thị "Nhặt vật phẩm" đã tick xanh.
Cần khởi động lại tool để nạp code mới.

### Bổ sung 29/11 15:56 — ca auto ĐANG TẮT và nhánh thoát giữa chừng

- Kiểm live o0NVT0o, auto tắt hoàn toàn → gọi đúng luồng thật
  `_pool_turn_on_auto()` (`_probe/settings_auto_off_e2e.py`): Thiết lập
  auto mở được, "Nhặt vật phẩm đã bật sẵn", bật auto xác nhận — tổng
  **6,6–7,7 s**, kết thúc `autor=True`, thanh auto đóng, chat có
  "Lưu thiết lập Auto thành công!". Tắt auto trước đó
  (`_pool_set_auto(False)`) xác nhận **3,2–4,1 s**.
- `_enable_auto_pickup` giờ đóng hộp thoại trong MỌI nhánh thoát
  (dừng giữa chừng / P6 hijack / lỗi): `finally` kiểm tra hộp thoại còn
  mở thì bấm Lưu + chờ đóng. Trước đó lỗi giữa chừng để hộp thoại mở →
  bước bật auto ngay sau bấm menu rơi vào hộp thoại → "Thanh auto không
  mở". Đã mô phỏng nhánh lỗi: có đúng cú bấm Lưu (1044,626) trong
  `finally`.

## Chốt 2026-11-29 — dừng tab TRƯỞNG hiện MỘT popup tổng hợp cả nhóm

Yêu cầu (user): "Khi acc chính dừng thì sẽ hiển thị popup thông báo tổng
hợp cho toàn bộ các account cùng sử dụng luôn chứ không đơn lẻ như hiện
tại."

Trước đây: dừng tab trưởng → `_stop_auto_worker` cascade dừng phụ, nhưng
mỗi luồng kết thúc lại bắn `_show_money_summary_popup(hwnd)` riêng
(3 acc = 3 popup liên tiếp).

Cách làm:
- `build.py`: thêm `_stop_group_pending`, `_stop_group_members` (set hwnd).
- `bot_control._stop_auto_worker`: khi hwnd là trưởng + `pool_enabled` +
  KHÔNG phải "Dừng hết" → gom `{trưởng} ∪ pool_subs` đang có trong
  `self.bots` vào 2 set rồi mới cascade dừng phụ.
- `bot_control.stop_all_bots` / `_maybe_finish_stop_all`: xoá 2 set nhóm
  (Dừng hết đã bao cả nhóm, dùng popup "TẤT CẢ").
- `bot_signals._on_bot_finished`: ưu tiên nhánh "Dừng hết" như cũ; thêm
  nhánh nhóm — thành viên cuối kết thúc thì hẹn 300 ms hiện
  `_show_all_money_summary(header="ĐÃ DỪNG AUTO CẢ NHÓM", only=members)`.
  Dừng lẻ một tab phụ vẫn hiện popup riêng như cũ.
- `popup._show_all_money_summary(header=..., only=None)`: chỉ gộp + chỉ
  xoá các dòng đã hiện (nhóm); `only=None` giữ nguyên hành vi cũ (toàn bộ).

Đã mô phỏng bằng stub Qt (3 acc: trưởng 100 + phụ 30 + 50 vàng):
- dừng trưởng → 1 popup "ĐÃ DỪNG AUTO CẢ NHÓM", 3 acc, GRAND TOTAL 180,
  mọi dòng money_summary được xoá đúng;
- dừng lẻ 1 phụ → vẫn popup lẻ;
- "Dừng hết" khi có cờ nhóm treo → không nhiễm cờ, 1 popup "TẤT CẢ".
Cần khởi động lại tool để nạp code mới.

## Chốt 2026-11-29 — đích NPC trong dồn vàng khoá: cứu hộ bấm lại link + hạ chờ 90 s

Hiện tượng (log app_pc.log 16:50:44 → 16:55:43): trưởng chat
`@GOTO_2_218_199` tới Bỏ Lương, auto-walk dừng non tại (224,204) còn NPC
ở (218,199), icon "..." chỉ nháy 1 vòng (score 0.82). Mode dồn vàng khoá
(`stuck_arrive=True, require_icon=True`) đứng yên nhưng không đủ icon →
KHÔNG có cứu hộ nào → chờ đủ 300 s TIMEOUT → bỏ lượt bán.

Hướng sửa (user chốt "Cứu hộ + hạ chờ 90s"):
- `kernel.py`: thêm `NPC_ACTION_DOT_ARRIVE_TOL = 2`,
  `NPC_ACTION_DOT_MAX_RECLICKS = 2`.
- `p4_ban_do.wait_for_npc_button(...)`: thêm tham số
  `arrive_coord=None, arrive_tol=NPC_ACTION_DOT_ARRIVE_TOL, max_reclicks=0`.
  Trong nhánh `stuck_arrive` + `require_icon`: đứng yên đủ
  `stuck_threshold` vòng, CHƯA thấy icon "..." và toạ độ HUD lệch
  `arrive_coord` quá `arrive_tol` px (1 trục) → bấm lại `click_coord`,
  reset bộ đếm (last_coord/stuck/streak/unreadable), chờ khởi động lại và
  xử lý toast/STOP/HIJACK y như cứu hộ cũ; tối đa `max_reclicks` lần.
  Hết lượt → tiếp tục poll tới `max_wait` rồi TIMEOUT như trước.
- `p_pool.py`: `POOL_NPC_ARRIVE_WAIT_S = 90.0`,
  `POOL_NPC_ARRIVE_RECLICKS = 2`; nhánh `confirm_by='npc'` của
  `_pool_travel` truyền `arrive_coord=(parsed[1], parsed[2])`,
  `max_reclicks=2`, `max_wait=90 s`. Áp cho Bỏ Lương (bán) + Trị liệu
  (hồi máu của phụ). Điểm chờ (240,217) và mọi luồng thường KHÔNG đổi
  (không truyền tham số → max_reclicks=0).

Mô phỏng stub `wait_for_npc_button`:
- kẹt (224,204) vs đích (218,199), không icon → đúng 2 lần cứu hộ rồi
  TIMEOUT;
- đúng đích (218,199) + icon → ARRIVED, không bấm lại;
- lệch đích nhưng có icon → ARRIVED như cũ, không bấm lại;
- lệch đúng 2 px (không quá tol) → không cứu hộ, TIMEOUT theo max_wait.
Cần khởi động lại tool để nạp code mới.
