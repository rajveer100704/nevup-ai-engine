"""
Coaching Message Generator.

Generates evidence-based, actionable coaching messages
for detected pathologies. No LLM — deterministic templates
grounded in actual trade data.
"""

COACHING_TEMPLATES = {
    "revenge_trading": (
        "You're showing a revenge trading pattern. After losses, you're entering "
        "new trades too quickly in an anxious or fearful state, often within seconds "
        "of closing a losing position. This behavior deepens drawdowns instead of "
        "recovering from them. Consider implementing a mandatory 10-minute cooling "
        "period after any loss before placing another trade. Focus on your process, "
        "not on recovering lost capital."
    ),
    "overtrading": (
        "Your trading frequency is significantly higher than optimal. You're placing "
        "many trades in rapid succession, especially in burst windows. This pattern "
        "typically leads to declining win rates and increased transaction costs. "
        "Consider setting a daily trade limit and focusing on quality setups only. "
        "Fewer trades with higher conviction will likely improve your overall results."
    ),
    "fomo_entries": (
        "You're showing signs of FOMO-driven entries. You tend to enter trades in a "
        "greedy emotional state, often chasing momentum rather than waiting for your "
        "planned setups. This leads to poor entry prices and reduced win probability. "
        "Before entering any trade, ask yourself: is this in my trading plan, or am I "
        "chasing the move?"
    ),
    "plan_non_adherence": (
        "Your plan adherence ratings are consistently low, indicating you're frequently "
        "deviating from your trading plan. Trades taken outside your plan tend to have "
        "worse outcomes. Review your plan before each session, and rate your adherence "
        "honestly after each trade. Consider only trading setups that score 4 or 5 on "
        "your plan adherence scale."
    ),
    "premature_exit": (
        "You're cutting your winning trades short. Your average win size is small "
        "relative to your position sizes, suggesting you're exiting profitable trades "
        "too early out of fear of giving back gains. Consider using trailing stops "
        "instead of manual exits, and let your winners run to their target levels."
    ),
    "loss_running": (
        "You're holding your losing trades too long, hoping they'll recover. Your "
        "average loss is disproportionately large compared to your wins, and your loss "
        "durations are significantly longer than your win durations. This is the most "
        "dangerous pattern in trading. Set hard stop-losses before entering each trade "
        "and honor them without exception."
    ),
    "session_tilt": (
        "Your performance declines significantly as your trading sessions progress. "
        "You start sessions well but make increasingly poor decisions later, especially "
        "after accumulating losses. This is classic session tilt. Consider setting a "
        "hard stop after two consecutive losses, or limiting your sessions to a "
        "maximum duration."
    ),
    "time_of_day_bias": (
        "Your performance varies significantly depending on the time of day. You tend "
        "to trade much better during certain hours and worse during others. Consider "
        "reviewing your hour-by-hour performance data and limiting your trading to "
        "your peak performance windows only."
    ),
    "position_sizing_inconsistency": (
        "Your position sizes vary wildly across trades, which introduces unnecessary "
        "risk and makes your P&L unpredictable. A single oversized losing trade can "
        "wipe out many smaller wins. Standardize your position sizing using a fixed "
        "percentage of capital per trade, or a consistent dollar risk amount."
    ),
    "none": (
        "Your trading behavior looks disciplined. You're managing risk well, following "
        "your plan, and maintaining emotional balance. Keep monitoring your patterns "
        "and stay consistent with your current approach."
    ),
}


def generate_coaching(pathology: str, features: dict = None, evidence: dict = None) -> str:
    """
    Generate a coaching message for the detected pathology.
    
    Grounded in actual feature data — no hallucination.
    """
    base_msg = COACHING_TEMPLATES.get(pathology, COACHING_TEMPLATES["none"])

    # Add specific data points if available
    if features:
        addendum = _generate_data_addendum(pathology, features)
        if addendum:
            base_msg += " " + addendum

    return base_msg


def _generate_data_addendum(pathology: str, features: dict) -> str:
    """Generate data-specific addendum for coaching message."""
    parts = []

    if pathology == "revenge_trading":
        rc = features.get("revenge_count", 0)
        if rc > 0:
            parts.append(f"In your recent sessions, {rc} trades were flagged as revenge trades.")

    elif pathology == "overtrading":
        avg = features.get("avg_trades_per_session", 0)
        if avg > 0:
            parts.append(f"You're averaging {avg:.0f} trades per session.")

    elif pathology == "plan_non_adherence":
        pa = features.get("plan_avg", 0)
        if pa > 0:
            parts.append(f"Your average plan adherence score is {pa:.1f} out of 5.")

    elif pathology == "session_tilt":
        tilt = features.get("avg_tilt_score", 0)
        if tilt > 0:
            parts.append(f"Your win rate drops by {tilt*100:.0f}% from session start to end.")

    return " ".join(parts)
