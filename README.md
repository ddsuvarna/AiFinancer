# Life Goal Money Planner

Run the local web form from the project folder:

    uv run uvicorn main:app --host 127.0.0.1

Open http://127.0.0.1:8000. The form projects one-time and recurring expenses with monthly growth and an optional timed gift. The annual return defaults to 6%.
Use Add item inside a category to start a row. Use Add category for a new group.
Try starting savings of 1000, a monthly contribution of 100, an expense of
1500 with quantity 1, and due month 2. Set the annual return to 0% for this example. The shortfall is ₹200 in month 2, and the minimum monthly contribution is ₹166.67.
For a recurring row, enter the number of months and the price per month.
Turn off Include in forecast to keep a row visible without counting it.

The active plan and theme autosave in this browser for this local address.
When the month changes, review past payments and enter your current starting
savings before running the forecast again. To remove the saved plan and theme,
clear this local address's site data in your browser.


Choose Analyze to see the forecast first. If local Qwen is available, it adds
a short explanation tied to the calculator findings.

Run the calculator directly with:

    uv run python calculator.py 1000 100 1500 2

Use `uv add <package>` to maintain dependencies and the lockfile.
See [PHASES.md](PHASES.md) for the implementation checklist.

## Draft expenses with local Qwen

In LM Studio, load Qwen3.5-9B and start the local server in the Developer tab
on port 1234. The planner sends only the goal text to the loopback server.
Use Draft expenses to review suggestions, then add them to the plan. Fill in
missing months and confirm or exclude estimated prices before calculating.

For an existing plan, enter a request such as “Move catering to month 4”
and choose Suggest edits. The instruction and current expense rows go to the
same local server. Check the before-and-after preview and choose Apply changes.

If LM Studio shows a different model ID or local port, set LM_STUDIO_MODEL
or LM_STUDIO_PORT in the terminal before starting the planner. In PowerShell:

    $env:LM_STUDIO_MODEL = "qwen/qwen3.5-9b"
    $env:LM_STUDIO_PORT = "1234"

