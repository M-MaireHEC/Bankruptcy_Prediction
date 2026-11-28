# Project instructions

## AI use log (mandatory, every request)

Every request from the user gets an entry in `AI_USE.md`. Questions, opinions and one-line tasks count too. Add the entry before ending the turn. A Stop hook (`.claude/hooks/ai_use_log.py`) blocks the turn from ending until `AI_USE.md` has changed since the user's latest message.

For each request:

1. **Pick the category that fits best** from the legend at the top of `AI_USE.md`:
   🛠️ Simple Task · ✨ Feature / Implementation · 🐛 Debugging · ♻️ Refactoring · 📊 Data & Modeling · 📚 Explanation · 💡 Opinion / Advice · 🔍 Code Review · 📝 Documentation / Writing · ⚙️ Setup & Config.
   If two fit, choose the one that matches the main goal. Add a new category to the legend only when none fits.
2. **Timestamp** in local time, formatted `YYYY-MM-DD HH:MM`. Take it from the `[AI_USE log]` hook context, or run `date "+%Y-%m-%d %H:%M"`.
3. **Add an index row** directly above the `<!-- INDEX-END ... -->` line:
   `| <n> | <timestamp> | <icon> <category> | <one-line summary> |`
4. **Add a log entry** at the very end of the file:

   ```markdown
   ### #<n> · <timestamp> · <icon> <category>

   **Query**
   > <the user's message, verbatim; if it is longer than ~600 characters, condense it and say so>

   **Answer**
   <2–8 lines or bullets: what was answered or done, the key conclusion, any decision or open point.
   Summarize; don't paste long code or full answers>

   **Files changed:** `<file>`, `<file>` (or "None")
   ```
5. `<n>` is the previous entry number + 1.
6. A follow-up in the same conversation is a new request and gets a new entry.
7. Leave existing entries unchanged. You may only fix a wrong entry from the current turn.
