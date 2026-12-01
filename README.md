# Python Code Mode

Skill dùng chung để dựng CLI Python và Code Mode: agent viết `async def main(api)`, gọi các API được cho phép qua host; secret chỉ nằm ở host.

## Cài đặt

```sh
mkdir -p ~/.agents/skills
ln -s "$(pwd)/skills/py-codemode" ~/.agents/skills/py-codemode
```

Chạy lệnh từ thư mục repo. Nếu đã có đường dẫn đích, kiểm tra trước khi thay thế.

## Dùng với agent

Yêu cầu agent dựng CLI hoặc Code Mode cho API Python. Agent đọc skill `py-codemode`, sao chép template, khai báo các operation và cấu hình wrapper lấy secret bằng `kc-get` theo skill `secrets-env`.

Xem [chi tiết kỹ thuật](docs/technical.md). Chạy kiểm thử bằng `python -m unittest discover -s tests -v`.
