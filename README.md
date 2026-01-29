# Demo Dự Án Nén Ảnh

## Mục tiêu
- Minh họa và so sánh các phương pháp nén ảnh phổ biến, cả không mất dữ liệu và có mất dữ liệu.

## Các phương pháp nén trình bày trong demo

I. Các phương pháp nén không mất dữ liệu (Lossless)

1. LZW
- Định dạng demo: GIF
- Đặc điểm: Không mất dữ liệu; dung lượng giảm vừa phải; phổ biến với GIF/TIFF.

2. PNG (Deflate)
- Thuật toán: Deflate (LZ77 + Huffman)
- Định dạng demo: PNG
- Đặc điểm: Không mất dữ liệu; nén thường tốt hơn LZW; sử dụng rộng rãi trên web.

3. RLC (Run-Length Coding) — mô phỏng
- Áp dụng cho ảnh nhị phân / ảnh ít màu
- Đặc điểm: Không mất dữ liệu; dễ minh họa tính dư thừa của ảnh; trong demo được mô phỏng bằng script Python (không xuất file ảnh), tính kích thước nén RLC để so sánh.

II. Các phương pháp nén có mất dữ liệu (Lossy)

4. JPEG
- Định dạng: JPG
- Demo: thử hai mức chất lượng: `quality=70` và `quality=40` để so sánh.
- Đặc điểm: Nén mạnh; chất lượng giảm theo mức nén; rất phổ biến.

5. WebP (Lossy)
- Định dạng: WebP
- Đặc điểm: Nén có mất dữ liệu; hiệu quả nén cao hơn JPEG trong nhiều trường hợp; hỗ trợ hiện đại.

## Công nghệ sử dụng
- Backend: Python 3.8+, Flask, Flask-PyMongo, Flask-Login, Flask-Bcrypt, Pillow
- Frontend: HTML, CSS, JavaScript (trong thư mục `frontend/static` và `frontend/templates`)

## Cấu trúc dự án
- backend/
	- app.py (ứng dụng Flask chính)
	- connect_test.py (kết nối thử MongoDB, nếu có)
	- requirements.txt (các thư viện Python)
- frontend/
	- static/ (CSS, JS, uploads)
	- templates/ (các file HTML giao diện)

## Cài đặt nhanh
1. Tạo và kích hoạt môi trường ảo (tại thư mục gốc dự án):
```bash
python -m venv venv
venv\Scripts\activate
```
2. Cài đặt phụ thuộc (trong thư mục backend):
```bash
cd backend
pip install -r requirements.txt
```

## Chạy demo
Trong thư mục backend (đã kích hoạt venv):
```bash
set FLASK_APP=app.py
flask run
```
Sau đó mở trình duyệt tại `http://localhost:5000`.

## Hướng dẫn sử dụng giao diện
- Tải ảnh (PNG hoặc JPG).
- Chọn phương pháp: `LZW` (GIF), `PNG`, `RLC` (mô phỏng), `JPEG`, hoặc `WebP`.
- Nếu chọn `JPEG` hoặc `WebP`, điều chỉnh `quality` (ví dụ 70 hoặc 40).
- Nhấn `Nén` để xem kết quả: ảnh gốc, ảnh nén (nếu có), kích thước và tỷ lệ nén.

## Ghi chú
- RLC trong demo chỉ là mô phỏng để minh họa ý tưởng; không xuất ra file ảnh, chỉ tính kích thước nén nội bộ.
- WebP yêu cầu Pillow được build với hỗ trợ WebP; nếu không được cài, tuỳ chọn WebP có thể thất bại.
