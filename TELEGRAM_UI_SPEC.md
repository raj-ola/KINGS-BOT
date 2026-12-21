# KINGS Telegram UI and integration specification

This document defines the Telegram interface implemented by KINGS V1.2 and the
contract required to duplicate it for another bot or backend.

## 1. Product boundary

Telegram is an authenticated operator console and notification surface. It is
not an exchange terminal and it is not a separate web frontend.

The UI consists of:

- Bot commands for opening the dashboard, help, manual fill logging, trade
  event logging, and monthly review.
- An inline-keyboard dashboard whose buttons edit one existing message.
- Rich Message HTML when supported, with ordinary Telegram HTML as fallback.
- Signal, lifecycle, hourly review, and confirmed-trade notifications.

The backend must never claim that a market-price touch was a fill. KINGS never
places, edits, or cancels exchange orders. All execution records originate
from an explicit user command or an authenticated admin API request.

## 2. Configuration contract

Required settings for the Telegram adapter:

| Setting | Meaning | Current default |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | Bot API credential; keep secret | empty / disabled |
| `TELEGRAM_CHAT_ID` | The only chat allowed to use the console | empty / disabled |
| `TELEGRAM_UPDATES_MODE` | `polling` or `webhook` | `polling` |
| `TELEGRAM_WEBHOOK_SECRET` | Required for webhook mode | empty |

The bot is disabled when the token or chat ID is missing.

Polling uses `getUpdates` with `callback_query` and `message` updates. It first
checks `getWebhookInfo`; if Telegram has a webhook configured, polling stops.
Webhook mode accepts `POST /telegram/webhook` only when the
`X-Telegram-Bot-Api-Secret-Token` header matches the configured secret.

The token must never appear in logs, error messages, URLs returned to users, or
source control. HTTP transport logs must not log Telegram request URLs.

## 3. Command menu and command router

### 3.1 Commands currently accepted

The current code accepts these commands. It does **not** currently call
`setMyCommands`; a duplicate should register the same list with Bot API during
startup so Telegram clients show a command menu.

| Command | Arguments | Result |
|---|---|---|
| `/start` | none | Sends the main dashboard |
| `/dashboard` | none | Sends the main dashboard |
| `/help` | none | Sends manual logging instructions |
| `/take` | `signal_id actual_fill_price filled_quantity` | Records a user-confirmed entry |
| `/event` | `trade_id event_type actual_price [quantity]` | Records a user-confirmed trade event |
| `/monthly` | `YYYY-MM` | Sends a copyable monthly strategy review |

Recommended Bot API command registration:

```json
[
  {"command":"start", "description":"Open the KINGS dashboard"},
  {"command":"dashboard", "description":"Open the KINGS dashboard"},
  {"command":"help", "description":"Show commands and logging rules"},
  {"command":"take", "description":"Log a confirmed entry fill"},
  {"command":"event", "description":"Log a confirmed trade event"},
  {"command":"monthly", "description":"Show a monthly strategy review"}
]
```

Command parsing rules:

1. Read the first whitespace-delimited token.
2. Remove a Telegram bot suffix, so `/dashboard@my_bot` behaves as
   `/dashboard`.
3. Preserve the remaining tokens exactly for command validation.
4. Ignore raw non-command text and unknown commands; do not treat conversation
   text as an execution instruction.
5. Use plain text for command replies. A command reply must not silently place
   an order or mutate an exchange account.

### 3.2 `/help`

The help response must explain that manual trade logging places no order and
must include these examples:

```text
/take <signal_id> <actual_fill_price> <filled_quantity>
/event <trade_id> <event_type> <actual_price> [quantity]
/monthly YYYY-MM
```

It must explicitly state that actual fills are required and a market-price
touch is not a confirmed trade.

### 3.3 `/take`

Syntax:

```text
/take <signal_id> <actual_fill_price> <filled_quantity>
```

Validation and behavior:

