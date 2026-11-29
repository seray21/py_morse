# Morse Hand

Nhập văn bản A–Z bằng cách chạm ngón cái với các ngón khác của **tay phải** trước webcam. Ứng dụng dùng mô hình MediaPipe Hands đi kèm gói cài đặt và xử lý hình ảnh ngay trên máy.

## Chạy trên Windows 11 (Intel/AMD 64-bit)

Cài [Python 3.11 bản Windows 64-bit](https://www.python.org/downloads/release/python-3119/) cùng Python Launcher (`py`). Trên GitHub, chọn **Code → Download ZIP**, giải nén, rồi mở **PowerShell** trong thư mục chứa `requirements.txt`.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe morse_hand.py
```

Lần sau, chỉ cần chạy lại lệnh cuối trong cùng thư mục. Nhấn **Esc** trong cửa sổ Morse Hand để thoát.

Nếu webcam không mở, vào **Settings → Privacy & security → Camera**, bật **Camera access** và **Let desktop apps access your camera**. Đóng ứng dụng khác đang dùng webcam. Nếu máy có nhiều camera, thử `.\.venv\Scripts\python.exe morse_hand.py --camera 1`.

## Chạy trên Linux

Dùng Python 3.10–3.12 với webcam và phiên đồ họa. Từ thư mục chứa `morse_hand.py`:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python morse_hand.py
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

## Chỉnh theo webcam

```bash
python morse_hand.py --camera 1 --pinch 0.28 --release 0.40
```

Mặc định, ứng dụng ghi nhận chạm khi khoảng cách hai đầu ngón nhỏ hơn 0,25 lần chiều dài lòng bàn tay (mốc 0 đến mốc 9), và nhả khi lớn hơn 0,35 lần chiều dài đó. Tăng ngưỡng chạm nếu phải bóp quá sát. Giảm nếu thường nhận chạm nhầm. Giữ ngưỡng nhả cao hơn ngưỡng chạm. Có thể chỉnh khoảng nghỉ giữa hai lần chạm (0,25 giây) và thời gian giữ ngón út (1 giây) trong lớp `Thresholds` của `morse_input.py`.
