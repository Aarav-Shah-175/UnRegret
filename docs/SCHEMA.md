# UnRegret Database Schema

All user-owned data is strictly scoped to `request.user` in every view and service query.

## `accounts`

### `UserProfile`
- `user`: `OneToOneField(User, CASCADE, related_name="profile")`
- `role`: `CharField` (`student` | `employee` | `business` | `other`, default `employee`)
- `monthly_budget`: `DecimalField(12, 2, null=True, blank=True)`
- `currency`: `CharField(3, default="INR")`
- `locale`: `CharField(16, default="en-IN")`
- `purposes`: `JSONField(default=list)` (subset of `track`, `advice`, `worth`)
- `check_in_frequency`: `CharField` (`daily` | `every_2_days` | `every_5_days` | `weekly` | `custom`, default `every_2_days`)
- `custom_check_in_days`: `PositiveSmallIntegerField(null=True, blank=True)`
- `quiet_hours_start`: `TimeField(default=22:00)`
- `quiet_hours_end`: `TimeField(default=08:00)`
- `age_confirmed`: `BooleanField(default=False)` — must be `True` before Gmail connection is offered
- `ask_less`: `BooleanField(default=False)` — lowers question cadence and daily prompt cap
- `email_reminders_enabled`: `BooleanField(default=True)` — enables email digest delivery outside quiet hours
- `next_reminder_at`: `DateTimeField(null=True, blank=True)` — next scheduled check-in prompt timestamp
- `onboarding_completed`: `BooleanField(default=False)`
- `onboarding_step`: `PositiveSmallIntegerField(default=1)`
- `created_at`, `updated_at`: timestamps

### `PreferenceWeight`
- `user`: `ForeignKey(User, CASCADE, related_name="preference_weights")`
- `category`: `CharField(64, blank=True)`
- `commitment`: `ForeignKey(ledger.Commitment, CASCADE, null=True, blank=True)`
- `weight`: `PositiveSmallIntegerField(default=3, validators=[1..5])`
- `updated_at`: timestamp

## `ledger`

### `Commitment`
- `user`: `ForeignKey(User, CASCADE, related_name="commitments")`
- `merchant`: `CharField(120)`
- `category`: `CharField(64, default="Other")`
- `amount`: `DecimalField(12, 2, >= 0)`
- `currency`: `CharField(3, default="INR")`
- `billing_cycle`: `CharField` (`monthly` | `yearly` | `weekly` | `quarterly` | `one_time`)
- `next_due`: `DateField(null=True, blank=True)`
- `cancel_deadline`: `DateField(null=True, blank=True)`
- `source`: `CharField` (`manual` | `gmail` | `pasted`)
- `status`: `CharField` (`active` | `ending_soon` | `renewed` | `cancelled`)
- `personal_or_business`: `CharField` (`personal` | `business`, default `personal`)
- `confirmed`: `BooleanField(default=True)` — `False` while awaiting `"Check these"` review
- `source_message_id`: `CharField(128, blank=True)`
- `sender_domain`: `CharField(128, blank=True)`
- `evidence_snippet`: `CharField(200, blank=True)` — strict 200-char limit; never full email bodies
- `cancel_url`: `URLField(blank=True)`
- `created_at`, `updated_at`: timestamps

### `PromisePlan`
- `commitment`: `OneToOneField(Commitment, CASCADE, related_name="promise_plan")`
- `promised_uses_per_month`: `PositiveSmallIntegerField(null=True, blank=True)` (`null` = "Not sure yet")
- `created_at`, `updated_at`: timestamps

### `UsageEvent`
- `commitment`: `ForeignKey(Commitment, CASCADE, related_name="usage_events")`
- `date`: `DateField()`
- `count`: `PositiveSmallIntegerField(default=1)`
- `created_at`: timestamp

## `gmail_sync`

### `GmailConnection`
- `user`: `OneToOneField(User, CASCADE, related_name="gmail_connection")`
- `encrypted_refresh_token`: `BinaryField(blank=True)` — Fernet-encrypted using `FERNET_KEY`
- `scope`: `CharField(255, blank=True)` — read-only `gmail.readonly` only
- `status`: `CharField` (`disconnected` | `connected` | `expired` | `revoked`)
- `last_sync`: `DateTimeField(null=True, blank=True)`
- `created_at`, `updated_at`: timestamps

## `reports`

### `MonthlyReview`
- `user`: `ForeignKey(User, CASCADE, related_name="monthly_reviews")`
- `commitment`: `ForeignKey(Commitment, CASCADE, related_name="monthly_reviews")`
- `month`: `DateField()` (first day of month)
- `actual_use`: `PositiveIntegerField(default=0)`
- `user_rating`: `PositiveSmallIntegerField(null=True, blank=True, validators=[1..5])`
- `verdict`: `CharField` (`worth_it` | `okay` | `regret`, blank=True)
- `renew_decision`: `CharField` (`renew` | `downgrade` | `pause` | `cancel`, blank=True)
- `created_at`, `updated_at`: timestamps
- Unique constraint: `(user, commitment, month)`

## `ai`

### `MemoryNote`
- `user`: `ForeignKey(User, CASCADE, related_name="memory_notes")`
- `kind`: `CharField` (`preference` | `goal` | `pattern` | `summary` | `custom`)
- `text`: `CharField(500)`
- `source`: `CharField(64, default="user")`
- `created_at`, `updated_at`: timestamps

### `AiNote`
- `commitment`: `ForeignKey(Commitment, CASCADE, related_name="ai_notes")`
- `text`: `TextField()`
- `facts_used`: `JSONField(default=dict)`
- `created_at`: timestamp

## `notifications`

### `PromptLog`
- `user`: `ForeignKey(User, CASCADE, related_name="prompt_logs")`
- `question_key`: `CharField(120)`
- `asked_at`: `DateTimeField(auto_now_add=True)`
- `skipped`: `BooleanField(default=False)`

### `Notification`
- `user`: `ForeignKey(User, CASCADE, related_name="notifications")`
- `kind`: `CharField` (`checkin` | `regret_window` | `renewal` | `gmail_reconnect` | `monthly_report`)
- `due_at`: `DateTimeField()`
- `sent_at`: `DateTimeField(null=True, blank=True)`
- `read_at`: `DateTimeField(null=True, blank=True)`
- `payload`: `JSONField(default=dict)`
- `idempotency_key`: `CharField(160, unique=True)`
