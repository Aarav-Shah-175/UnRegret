# Worthiness Engine Formulas & Rules (`engine/`)

All numeric calculations in UnRegret live in the pure-Python `engine/` package (zero Django imports) so that numbers are deterministic, transparent, and never invented by an LLM.

## 1. Utilization
$$\text{utilization} = \min\!\left(\frac{\text{actual\_uses}}{\text{promised\_uses}},\; 1.5\right)$$

- **Default cap:** `1.5` (configurable via `EngineThresholds.utilization_cap`).
- **Undefined / "Not sure yet" promise:** When `promised_uses` is `None` or `<= 0`, utilization is `None` (displayed as *"Promise not set yet"* instead of fabricating a percentage).

## 2. Cost per Use
$$\text{cost\_per\_use} = \frac{\text{price\_per\_cycle}}{\max(\text{actual\_uses},\; 1)}$$

- Rounded half-up to 2 decimal places (`Decimal`).
- Dividing by `max(actual_uses, 1)` avoids division by zero when a user has 0 uses so far (showing the full cycle cost as the current single-use cost).

## 3. Optimism Multiplier & Minimum-Data Rule
$$\text{optimism\_multiplier} = \frac{1}{N}\sum_{i=1}^{N} \frac{\text{actual}_i}{\text{promised}_i}$$

- **Minimum data rule:** Requires at least `3` past/tracked commitments with valid promises (`min_data_points = 3`, configurable).
- When `N < 3`, the engine never claims a behavioral pattern and reports `"Too early to tell"`.
- A multiplier `< 1.0` gently reflects tending to over-estimate usage; `>= 1.0` reflects meeting or exceeding plans.

## 4. Regret Window Alerts
When a commitment has a `cancel_deadline`:
- $\text{days\_left} = (\text{cancel\_deadline} - \text{today}).\text{days}$
- **Default alert checkpoints:** `30`, `14`, `7`, and `1` days before `cancel_deadline` (configurable via `alert_days`).
- Each alert carries `days_left`, the matched checkpoint or active urgency tier (`critical` `<=1d`, `urgent` `<=7d`, `soon` `<=14d`, `heads_up` `<=30d`), and the user's current utilization.
- Deadlines in the past (`days_left < 0`) or more than 30 days away do not trigger an active regret-window alert.

## 5. Role Adjustments (Thresholds & Tone Only — Never Math)
Roles adjust renewal utilization thresholds and copy tone transparently while keeping every formula identical:

| Role | Renewal Utilization Threshold | Budget Sensitivity | Extra UI Behavior |
| :--- | :--- | :--- | :--- |
| **Student** | `< 50%` (`0.50`) | Strict | Suggests checking cheaper or student plans |
| **Employee** | `< 40%` (`0.40`) | Default | Balanced defaults |
| **Business owner** | `< 40%` (`0.40`) | Default | Separates Personal vs Business views; never gives tax advice |
| **Other** | `< 40%` (`0.40`) | Default | Standard calm defaults |

## 6. Worth Score, Cost Score & User Rating (Phase 4)
$$w = 0.5 \cdot \min(\text{utilization},\; 1.0) + 0.3 \cdot \text{cost\_score} + 0.2 \cdot \text{rating\_norm}$$

- **Cost-per-use score (`cost_score`):** Compares `cost_per_use` against `baseline` using $\frac{\text{baseline}}{\text{baseline} + \text{cost\_per\_use}}$ (yielding `1.0` at free cost and `0.5` at parity). `baseline` uses the median of the user's own history in that category when available; otherwise it uses a clearly labeled currency generic baseline (e.g. `₹200` / `$5`).
- **User rating (`rating_norm`):** Optional 1–5 rating normalized via $\frac{\text{rating} - 1}{4}$; defaults to `0.5` when the user has not rated the item yet.
- **Unset promise:** When `utilization` is `None`, the utilization component defaults to neutral `0.5` and marks `data_thin = True`.
- **Verdicts:** `Worth it` ($w \ge 0.65$), `Okay` ($0.40 \le w < 0.65$ or below threshold with okay rating), `Regret` ($w < 0.40$ or significantly under role utilization threshold).

## 7. Budget Allocation Share
$$\text{raw\_share}_i = B \cdot \frac{p_i \cdot (0.5 + w_i)}{\sum_j p_j \cdot (0.5 + w_j)}$$

- $p_i \in [1, 5]$ is the user's own preference weight (default `3`), $w_i \in [0, 1]$ is the computed worth score, and $B$ is the user's discretionary budget.
- Each suggested share is capped at the item's actual monthly cost: $\text{share}_i = \min(\text{raw\_share}_i,\; \text{cost}_i)$.
- Any unallocated remainder is reported as **leftover breathing room**.
- Neutrality: categories never carry hardcoded biases; if fewer than 3 active items exist or goals are incomplete, the UI states that the split is a light starting point.

## 8. Renewal Recommendations
- **`Renew`:** Utilization meets or exceeds the user's role threshold (`50%` Student, `40%` Employee/Business/Other) and worth score $\ge 0.55$.
- **`Downgrade`:** Light-to-moderate usage (`15%` up to role threshold) where a smaller tier fits better.
- **`Pause`:** Rare usage (`> 0` uses, `< 15%` utilization) or unconfigured item near deadline worth pausing to test demand.
- **`Cancel`:** Zero recent usage with deadline/low worth, or very low worth (`< 0.35`) when under threshold — guidance only with manual steps, never auto-cancel.