- Exactly four tokens are required, including `/take`.
- `signal_id` is an integer.
- Price and quantity are finite positive numbers.
- The signal must exist.
- The adapter copies symbol, side, stop, and targets from the signal payload.
- The new trade is `OPEN` and is linked to `source_signal_id`.
- If an open trade already references that signal, do not create another one;
  tell the operator to use `/event`.
- Record the initial `USER_CONFIRMED_FILL` event.
- Notify with `USER-CONFIRMED ACTIVATION` and compact dashboard buttons.

The response must say that KINGS did not place an exchange order.

Current implementation note: `/take` checks that the signal exists and that no
open trade is already linked to it. Domain validation is ultimately performed
by the store's trade validator.

### 3.4 `/event`

Syntax:

```text
/event <trade_id> <event_type> <actual_price> [quantity]
```

Exactly four or five tokens are accepted. The event type is upper-cased before
validation.

Allowed event types:

```text
PARTIAL_EXIT_CONFIRMED
TP1_PARTIAL_CONFIRMED
TP2_PARTIAL_CONFIRMED
TP3_PARTIAL_CONFIRMED
STOP_CONFIRMED
STRUCTURAL_SL_CONFIRMED
BREAKEVEN_STOP_CONFIRMED
TP1_CONFIRMED
TP2_CONFIRMED
TP3_CONFIRMED
FULL_TP_CONFIRMED
CLOSED
STOP_REVISED
BREAKEVEN_PROTECTION_SET
```

Rules:

- `trade_id` is an integer and must identify an open trade.
- `actual_price` is required and must be finite and positive.
- A partial exit requires both price and quantity.
- A partial exit quantity must be positive and less than the remaining
  quantity; a full-position close must use a closure event instead.
- `STOP_REVISED` requires the new stop price.
- `BREAKEVEN_PROTECTION_SET` requires a price equal to the confirmed entry.
- A closed trade cannot receive another event.
- The event is persisted before the Telegram confirmation is sent.
- Send `CONFIRMED TRADE UPDATE` with the trade ID, event, price, quantity when
  supplied, and final outcome when the trade closes.

Outcome mapping:

- `TP1_CONFIRMED`, `TP2_CONFIRMED`, `TP3_CONFIRMED`, `FULL_TP_CONFIRMED` =>
  `WIN`.
- `BREAKEVEN_STOP_CONFIRMED` => `BREAKEVEN`, subject to accumulated P&L.
- `STOP_CONFIRMED`, `STRUCTURAL_SL_CONFIRMED` => `LOSS`.
- `CLOSED` => classified from the confirmed exit price when available.

### 3.5 `/monthly`

Syntax:

```text
/monthly YYYY-MM
```

The argument must match `\d{4}-(0[1-9]|1[0-2])`. The report contains:

- Confirmed closed trades only: sample, wins, losses, breakeven, win rate.
- Gross expectancy in R, gross profit factor, max drawdown, gross P&L.
- Invalidated and expired opportunities separately from trades.
- Observed entry touches explicitly labeled as observations, not fills.
- Breakdowns by engine, symbol, and side when the sample is large enough.
- Pattern candidates with losses retained in the sample.
- Possible edge-decay review flags.
- A warning that gross metrics exclude fees and do not change strategy rules.

## 4. Dashboard frontend

### 4.1 Navigation model

The dashboard is an in-place single-message application. A callback button:

1. Sends `answerCallbackQuery` immediately.
2. Validates the callback and authorized chat.
3. Reads fresh data from the store.
4. Calls `editMessageText` on the existing dashboard message.
5. Re-attaches the full dashboard keyboard.

Callback data is deliberately short and must be no more than 64 UTF-8 bytes.
The only valid namespace is `dash:<section>`.

### 4.2 Full dashboard keyboard

The full keyboard is four rows of two buttons:

