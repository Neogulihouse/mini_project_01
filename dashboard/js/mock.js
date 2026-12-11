export const MOCK = {
  summary: { week_alerts: 35, week_alerts_delta_pct: 40, blocked_users: 9, blocked_users_delta: 9, false_positive_rate: 16, false_positive_delta_pp: -4, sla_rate: 94, sla_target: 95 },
  markets: [
    { market: "KRW-BTC", name: "비트코인", trade_price: 64258000, prev_closing_price: 62963000, signed_change_rate: 0.0206, stage: "normal" },
    { market: "KRW-ETH", name: "이더리움", trade_price: 1788000, prev_closing_price: 1965000, signed_change_rate: -0.0901, stage: "caution" },
    { market: "KRW-DOGE", name: "도지코인", trade_price: 0, prev_closing_price: 0, signed_change_rate: 0.2140, stage: "danger" }
  ],
  alerts: [
    { alert_id: "ALT-0042", market: "KRW-DOGE", type: "block", stage: "danger", value: "1.42%", status: "open", created_at: "2026-12-10T17:38:41+09:00" },
    { alert_id: "ALT-0041", market: "KRW-DOGE", type: "price_up", stage: "danger", value: "+21.40%", status: "checking", created_at: "2026-12-10T17:37:00+09:00" },
    { alert_id: "ALT-0039", market: "KRW-DOGE", type: "price_up", stage: "warning", value: "+15.20%", status: "done", created_at: "2026-12-10T17:31:00+09:00" },
    { alert_id: "ALT-0038", market: "KRW-ETH", type: "price_down", stage: "caution", value: "-9.01%", status: "checking", created_at: "2026-12-10T17:30:00+09:00" },
    { alert_id: "ALT-0012", market: "KRW-DOGE", type: "volume", stage: "info", value: "+38%", status: "false_positive", created_at: "2026-12-10T00:05:12+09:00" }
  ],
  daily: [ { date: "2026-12-04", count: 4 }, { date: "2026-12-05", count: 2 }, { date: "2026-12-06", count: 7 }, { date: "2026-12-07", count: 3 }, { date: "2026-12-08", count: 8 }, { date: "2026-12-09", count: 4 }, { date: "2026-12-10", count: 7 } ],
  stages: { caution: 22, warning: 8, danger: 2, volume: 3 },
  blocks: [
    { user: "user_1**", market: "KRW-DOGE", ratio_pct: 1.42, blocked_until: "2026-12-10T17:48:41+09:00" },
    { user: "user_0**", market: "KRW-DOGE", ratio_pct: 1.18, blocked_until: "2026-12-10T17:48:12+09:00" }
  ]
};
