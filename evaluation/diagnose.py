"""Quick diagnostic: dump features for failing traders."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.database import init_db
from core.features import extract_features
from core.rules import detect_all
import seed_loader

init_db()
seed_loader.load_seed_data()

# Failing traders
failing = [
    ("84a6a3dd-f2d0-4167-960b-7319a6033d49", "Sam Rivera", "fomo_entries"),
    ("75076413-e8e8-44ac-861f-c7acb3902d6d", "Morgan Bell", "premature_exit"),
    ("9419073a-3d58-4ee6-a917-be2d40aecef2", "Quinn Torres", "position_sizing_inconsistency"),
    ("e84ea28c-e5a7-49ef-ac26-a873e32667bd", "Avery Chen", "none"),
]

for uid, name, gt in failing:
    trades = seed_loader.get_user_trades(uid)
    features = extract_features(trades)
    all_det = detect_all(features, trades)
    
    print(f"\n{'='*70}")
    print(f"  {name} | GT: {gt}")
    print(f"{'='*70}")
    
    # Key features
    keys = [
        "n_trades", "n_sessions", "win_rate",
        "revenge_count", "revenge_ratio",
        "avg_trades_per_session", "max_trades_30min", "avg_gap_seconds",
        "greedy_ratio", "fomo_entry_ratio",
        "plan_avg", "plan_low_ratio",
        "avg_win_pnl_ratio", "avg_win_duration",
        "avg_loss_pnl_ratio", "avg_loss_duration", "loss_win_duration_ratio",
        "avg_tilt_score", "loss_follow_ratio",
        "time_bias_spread", "am_pm_diff",
        "qty_cv", "pos_value_cv",
        "calm_ratio", "anxious_ratio", "fearful_ratio", "greedy_ratio_full", "neutral_ratio",
    ]
    for k in keys:
        v = features.get(k)
        print(f"  {k:40s} = {v}")
    
    print(f"\n  ALL RULE SCORES:")
    for pathology, conf, _, _ in all_det:
        print(f"    {pathology:40s} = {conf:.4f}")