| Label | Callback | View |
|---|---|---|
| MAIN DASHBOARD | `dash:main` | Main counts and instructions |
| OPEN TRADES | `dash:open` | User-confirmed open positions |
| ACTIVE SIGNALS | `dash:active` | Active and watching opportunities |
| TRADE HISTORY | `dash:history` | Closed confirmed trades |
| PERFORMANCE | `dash:performance` | Overall and dimension breakdowns |
| ENGINE PERFORMANCE | `dash:engines` | Results grouped by engine |
| EDGE REVIEW | `dash:edge` | Confirmed-trade edge review |
| SIGNAL HISTORY | `dash:signals` | Recent signal lifecycle events |

Button styles are presentation metadata only:

- `primary`: navigation/emphasis.
- `success`: open trades or positive performance emphasis.

If the target Telegram implementation rejects the nonstandard `style` field,
retry the same keyboard with `style` removed. Callback data must remain
unchanged.

### 4.3 Compact keyboard

Notifications use one row:

```text
DASHBOARD -> dash:main
OPEN TRADES -> dash:open
PERFORMANCE -> dash:performance
```

### 4.4 View contracts

All lists are intentionally bounded to keep Telegram messages readable.

#### Main dashboard

Show:

- Open trade count.
- Active signal count (`ACTIVE` and `WATCHING`).
- Confirmed closed trade outcomes.
- Resolved opportunities, including invalidated and expired opportunities.
- Confirmed trade count.
- The rule that signal observations never imply an exchange fill.
- The `/take`, `/event`, and `/help` usage hint.

#### Open trades

Show up to 12 newest open trades. Each row contains trade ID, symbol, side,
entry, structural stop, and remaining quantity. Empty state:
`No user-confirmed open trades.`

#### Active signals

Show up to 12 newest canonical signals whose lifecycle is `ACTIVE` or
`WATCHING`. Each row contains signal ID, symbol, side, lifecycle status, entry
zone, stop, and up to three targets. Empty state:
`No active signal opportunities.`

#### Trade history

Show up to 12 newest closed trades. Each row contains trade ID, symbol, side,
status, outcome, and gross P&L. Empty state:
`No confirmed closed trades.`

#### Performance

Show confirmed-trade win/loss/breakeven rates, invalid/expired opportunity
rate, confirmed/open/closed counts, partial exits, gross P&L, and the explicit
statement that net P&L is unavailable when fees are not recorded. Include
breakdowns by symbol, side, and method.

Never calculate a win rate with zero confirmed outcomes; show an unavailable
message instead.

#### Engine performance

Show each engine's confirmed outcome denominator, W/L/BE counts and rates, and
invalid opportunity count/rate. Empty state:
`No resolved engine outcomes yet.`

#### Edge review

Show confirmed closed-trade sample, gross expectancy, max drawdown, win rate,
pattern observations, candidate threshold, and recent decay flags. State that
losses remain included, fees are excluded, and no strategy rule changes happen
automatically.

#### Signal history

Show up to 15 recent signal lifecycle events, with signal ID, symbol, side,
event type, status, revision, generation, and creation time. Empty state:
`No signal lifecycle history recorded.`

## 5. Notification message types

Every notification has a plain/legacy rendering and, when supported, a Rich
Message rendering. Escape dynamic values before inserting them into HTML.
Numbers should be finite and formatted without unnecessary trailing zeros.

### 5.1 Actionable signal

The signal card contains:

- Event label, side, symbol, timeframe, method, and grade.
- Lifecycle status, signal ID, revision, and generation.
- Entry zone, POI anchor, structural stop, up to three targets, and gross R:R.
- Setup rationale, liquidity status, and provider consensus.
- Optional EMA trend alignment.
- Performance context.
- The invariant footer: `Manual execution only. No exchange order was placed.`

Entry state rules when a reference price is available:

- Price inside the zone => `PRICE IN ENTRY ZONE`; ask the user to confirm an
  actual fill manually.
- Long above the zone or short below the zone => `WAIT FOR ENTRY ZONE`; do not
  chase.
- Price has passed through the zone => `PRICE THROUGH ENTRY ZONE`; wait for a
  fresh reassessment.

### 5.2 Lifecycle notification

