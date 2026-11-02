# Hướng Dẫn Cài Đặt & Sử Dụng Thần Long Mobile Auto Pro (GAuto LDPlayer)

Ứng dụng Desktop tự động hóa chơi game **Thần Long Mobile** (TLBB Mobile) trên máy tính chạy giả lập LDPlayer, lấy cảm hứng từ phần mềm **GAuto** huyền thoại.

---

## 1. Yêu cầu Cấu Hình
- **Hệ điều hành:** Windows 10 / Windows 11 (64-bit).
- **Giả lập:** LDPlayer 9 (hoặc LDPlayer 4/5).
- **Cấu hình giả lập:**
  - Độ phân giải: **1280 x 720 (DPI 240)** (Khuyên dùng chuẩn tỷ lệ 16:9).
  - Bật tính năng **ADB Debugging** (trong Cài đặt LDPlayer -> Khác -> Bật Gỡ lỗi ADB).

---

## 2. Hướng Dẫn Cài Đặt 3 Bước Đơn Giản

### Bước 1: Cài đặt Python
1. Tải Python 3.10 hoặc 3.11 từ trang chủ [python.org](https://www.python.org/downloads/).
2. **Quan trọng:** Trong trình cài đặt, nhớ tích vào ô **"Add Python to PATH"** trước khi bấm Install Now.

### Bước 2: Tải và Giải nén Mã Nguồn
1. Giải nén toàn bộ thư mục mã nguồn vào một ổ đĩa (ví dụ: \`D:\\TLMobile_Auto\`).
2. Mở Command Prompt (cmd) tại thư mục đó và chạy:
\`\`\`bash
pip install -r requirements.txt
\`\`\`

### Bước 3: Khởi Chạy Tool
- Bạn chỉ cần bấm đúp chuột vào file **\`run.bat\`** để ứng dụng tự động mở giao diện Desktop.
- Hoặc chạy lệnh:
\`\`\`bash
python main.py
\`\`\`

---

## 3. Quy Trình Hoạt Động Tự Động Hóa (Workflow 4 Bước)

1. **Thiết lập ban đầu:**
   - Tự động mở menu -> Đội ngũ -> Tự tạo quân đoàn riêng.
   - Mở Thiết lập: Tự động tích từ chối giao dịch, từ chối lời mời vào quân đoàn khác.
   - Tắt 2 tính năng: "Chạm di chuyển" và "2 chạm di chuyển nhanh".

2. **Xác định vị trí Bán đồ theo Map Train:**
   - **Đại Uyển** hoặc **Hãn Huyết Lĩnh**: Tự động định tuyến đến Tiệm thuốc Lạc Dương.
   - **Cao Xương** hoặc **Cao Xương Mê Cung**: Tự động định tuyến đến NPC cạnh khu vực Dịch chuyển Lạc Dương.
   - **Tháp Lý Mộc** hoặc **Tháp Khắc**: Tự động định tuyến đến Khu vực Phòng trọ / Khách sạn Lạc Dương.
   - Gửi tọa độ bán đồ **4 lần** lên kênh chat [Đoàn] để lưu trữ.

3. **Xác định vị trí Bãi Train:**
   - Lấy tọa độ bãi train hiện tại và gửi **3 dòng** lên kênh chat [Đoàn] (tạo đường link tự tìm đường).
   - Kích hoạt Auto công cụ (hồ lô nhặt đồ, auto đánh quái).

4. **Vòng lặp định kỳ (Cứ mỗi 10 phút hoặc khi đầy túi):**
   - Bấm kỹ năng phù về thành Lạc Dương.
   - Tự di chuyển đến đúng NPC mua bán theo quy tắc map ở trên.
   - Mở đối thoại NPC -> Bấm "Ngươi muốn mua gì nào ?".
   - Chọn tab **Bán vật phẩm** -> Chọn tab **Trang bị** -> Bán toàn bộ trang bị (hoặc kích hoạt Bán vật phẩm nhanh).
   - Đóng bảng shop NPC.
   - Mở kênh [Đoàn], click vào dòng tọa độ bãi train đã lưu -> Game tự động tìm đường chạy ngược lại bãi train và tiếp tục cày cuốc!
