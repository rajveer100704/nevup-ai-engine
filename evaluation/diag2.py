import sys; sys.path.insert(0, '.')
from db.database import init_db; from core.features import extract_features; from core.rules import detect_all; import seed_loader
init_db(); seed_loader.load_seed_data()

# Casey Kim
trades = seed_loader.get_user_trades('4f2f0816-f350-4684-b6c3-29bbddbb1869')
f = extract_features(trades)
print("Casey Kim:")
print("  greedy_ratio:", f["greedy_ratio"])
print("  plan_avg:", f["plan_avg"])
print("  plan_low_ratio:", f["plan_low_ratio"])
print("  calm_ratio:", f["calm_ratio"])
print("  neutral_ratio:", f["neutral_ratio"])
for p,c,_,_ in detect_all(f, trades):
    print("  ", p, "=", round(c, 4))

# Quinn Torres
print()
trades = seed_loader.get_user_trades('9419073a-3d58-4ee6-a917-be2d40aecef2')
f = extract_features(trades)
print("Quinn Torres:")
print("  greedy_ratio:", f["greedy_ratio"])
print("  qty_cv:", f["qty_cv"])
print("  pos_value_cv:", f["pos_value_cv"])
print("  calm_ratio:", f["calm_ratio"])
print("  neutral_ratio:", f["neutral_ratio"])
print("  plan_avg:", f["plan_avg"])
for p,c,_,_ in detect_all(f, trades):
    print("  ", p, "=", round(c, 4))
