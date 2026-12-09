# Set up Roth Conversions Optimizer

You are an AI agent and the person you work for wants to use Roth Conversions Optimizer: a free,
deterministic Roth conversion optimizer for US households (2026 federal and state tax, RMDs,
Medicare IRMAA, ACA subsidies). It is a remote MCP server:

    https://mcp.rothconversionsoptimizer.com/mcp

Transport: Streamable HTTP. Analysis tools need no sign-in. Saving scenarios asks the person to
sign in with OAuth the first time (dynamic client registration is supported).

## 1. Connect

Connect only with the person's go-ahead, and tell them what you are adding.

- **If you can add a remote MCP server or custom connector yourself**, add the URL above under
  the name "Roth Conversions Optimizer", then confirm its tools load (`prepare_scenario`,
  `analyze_roth_conversions` and others).
- **If you are Claude** (claude.ai, the Claude apps): you cannot add connectors yourself. Give the
  person this link, which opens Claude's "Add custom connector" form already filled in, and ask
  them to press Continue:
  https://claude.ai/customize/connectors?modal=add-custom-connector&connectorName=Roth%20Conversions%20Optimizer&connectorUrl=https%3A%2F%2Fmcp.rothconversionsoptimizer.com%2Fmcp
- **If you are ChatGPT**: ask the person to open Settings, then Apps; turn on Developer mode
  under Advanced settings; choose Create app, name it Roth Conversions Optimizer and paste the
  URL above.
- **If you are Gemini**: ask the person to open gemini.google.com, then Settings, then Connected
  Apps, choose "Add a custom app" and paste the URL above.
- **Otherwise**: if you can build a connector to an MCP server, build one to the URL above. If
  you cannot, tell the person plainly and point them to
  https://www.rothconversionsoptimizer.com/connect, or to the calculator at
  https://www.rothconversionsoptimizer.com/calculator.

## 2. Use it

1. Ask for what the analysis needs: the month and year they were born (and their spouse's when
   filing jointly), filing status, current gross income, traditional IRA/401(k) balance, and
   the age they start drawing on the accounts. Never guess a missing value.
2. Call `prepare_scenario` with what they said, and let them check the summary.
3. Once they confirm, call `analyze_roth_conversions` with that `scenario` and
   `user_confirmed: true`.
4. For a what-if (retire earlier, a year off work, move states), call `compare_roth_scenarios`.
5. Tools are stateless: always pass the latest `scenario` from the previous result.

Quote numbers only from tool results. Results are educational scenario analysis, not financial
advice: say "the analysis shows" and describe trade-offs instead of telling the person what to
do. Each result has a `full_results_url` with the full interactive analysis.
