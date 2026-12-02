import sys, glob
import cv2
sys.path.insert(0, '.')
from tlapp.bot.p_pool_trade import BotPoolTrade

bot = BotPoolTrade.__new__(BotPoolTrade)  # no __init__ / no hwnd needed

def check(path, need):
    img = cv2.imread(path)
    if img is None:
        print(f"SKIP (unreadable): {path}")
        return
    if img.shape[1] != 1280 or img.shape[0] != 720:
        img = cv2.resize(img, (1280, 720), interpolation=cv2.INTER_AREA)
    pos = bot._pt_find_notice_btn(img)
    ok = (pos is not None) == need
    print(f"{'PASS' if ok else 'FAIL'}  {path}  -> {pos}  (expect {'hit' if need else 'None'})")

check("C:/Users/Windows/.qoder/tmp/chat-attachment-staging/6294336a-d88b-4775-91f3-0502ef13de25.png", True)
for p in sorted(glob.glob("screenshots/trade_test/20261122_170806/*.png"))[:12]:
    check(p, False)
for p in sorted(glob.glob("_probe/pickup_live/game_*.png"))[:12]:
    check(p, False)
