# How to add something

New features, fixes and better explanations are all welcome. Small changes are the easiest to review.

## Never share secrets

- Never put an API key in the code, a commit, an issue or a screenshot. Your key belongs only in `.env`, which Git ignores.
- Never commit the `data/` folder. It holds your own spending.
- **Did a key get out?** Tell whoever gave it to you straight away, so it can be replaced. Deleting the commit is not enough.

## Step by step

1. **Pick something.** Look at [IDEAS.md](IDEAS.md) or bring your own idea. Open an issue first, so that two people don't build the same thing.
2. **Get your own copy.** Press "Fork" on GitHub, then follow the quick start in the README with the address of your fork.
3. **Make a branch**, named after your change:
   ```
   git switch -c undo-delete
   ```
4. **Build it** in small steps, with a test for each new behaviour.
5. **Format the code.** It follows PEP 8. The first command sets the layout, the second reports what you need to fix yourself:
   ```
   uv run ruff format
   uv run ruff check
   ```
6. **Run all tests.** They need no key and no internet, and they can't change your own data:
   ```
   uv run pytest
   ```
7. **Commit and push:**
   ```
   git add <the files you changed>
   git commit -m "Add undo for deleted runs"
   git push -u origin undo-delete
   ```
8. **Open a pull request** on GitHub. Say what it does and how you tried it. The tests then run by themselves on Linux, Windows and macOS.
9. **Someone else reads it** before it is merged.

## How the code is organised

- **One job per file.** Only `usage_api.py` contacts OpenRouter, `runs.py` and `settings.py` save data, `charts.py` draws, and `app.py` puts it all on the page.
- **Every function has a docstring:** what goes in, what comes out, and what it does *not* do.
- **Comments say why**, not only what.
- **Tests never use a real key or the network.** `test_app.py` shows how to test the page with an invented answer.
- **Nothing secret on the page.** No key, no part of a key and no fingerprint, so that everyone can share screenshots.
- **Update the README** in the same pull request: the table of functions, and one line in the design log.

## Something doesn't work?

Open an issue with your system (Windows, macOS or Linux), what you did, what you expected and what happened. Check the text and the screenshot for keys first.
