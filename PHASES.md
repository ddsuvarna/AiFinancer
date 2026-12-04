# Life Goal Money Planner phases

Start here when resuming work. Implement one small slice at a time. Tick it after its check passes, record the result, and update **Next slice**.

## Done

- [x] **One-expense calculator.** Run `python calculator.py 1000 100 1500 2` from the project folder. At 0% growth, the balances are 1,100, 1,200, and −200. The initial eight checks passed, including month 0, month 60, and invalid inputs.

- [x] **Local FastAPI web form.** Run uv run uvicorn main:app --host 127.0.0.1 from the project folder and open http://127.0.0.1:8000. The form calls the existing calculator and shows the month table and verdict. uv manages dependencies in pyproject.toml and uv.lock.
  - **Verified:** The HTTP checks reproduced the 200 shortfall in month 2, the month-0 on-track case, and the month-60 boundary. Month 61 and fractional cents were rejected. A form-script check verified result rendering and error feedback with the inputs still available. Interactive browser preview was unavailable.

- [x] **Editable rows.** Add, edit, enable, disable, move, and remove expenses in collapsible category tables with live item totals and category subtotals. Pydantic validates item IDs, quantities, prices, and dates. The 0% forecast handles one-time costs and monthly installments.
  - **Verified:** HTTP checks covered overlapping expenses, disabled expenses, an empty plan, recurring installments through month 60, invalid inputs, and the original one-expense API. The CLI still gives a shortfall of 200 in month 2. The editor markup and script syntax passed automated checks.

- [x] **Full forecast.** Calculate monthly compounding at an editable annual rate, defaulting to 6%. Include a timed gift, the lowest balance, and the minimum monthly contribution. Show a zero-line chart, month table, and spend buckets in rupees.
  - **Verified:** Six regression tests covered paisa-precision search, growth order, gift timing, bucket boundaries, the month-60 cap, and the original single-expense response. The browser demo reproduced the ₹200 shortfall and ₹166.67 minimum contribution at 0%.

- [x] **Saved plans.** The active plan, categories, and dark-mode preference autosave in the browser. The planner stores calendar deadlines and recalculates offsets. At rollover it asks for current starting savings and resolves past expenses and gifts, including any unpaid recurring installments as a catch-up row.
  - **Verified:** Browser checks covered a prior-month plan, an accounted-for expense, an overdue recurring installment, a rescheduled gift, and a future deadline. The updated balances were ₹1,020 and ₹1,010. Reload retained the plan, collapsed category, and dark mode. On a narrow viewport, horizontal scrolling stayed inside the expense table.

- [x] **AI draft.** Local Qwen in LM Studio returns a structured INR draft. Python validates it, retries malformed output once, and leaves unsupported due months blank. The browser previews suggestions before adding them. Fill missing dates and confirm or exclude estimated prices before calculating.
  - **Verified:** Ran all ten goal examples against Qwen3.5-9B, with follow-up checks for vague dates and one row per recurring expense. The browser verified preview, applying rows, estimate confirmation, and retaining typed text on a model error. All 16 regression tests passed.

- [x] **Conversational edits.** Local Qwen uses the current expense rows to propose additions, partial updates, or removals. Python validates the whole batch. Review before and after, then apply or cancel. The browser discards stale proposals and requires confirmation for a new AI price.
  - **Verified:** Live Qwen handled a targeted move, an ambiguous deposit, a honeymoon addition, and a multi-item edit. Browser checks covered cancellation, a stale preview, preserving unrelated fields, and price confirmation. All 22 regression tests passed.

- [x] **Analyze.** Show the Python forecast first and send the same plan snapshot for a local Qwen explanation. The server recalculates and validates the finding IDs. Python supplies the displayed figures, and the browser cancels stale results when inputs change.
  - **Verified:** Live Qwen explained on-track, shortfall, and late-gift scenarios. The figures were identical with the local model unreachable. Browser checks covered forecast-first rendering, model failure, and cancellation. All 29 regression tests passed.

## Next slice

- [ ] **Private voice.** In `static/voice.js`, require on-device recognition and a ready language pack. Start capture on user action, put the transcript in the editable input, and wait for Submit. Fall back to typing if local recognition is unavailable or permission is denied. With the pack installed, run the messy speech example offline, correct an amount, then try a spoken follow-up. Finish with one supported browser passing the full voice demo and typing working independently.

## Release checks and decisions

- Keep FastAPI and LM Studio on loopback. Keep raw audio, transcripts, and financial payloads out of app logs. In `README.md`, record local startup, tested model and browser, language-pack setup, and how to clear the saved plan.
- Display rupee amounts with Indian digit grouping in the form and forecast. Keep calculation inputs as decimal strings.
- Keep one active plan and choose one currency before drafting. Use whole-number quantities. Round monthly balances to currency precision and search in those units. Month 0 includes a contribution and has no growth. Gifts after the last enabled spend fall outside the projection. An empty schedule shows month 0 and a zero minimum contribution.
- Label every price as an assumption. Enabled rows need a valid due month and reviewed price before analysis can show a verdict. Allow unresolved rows to be disabled.
- Use Python, FastAPI, Pydantic, Uvicorn, and vanilla HTML/CSS/JS. Keep the page and styles in `static/` and the calculator and plan rules in separate Python modules. Keep regression cases under `tests/` as the slices land. Manage dependencies with uv and keep pyproject.toml and uv.lock together.
- Revisit retrieval only when prompt checklists exceed the configured context or a test shows that retrieval fixes repeated misses. Consider native tool calling if the model needs to choose among distinct app actions. Revisit Whisper if on-device browser dictation repeatedly fails in a needed browser or language and typing is insufficient. Keep Hermes integration, multi-agent workflows, vector databases, accounts, and cloud hosting deferred.
- The written rules are the baseline for parity. Confirm the target speech locale, browser, and installed LM Studio model during their respective checks. Compare rounding and month-0 behavior with the original prototype if it becomes available.

## Goal examples

Use these as draft cases. After reviewing prices and dates, reuse them for edit, forecast, and analysis checks.

1. “We’re planning a small wedding in nine months. What should we budget for?” Expect relevant categories and unreviewed prices.
2. “Wedding in month 8. Venue deposit 1,000 now. Catering for 80 guests at 35 each in month 8. No DJ.” Check quantity, unit price, month 0, and exclusion.
3. “We want a courthouse wedding and lunch for 12. Date undecided.” Check scope and unresolved due dates.
4. “I want to buy my first house in two years. I only remember the down payment.” Check month 24 and other purchase costs.
5. “House inspection 450 in month 4, deposit 15,000 in month 6, repairs 250 monthly for three months from month 7.” Check repairs in months 7–9.
6. “I want to start a home baking business. I already own an oven.” Check startup costs and omit the oven purchase.
7. “Launch my freelance business in month 2. Laptop 900 now. Software 40 per month for six months from month 2.” Check software in months 2–7.
8. “Baby due in five months. We have a crib and stroller. Add diapers monthly for 12 months from birth.” Omit owned items and review the diaper estimate.
9. “Uh, baby stuff, car seat in month three, maybe two hundred, actually two-fifty, and diapers, like sixty a month for six months from month four.” Check the correction to 250 and six payments.
10. “Open a pottery studio in month 13. Kiln 2,000 in month 12, insurance 300 in month 13, rent 500 monthly for three months from month 13.” Check the bucket boundary and overlapping spends.
