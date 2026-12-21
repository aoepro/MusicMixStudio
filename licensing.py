"""Kích hoạt MusicMix Studio theo 2 đường:

1. Mã cố định offline (CODE_HASH) — dùng chung, không cần mạng, không ràng máy.
2. Mã riêng từng khách, xác thực online qua Supabase (RPC validate_musicmix_license),
   ràng theo máy (mã máy gửi kèm khi kích hoạt).
App chỉ lưu mã băm của mã cố định, không lưu mã gốc.
"""
import hashlib
import hmac
import json
import os
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

SALT = b"MusicMixStudio|activation|v1"
ROUNDS = 200000
CODE_HASHES = (
    "875ebf03d237b6eef1c1876ea6762ace9a6947710c87714f3b6f67ac4ce3480f",  # mã cố định của bản gốc
    "7400735a3a1801267da8a3264b18de82e2764e9dbef5cc4aa9f3e015744798ca",  # mã nội bộ (build/cài tự kích hoạt)
)
CODE_HASH = CODE_HASHES[0]


def normalize(code):
    return str(code).strip()


def hash_code(code):
    return hashlib.pbkdf2_hmac("sha256", normalize(code).encode("utf-8"), SALT, ROUNDS).hex()


def machine_id():
    guid = ""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            guid = str(winreg.QueryValueEx(key, "MachineGuid")[0])
    except (ImportError, OSError):
        guid = str(uuid.getnode()) + os.name
    return hashlib.sha256(("MusicMixStudio|" + guid).encode("utf-8")).hexdigest().upper()[:24]


def _verify_online(token):
    root = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
    try:
        config_path = root / "supabase.json"
        if not config_path.exists():
            config_path = Path(__file__).with_name("supabase.json")
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError("Chưa có cấu hình Supabase trong supabase.json.") from exc
    url, key = config.get("url", ""), config.get("publishable_key", "")
    if not url.startswith("https://") or not key:
        raise ValueError("Chưa cấu hình project Supabase. Cần Project URL và publishable/anon key.")
    data = json.dumps(dict(p_key=token, p_machine=machine_id())).encode()
    headers = {"Content-Type": "application/json", "apikey": key}
    if key.startswith("eyJ"):
        headers["Authorization"] = "Bearer " + key
    request = urllib.request.Request(
        url.rstrip("/") + "/rest/v1/rpc/validate_musicmix_license",
        data=data, headers=headers, method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            result = json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 402:
            raise ValueError("Supabase đang chặn dịch vụ do vượt hạn mức. Chủ app cần xử lý Usage/Billing.") from exc
        if exc.code == 404:
            raise ValueError(
                "Project chưa có hàm bản quyền MusicMix. Chủ app cần chạy supabase-setup.sql trước."
            ) from exc
        if exc.code in (401, 403):
            raise ValueError(
                "Supabase từ chối truy cập. Kiểm tra publishable key và quyền gọi hàm bản quyền."
            ) from exc
        raise ValueError("Supabase chưa xác thực được bản quyền. Hãy thử lại sau.") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise ValueError("Không xác thực được với Supabase. Kiểm tra mạng hoặc cấu hình project.") from exc
    if not isinstance(result, dict) or not result.get("ok"):
        raise ValueError(result.get("message", "Key không hợp lệ.") if isinstance(result, dict)
                         else "Phản hồi không hợp lệ.")
    return result


def verify(token):
    token = normalize(token)
    if any(hmac.compare_digest(hash_code(token), h) for h in CODE_HASHES if h):
        return dict(ok=True, customer="", expires=None, is_lifetime=True)
    return _verify_online(token)


def require_license(parent, storage):
    """Hộp thoại kích hoạt. Trả claims (dict) nếu hợp lệ, None nếu người dùng đóng."""
    import tkinter as tk
    from tkinter import ttk, messagebox

    storage = Path(storage)
    key_file = storage / "license.key"
    try:
        saved = key_file.read_text(encoding="utf-8").strip()
    except OSError:
        saved = ""
    if saved:
        try:
            claims = verify(saved)
        except ValueError:
            claims = None
        if claims:
            return claims

    result = {}
    win = tk.Toplevel(parent)
    win.title("MusicMix Studio • Kích hoạt bản quyền")
    win.configure(bg="#1c1c1e")
    win.resizable(False, False)
    try:
        # Cửa sổ chính đang ẩn (app.withdraw()) thì transient(parent) làm hộp thoại
        # bị Windows ẩn luôn -> app chạy nhưng không có cửa sổ nào. Chỉ transient khi cha hiện.
        if parent is not None and parent.winfo_viewable():
            win.transient(parent)
    except tk.TclError:
        pass
    win.deiconify()
    win.lift()
    try:
        win.wait_visibility()
    except tk.TclError:
        pass
    frame = ttk.Frame(win, padding=(22, 18))
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="Kích hoạt MusicMix Studio", style="Title.TLabel").pack(anchor="w")
    ttk.Label(frame, text="Nếu dùng mã riêng theo máy, hãy gửi mã máy cho người bán.",
              style="Hint.TLabel", wraplength=420).pack(anchor="w", pady=(4, 12))
    row = ttk.Frame(frame)
    row.pack(fill="x")
    ttk.Label(row, text="Mã máy", style="Hint.TLabel").pack(side="left", padx=(0, 16))
    mid = machine_id()
    ttk.Entry(row, textvariable=tk.StringVar(value=mid), width=28, font=("Consolas", 11),
              state="readonly").pack(side="left", fill="x", expand=True)

    def copy_id():
        win.clipboard_clear()
        win.clipboard_append(mid)

    ttk.Button(row, text="Sao chép mã máy", command=copy_id).pack(side="left", padx=(8, 0))
    ttk.Label(frame, text="Mã kích hoạt", style="Hint.TLabel").pack(anchor="w", pady=(12, 2))
    code_var = tk.StringVar()
    entry = ttk.Entry(frame, textvariable=code_var, width=44, font=("Segoe UI", 10))
    entry.pack(fill="x")
    entry.focus_set()
    msg = ttk.Label(frame, text="", style="Hint.TLabel", wraplength=420)
    msg.pack(anchor="w", pady=(10, 0))

    def activate():
        token = code_var.get().strip()
        if not token:
            msg.configure(text="Hãy nhập mã kích hoạt.")
            return
        btn.configure(state="disabled", text="Đang xác thực…")
        win.update_idletasks()
        try:
            claims = verify(token)
        except ValueError as exc:
            btn.configure(state="normal", text="Kích hoạt")
            messagebox.showerror("Không kích hoạt được", str(exc), parent=win)
            return
        try:
            storage.mkdir(parents=True, exist_ok=True)
            key_file.write_text(token, encoding="utf-8")
        except OSError:
            pass
        result.update(claims)
        win.destroy()

    btns = ttk.Frame(frame)
    btns.pack(fill="x", pady=(12, 0))
    btn = ttk.Button(btns, text="Kích hoạt", command=activate, style="Primary.TButton")
    btn.pack(side="left")
    ttk.Button(btns, text="Đóng", command=win.destroy).pack(side="left", padx=(8, 0))
    win.bind("<Escape>", lambda e: win.destroy())
    win.protocol("WM_DELETE_WINDOW", win.destroy)
    win.lift()
    try:
        win.focus_force()
    except tk.TclError:
        pass
    win.wait_window()
    return result or None
