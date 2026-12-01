# Chi tiết kỹ thuật

Host giữ binding và secret; sandbox chạy `async def main(api)` và trao đổi JSON lines qua stdin/stdout. Điền `OPS` và `ERRORS` trong template; chỉ đưa lỗi an toàn vào `ERRORS`. Lỗi khác được ẩn thành `SourceError: request failed`. Wrapper nạp secret qua `kc-get` ngay trước khi chạy CLI.

Mặc định `CODEMODE_SANDBOX=process` chạy Python với môi trường đã lọc secret, nhưng vẫn có quyền truy cập mạng và file của người dùng. `CODEMODE_SANDBOX=docker` dùng container không mạng, filesystem chỉ đọc; chuẩn bị image bằng `docker pull python:3.12-slim`. Có thể đổi image qua `CODEMODE_IMAGE`.

Timeout phải lớn hơn 0 và không quá 300 giây. Host giới hạn 200 lời gọi, 4 MB mỗi dòng, 16 MB tổng đầu ra và giữ tối đa 64 KB stderr; audit cắt ngắn tham số vượt 1000 ký tự. Runner cắt kết quả và logs ở khoảng 24.000 ký tự. Các giới hạn này giảm tài nguyên và lượng token, không biến process sandbox thành cơ chế cô lập bảo mật mạnh.

Kiểm thử dùng stdlib và process sandbox; test Docker chỉ chạy khi Docker sẵn sàng và image có sẵn. CI chạy trên GitHub Actions (`ubuntu-latest`, Python 3.12), xem `.github/workflows/test.yml`.
