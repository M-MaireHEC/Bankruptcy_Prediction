# 🤖 AI Use Log

Every request made to the AI assistant (Claude Code) in this project is logged here automatically.
Each entry has a **date & time**, a **category**, the **query**, a **summary of the answer** and the **files changed**.
The index gives a quick overview; the full entries are in the log below it, oldest first.

## Categories

| Icon | Category | Used for |
|:---:|---|---|
| 🛠️ | Simple Task | Small, well-defined edits, renames, commands |
| ✨ | Feature / Implementation | Writing new code or functionality |
| 🐛 | Debugging | Finding and fixing errors or unexpected behaviour |
| ♻️ | Refactoring | Restructuring or cleaning code without changing what it does |
| 📊 | Data & Modeling | Data exploration, preprocessing, ML models, evaluation, plots |
| 📚 | Explanation | Understanding a concept, a piece of code or an error |
| 💡 | Opinion / Advice | Recommendations, design choices, trade-offs |
| 🔍 | Code Review | Checking code for problems or improvements |
| 📝 | Documentation / Writing | README, report text, comments, docstrings |
| ⚙️ | Setup & Config | Environment, packages, git, IDE, AI tool configuration |

## Index

| # | Date | Category | Summary |
|---:|---|---|---|
| 1 | 2026-11-28 19:13 | ⚙️ Setup & Config | Set up automatic logging of AI use to this file |
<!-- INDEX-END: add new index rows directly above this line -->

---

## Log

### #1 · 2026-11-28 19:13 · ⚙️ Setup & Config

**Query**
> I want you to make it that every time I ask you something it would write in a AI_USE.md. It would automatically add to the file. I want it to be easy to read with categories. Choose everytime what category is the best. I could ask you genuine simple tasks, ask some debugging, opinions etc. Date stamp it. choose the best format. you can also add the queries and the answer. Is it clear ?

**Answer**
- Created this `AI_USE.md` with a category legend, an index table and a chronological log.
- Added the logging rules to `CLAUDE.md`, which Claude reads at the start of every session.
- Added two hooks in `.claude/settings.json`, which run `.claude/hooks/ai_use_log.py`:
  - When you send a message, the hook gives Claude the current date and time and reminds it to log the request.
  - When Claude finishes, the hook checks that `AI_USE.md` was updated. If it was not, Claude has to add the entry before it can stop.

**Files changed:** `AI_USE.md`, `CLAUDE.md`, `.claude/settings.json`, `.claude/hooks/ai_use_log.py`
