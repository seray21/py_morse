# Morse Hand

Nhập văn bản A–Z bằng cách chạm ngón cái với các ngón khác của **tay phải** trước webcam. Ứng dụng dùng mô hình MediaPipe Hands đi kèm gói cài đặt và xử lý hình ảnh ngay trên máy.

## Chạy trên Windows 11 (Intel/AMD 64-bit)

Cài [Python 3.11 bản Windows 64-bit](https://www.python.org/downloads/release/python-3119/) cùng Python Launcher (`py`). Trên GitHub, chọn **Code → Download ZIP**, giải nén, rồi mở **PowerShell** trong thư mục chứa `requirements.txt`.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Nếu đã có Python 3.15 và dùng Python Install Manager, chạy `py install 3.11` một lần để tạo môi trường với Python 3.11 theo các lệnh trên. Khi cập nhật từ bản Morse Hand trước, chạy lại lệnh cài `requirements.txt` để có bàn phím ảo.

Lần sau, chỉ cần chạy lại lệnh cuối trong cùng thư mục. Nhấn **Esc** trong cửa sổ Morse Hand để thoát.

Nếu webcam không mở, vào **Settings → Privacy & security → Camera**, bật **Camera access** và **Let desktop apps access your camera**. Đóng ứng dụng khác đang dùng webcam. Nếu máy có nhiều camera, thử `.\.venv\Scripts\python.exe main.py --camera 1`.

Windows dùng DirectShow và yêu cầu MJPG 1280×720 ở 30 FPS. Dòng lúc khởi động hiển thị chế độ driver báo về. Số FPS trên HUD đo các khung hình ứng dụng xử lý thực tế. Mô hình Hands nhẹ chạy trên ảnh 640×360, trong khi luồng đọc camera chuẩn bị khung tiếp theo và HUD đầy đủ giữ kích thước 1280×720. Lệnh cũ `python morse_hand.py` vẫn hoạt động.

## Chạy trên Linux

Dùng Python 3.10–3.12 với webcam và phiên đồ họa. Từ thư mục chứa `main.py`:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

MediaPipe 0.10.21 dùng API Hands và kéo theo sounddevice. Để nghe tiếng bíp trên Ubuntu/Debian, cài `libportaudio2` nếu máy thiếu PortAudio, rồi chọn thiết bị phát mặc định. Khi thiếu thiết bị âm thanh, ứng dụng vẫn nhận cử chỉ.

## Nhập văn bản

Đưa một bàn tay phải vào khung hình rồi tách các ngón sau mỗi lần chạm.

| Chạm ngón cái với | Thao tác |
| --- | --- |
| Trỏ | Thêm dấu chấm. |
| Giữa | Thêm dấu gạch. |
| Áp út | Chốt chữ. Khi ô mã trống, lần chạm tiếp theo thêm khoảng trắng. |
| Út | Nhả nhanh để xóa một dấu đang nhập, hoặc một ký tự trong văn bản nếu ô mã trống. Giữ quá một giây để xóa tất cả. |

Ví dụ, chạm **trỏ → giữa → áp út** để nhập chữ **A**. Bảng tra thu hẹp theo tiền tố đang nhập. Nếu chốt một mã ngoài bảng A–Z, ứng dụng báo “Invalid code” và giữ mã để bạn sửa.

Nhấp nút trên màn hình hoặc nhấn **C** để bật/tắt bảng tra, **S** để bật/tắt tiếng, **R** để xóa nội dung. Nhấn **Q** hoặc **Esc** để thoát.

## Khởi động và nhận diện

Mỗi lần mở ứng dụng, đưa tay phải vào khung hình và mở tay trong 3 giây. Tiếp theo, chạm rồi nhả ngón trỏ vài lần trong 6 giây, sau đó làm tương tự với ngón giữa trong 6 giây. HUD hiển thị ngón thực sự được nhận, số lần chạm đúng theo từng lượt và trạng thái chạm, giữ, nhả. Đồng hồ tạm dừng khi mất dấu tay. Phím **K** bỏ qua hoặc chạy lại bài tập. Cử chỉ trong bài tập chỉ dùng làm phản hồi tại chỗ.

Bộ nhận diện chỉ xếp hạng các ngón có góc gập trên 22° và khoảng cách nhỏ hơn ngưỡng chạm riêng. Khi có nhiều ứng viên, ngón gần nhất cần gần hơn ngón thứ hai ít nhất 0,05 lần chiều dài lòng bàn tay hoặc gập hơn ít nhất 10°. Nếu chưa phân biệt được, ứng dụng chờ. Ngón đã khóa chỉ nhả khi vượt ngưỡng nhả của chính nó. Bảng debug hiển thị khoảng cách hiện tại / ngưỡng chạm, góc gập và trạng thái [LOCKED].

| Ngón | Chạm | Nhả |
| --- | ---: | ---: |
| Trỏ | 0,23 | 0,33 |
| Giữa | 0,24 | 0,34 |
| Áp út | 0,27 | 0,37 |
| Út | 0,31 | 0,41 |

Để tích hợp vào vòng lặp MediaPipe riêng, tạo một `PerFingerPinchDetector()` từ `per_finger_pinch_detector` rồi gọi `points, action = detector.process(result, width, height)` với kết quả `hands.process()` của ảnh RGB đã lật gương. Đọc `detector.active_finger` để lấy mốc 8, 12, 16 hoặc 20. Gọi `detector.draw_debug(bgr_frame)` để vẽ các số đo lên frame.

## Bàn phím ảo và Mini HUD

- **[V] Keyboard** bật hoặc tắt bàn phím ảo. Bật trong Morse Hand rồi nhấp vào ô nhập của ứng dụng đích (ví dụ Notepad). Mỗi lần chốt, bàn phím gửi chữ hoặc khoảng trắng tới cửa sổ đang có tiêu điểm. Xóa và Reset chỉ sửa nội dung trong Morse Hand.
- **[M] Mini Mode** chuyển sang HUD 280×210 hiển thị trạng thái tay và nội dung đang gõ. Nhấn **M** khi cửa sổ có tiêu điểm hoặc nhấp đúp Mini HUD để trở lại. Cửa sổ yêu cầu hiển thị trên cùng. Nếu trình quản lý cửa sổ Wayland giới hạn tính năng này, dùng tùy chọn **Always on Top** trong menu cửa sổ.
- **Windows/X11** dùng `pynput`. Trên **Wayland**, cài `ydotool`, chạy dịch vụ `ydotoold` với quyền truy cập thiết bị `/dev/uinput` và cấp cho người dùng quyền dùng socket của dịch vụ. Nếu dùng socket riêng, đặt `YDOTOOL_SOCKET` trước khi chạy Morse Hand. Khi gửi thất bại, ứng dụng tắt bàn phím ảo và báo lỗi trên HUD đầy đủ.

## Chỉnh theo webcam

```bash
python main.py --camera 1 --pinch 0.28 --release 0.40
```

Chỉnh `FINGER_CONFIG` trong `finger_config.py` để tinh chỉnh từng ngón. Hai tùy chọn dòng lệnh trên ghi đè ngưỡng tương ứng cho cả bốn ngón. Tăng ngưỡng chạm nếu phải bóp quá sát. Giảm nếu thường nhận chạm nhầm. Giữ ngưỡng nhả cao hơn ngưỡng chạm. Có thể chỉnh khoảng nghỉ giữa hai lần chạm (0,25 giây) và thời gian giữ ngón út (1 giây) trong lớp `Thresholds` của `morse_input.py`.

Bộ đo dùng tọa độ world 3D của MediaPipe (mét). EMA dùng 60% khung hiện tại và 40% giá trị trước. Mất dấu tay sẽ đặt lại bộ lọc. Góc gập tại PIP được tính từ MCP, PIP và TIP trong cùng hệ tọa độ 3D. Ngón duỗi thẳng có góc gập xấp xỉ 0°.
