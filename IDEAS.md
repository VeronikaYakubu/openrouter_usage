# Ideas for later

Nobody is working on these yet. Pick one you like, open an issue so that others know, and follow [CONTRIBUTING.md](CONTRIBUTING.md). New ideas are welcome: add them here.

## Good first tasks

- **Average cost per run name:** show several runs with the same name as one line, with how many runs there were and the average cost. That makes it easy to compare models or prompts.
- **Undo for deleted runs:** deleting is final today. Copy `data/runs.csv` to a backup file before each deletion, and add a "restore" button. Restoring should add the missing runs back, so that runs finished after the deletion are not lost.
- **Download the runs** as a file for Excel.
- **Search or filter** the list of runs.
- **Your own warning level:** choose when the top-up flag appears, for example at 70% used. Today it is fixed at 80%.
- **Light theme** as an alternative to the dark one.

## Medium

- **Daily budget:** "You can spend $0.11 a day until the course ends", with a hint when today is above it.
- **Notes and tags for a run:** which model, how many questions. The app could then show the cost per question.
- **Two runs side by side:** cost, duration and the difference in percent.
- **Longer history:** choose 14 days, 30 days or the whole course for the daily chart.
- **Notification on your computer** when a run gets expensive or a top-up is needed.

## Bigger

- **Price calculator:** pick a model and a number of questions, and see the expected cost before you start. OpenRouter publishes its model prices.
- **Measure a run from Python:** a small helper for other projects, so that nobody has to press Start and Stop. `runs.py` already works without the page.
- **Several keys on one page**, for example one per project. Each log row already carries a fingerprint of its key.

## Decided against

- **A shared page with everyone's spending:** everyone should see only their own. It would also need a server and logins.