Supported semantic labels include entry approaching, observed entry-zone touch,
observed TP touch, observed stop touch, invalidated, and expired.

The message must label price touches as observations. For invalidated or
expired opportunities it should tell the operator to cancel any manually
placed pending limit because KINGS cannot see or change exchange orders.

### 5.3 Hourly opportunity review

The review is generated after a completed scan and split into chunks of at most
six opportunities. It contains the review timestamp, scan status, signal ID,
revision/generation, current price, entry zone, price state, structural stop,
TP1, and manual instruction.

If scan status is partial, say the review is incomplete. If fresh data is not
available, say that entry timing cannot be checked and stale pending orders
must not be relied on. A `WATCHING` setup is not currently requalified and
should be manually reviewed/cancelled if a pending order exists.

### 5.4 Confirmed trade lifecycle

Activation messages show `USER-CONFIRMED ACTIVATION`. Later messages show
`CONFIRMED TRADE UPDATE`. Include trade ID, symbol, side, status, event, price,
quantity where applicable, final outcome, and notes.

## 6. Security and authorization rules

There are two separate authorization checks:

### Dashboard and callbacks

- The incoming chat ID must equal `TELEGRAM_CHAT_ID`.
- Bot token and configured chat ID must both be present.
- A callback must contain a message chat ID and message ID.
- Callback data must be `dash:<known-section>`.
- Reject unknown namespaces and sections with a callback answer; do not edit.

### Manual trade commands

Commands that mutate trade records require all of the following:

- Chat type is `private`.
- Chat ID equals `TELEGRAM_CHAT_ID`.
- Sender ID equals the chat ID.

Unauthorized commands must not send a success reply and must not mutate the
store. In group chats, `/take`, `/event`, `/help`, and `/monthly` are rejected
by the current implementation; preserve this behavior unless authorization is
redesigned explicitly.

Webhook authentication is independent of chat authorization: use both checks.

## 7. Delivery, fallback, deduplication, and retention

### Delivery

For Rich Message-capable deployments:

1. Try `sendRichMessage` with `{chat_id, rich_message: {html}}`.
2. If the method is unavailable, fall back to `sendMessage` with HTML and an
   inline keyboard.
3. If a keyboard style field is rejected, retry once without styles.

Dashboard edits follow the same Rich/legacy fallback using `editMessageText`.
Treat Telegram's `message is not modified` response as success.

### Dedupe

Persist a notification dedupe key before delivery and mark it `SENT` or
`FAILED` afterward. Repeated scans or webhook retries must not duplicate an
already sent signal/lifecycle/trade message. Inbound polling updates are also
deduplicated by `update_id` and bounded retention.

Recommended key shapes used by KINGS:

```text
signal-lifecycle:<signal_id>:<generation>:<revision>:<event_type>
market-touch:<owner_type>:<owner_id>:<generation>:<event_type>
hourly-opportunity-review:<hour>:<symbols>:part-<n>-of-<total>
trade:<trade_id>:USER_CONFIRMED_FILL
trade:<trade_id>:event:<event_id>
```

### Retention

Only transient review/lifecycle messages are scheduled for deletion:

- `HOURLY_OPPORTUNITY_REVIEW`
- `OPPORTUNITY_EXPIRED`
- `ENTRY_ZONE_TOUCHED`
- `ENTRY_APPROACHING`

Default policy is deletion 24 hours after delivery. When a new hourly review
arrives, earlier hourly reviews in the same chat are moved to deletion five
minutes later. Deletion failures retry, but stop before Telegram's practical
48-hour bot deletion limit. Actionable signals, confirmed trade messages, and
dashboard messages are not transient-retention messages. Structured records in
SQLite remain available for audit.

## 8. Store/service interface for duplication

The Telegram adapter should depend on a narrow service interface rather than
on SQLite directly:

