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

## 6. Future Phase Extensions (Phase 4)
- **Worth score (`w`):** $0.5 \cdot \min(\text{utilization}, 1.0) + 0.3 \cdot \text{cost\_score} + 0.2 \cdot \text{user\_rating}$
- **Budget allocation share:** $\frac{p \cdot (0.5 + w)}{\sum (p \cdot (0.5 + w))}$, capped at each item's real cost.
- **Renewal actions:** `Renew`, `Downgrade`, `Pause`, `Cancel` (guidance only, never auto-cancel).
