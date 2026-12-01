# Python Code Mode

Skill `py-codemode` giúp agent dựng một CLI Python có Code Mode. Agent viết một hàm `async def main(api)` để gọi nhiều API trong một lần chạy. Code của agent chạy trong sandbox không có secret; secret chỉ nằm ở process host.

## Cài skill

Link thư mục skill (đừng copy), để `git pull` là skill được cập nhật.

| Agent | Thư mục skill |
| --- | --- |
| Claude Code | `~/.claude/skills/` |
| Codex | `~/.agents/skills/` |

macOS / Linux, chạy trong thư mục repo:

```sh
mkdir -p ~/.claude/skills ~/.agents/skills
ln -s "$PWD/skills/py-codemode" ~/.claude/skills/py-codemode
ln -s "$PWD/skills/py-codemode" ~/.agents/skills/py-codemode
```

Windows PowerShell, chạy trong thư mục repo:

```powershell
New-Item -ItemType Directory -Force "$HOME\.claude\skills", "$HOME\.agents\skills" | Out-Null
New-Item -ItemType Junction -Path "$HOME\.claude\skills\py-codemode" -Target "$PWD\skills\py-codemode"
New-Item -ItemType Junction -Path "$HOME\.agents\skills\py-codemode" -Target "$PWD\skills\py-codemode"
```

## Ví dụ

Nhờ agent: "dựng CLI `weather` có Code Mode cho API thời tiết". Agent sao chép template, viết `Client` và khai báo `OPS = ('forecast',)`:

```python
class Client:
    def forecast(self, city: str) -> dict:
        """Dự báo hôm nay cho một thành phố."""
        return {'city': city, 'temp_c': 31}
```

Agent gọi một lần nhiều bước:

```sh
weather run_code <<'EOF2'
async def main(api):
    hn = await api.forecast(city='Hanoi')
    sg = await api.forecast(city='Saigon')
    print('đã gọi 2 lần')
    return {'nóng hơn': max(hn, sg, key=lambda x: x['temp_c'])['city']}
EOF2
```

Kết quả JSON:

```json
{"result": {"nóng hơn": "Hanoi"}, "logs": "đã gọi 2 lần\n", "status": "completed",
 "calls": [{"op": "forecast", "args": {"city": "Hanoi"}, "ok": true},
           {"op": "forecast", "args": {"city": "Saigon"}, "ok": true}]}
```

## Wrapper lấy secret

Không để token trong shell của agent. Tạo wrapper trong một thư mục có trong `PATH` (ví dụ `~/.local/bin`): wrapper lấy secret từ kho của máy rồi chạy CLI. Thay `/path/to/weather` bằng đường dẫn repo thật.

**macOS** (Keychain), file `~/.local/bin/weather`:

```sh
#!/bin/sh
export WEATHER_TOKEN="$(security find-generic-password -s weather -a WEATHER_TOKEN -w)"
exec uv run --project /path/to/weather weather "$@"
```

Lưu secret: `security add-generic-password -s weather -a WEATHER_TOKEN -w`.

**Linux** (`secret-tool`), file `~/.local/bin/weather`:

```sh
#!/bin/sh
export WEATHER_TOKEN="$(secret-tool lookup service weather account WEATHER_TOKEN)"
exec uv run --project /path/to/weather weather "$@"
```

Lưu secret: `secret-tool store --label=WEATHER_TOKEN service weather account WEATHER_TOKEN`. Trên macOS và Linux, cấp quyền chạy: `chmod +x ~/.local/bin/weather`.

**Windows** (PowerShell SecretManagement), file `weather.ps1`:

```powershell
$env:WEATHER_TOKEN = Get-Secret -Name weather-WEATHER_TOKEN -AsPlainText
uv run --project C:\path\to\weather weather @args
exit $LASTEXITCODE
```

Cài module một lần: `Install-Module Microsoft.PowerShell.SecretManagement, Microsoft.PowerShell.SecretStore`. Lưu secret: `Set-Secret -Name weather-WEATHER_TOKEN`.

## Thêm

Sandbox, giới hạn, image Docker và CI: xem [chi tiết kỹ thuật](docs/technical.md). Chạy kiểm thử: `python3 -m unittest discover -s tests -v`.