```text
performance() -> aggregate statistics with `by` breakdowns
recent_signals(limit) -> signal rows
active_signals(symbols=None) -> active/watching signal rows
get_signal(signal_id) -> signal row or None
recent_signal_events(limit) -> lifecycle rows
trades(open_only=False) -> trade rows
add_trade(data) -> trade_id
event(trade_id, event_type, price, quantity, notes) -> event_id
trade_events(trade_id) -> event rows
edge_report(month=None) -> edge report
monthly_opportunity_summary(month) -> invalidated/expired counts
```

Minimum signal row:

```json
{
  "id": 123,
  "symbol": "AAVEUSDT",
  "side": "SHORT",
  "method": "4H_BREAKDOWN_RETEST",
  "lifecycle_status": "ACTIVE",
  "payload": {
    "entry_low": 86.0,
    "entry_high": 86.5,
    "stop": 87.5,
    "targets": [82.0, 80.0, 78.0],
    "setup_level": 86.25,
    "rationale": "...",
    "grade": "RULE-QUALIFIED",
    "engine": "4H"
  }
}
```

Minimum trade row:

```json
{
  "id": 12,
  "symbol": "AAVEUSDT",
  "side": "SHORT",
  "entry_price": 86.3,
  "quantity": 0.42,
  "remaining_quantity": 0.42,
  "stop_price": 87.5,
  "status": "OPEN",
  "source_signal_id": 123,
  "outcome": null,
  "realized_pnl": 0
}
```

Minimum performance keys:

```text
trade_outcomes, opportunities, wins, losses, breakeven,
win_rate, loss_rate, breakeven_rate, invalid, invalidated, expired,
confirmed_trades, open_positions, closed_positions, partial_exits,
realized_gross_pnl, by
```

## 9. Rendering rules

- Escape all dynamic strings with HTML escaping; never concatenate untrusted
  values into raw markup.
- Keep Rich Message and legacy output semantically identical.
- Use headings for sections, short rows for records, and explicit empty states.
- Bound records to 12 for dashboard lists, 15 for signal history, and 6 per
  hourly-review chunk.
- Use `unavailable` for missing numeric data rather than inventing zero.
- Do not show net P&L unless fees and costs are actually available.
- Separate confirmed trades from invalidated/expired opportunities in every
  metric and report.
- Include manual-execution disclaimers on signal and trade notifications.

## 10. Duplicate-bot implementation checklist

1. Create a Telegram Bot API transport with timeout, safe logging, Rich/HTML
   fallback, and style stripping.
2. Add configuration for token, authorized chat, update mode, and webhook
   secret.
3. Register the six command-menu entries with `setMyCommands`.
4. Implement the command parser and private-chat authorization.
5. Implement the `dash:<section>` callback router and all eight views.
6. Implement the store/service interface above.
7. Implement `/take` and `/event` with transaction-safe validation.
8. Implement signal, lifecycle, hourly-review, and trade-event renderers.
9. Add notification and inbound-update deduplication.
10. Add transient-message retention only for the four allowed categories.
11. Add tests for unauthorized chat, group command rejection, duplicate `/take`,
    invalid event types, partial-exit quantity rules, unknown callbacks,
    Rich fallback, style fallback, update dedupe, and empty dashboard states.
12. Verify the integration in this order: `/live`, Telegram delivery, `/start`,
    every dashboard button, `/help`, a test `/take` against a test signal, a
    partial `/event`, a closing `/event`, and `/monthly`.

## 11. Current implementation gaps to preserve or consciously change

- There is no current `setMyCommands` call; the command menu must be added for
  a polished duplicate.
- There is no separate web frontend; the inline dashboard is the frontend.
- Dashboard lists have no pagination or per-record action buttons.
- The current `/take` flow accepts an existing signal regardless of its current
  lifecycle state; a stricter duplicate may require `ACTIVE`/`WATCHING`, but
  that is a behavior change and should be documented.
- Dashboard `/start` and `/dashboard` are authorized by chat ID; manual
  commands additionally require a private chat and sender/chat identity.
- The Rich Message methods and button `style` field require a compatibility
  fallback for ordinary Telegram Bot API deployments.

