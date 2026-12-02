"""Chay day du luong WindowSync (dung code moi, duong HUD pho quat):
cac acc PHU truoc, roi acc TRUONG. Khong dong toi tool dang chay."""
import sys, time, os
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.getcwd())
import cv2
from tlapp.core.pc_sync import WindowSync

SUBS = [(0x2056E, "Sub1 - NhanVat131"),
        (0x3024A, "Sub2 - NhanVat130"),
        (0x303FA, "Sub3 - NhanVat138"),
        (0x307C2, "Sub4 - blUEsKy"),
        (0x503E8, "Sub5 - o0NVT0o")]
MAIN = (0x601E6, "Main - ZzSUMERzZ")
OUT = "_probe/shots"


def log(m, l="ACTION"):
    print(f"   [{l}] {m}")


results = {}
for hwnd, tag in SUBS:
    print(f"\n=== PHU {tag} (0x{hwnd:X}) ===")
    ws = WindowSync(hwnd, log=log)
    t0 = time.time()
    ok = ws.run_sub()
    results[tag] = ok
    print(f"   => {'OK' if ok else 'FAIL'} ({time.time()-t0:.1f}s)")

print(f"\n=== TRUONG {MAIN[1]} (0x{MAIN[0]:X}) ===")
ws = WindowSync(MAIN[0], log=log)
ok = ws.run_main()
results[MAIN[1]] = ok
print(f"   => {'OK' if ok else 'FAIL'}")

print("\n=== KET QUA ===")
for k, v in results.items():
    print(f"  {'✅' if v else '❌'} {k}")

# Xac minh: mo panel cua TRUONG de chup bang trang thai.
print("\n=== Xac minh: mo panel ZzSUMERzZ de chup bang ===")
ws = WindowSync(MAIN[0], log=log)
f = ws._open_sync_via_hud()
if f is not None:
    cv2.imwrite(f"{OUT}/v2_table_601E6.png", f)
    print("   da luu v2_table_601E6.png")
    ws._click((1099, 102), "X dong")
print("DONE")
