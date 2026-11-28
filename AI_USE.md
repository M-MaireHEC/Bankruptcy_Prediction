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
| 2 | 2026-11-28 19:54 | 🐛 Debugging | `vx.io.write()` fails on a type error: path must be a `str`, not `pathlib.Path` |
| 3 | 2026-11-28 19:56 | 🐛 Debugging | User confirmed the cause: `vx.io.write()` doesn't accept a `Path` |
| 4 | 2026-11-28 19:57 | 💡 Opinion / Advice | What can compress the data further than Parquet |
| 5 | 2026-11-28 20:02 | 🐛 Debugging | `BYTE_STREAM_SPLIT` error: apply it only to the float columns |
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

### #2 · 2026-11-28 19:54 · 🐛 Debugging

**Query**
> According to documentation I can pass a polars dataframe to then try to create a vortex file using vx.io.wite() as in here. Why fail in a str type ? https://docs.vortex.dev/user-guide/polars

**Answer**
- Read the docs. The Polars guide writes a **PyArrow table**, not a Polars DataFrame, to Vortex. The API reference gives `vortex.io.write(iter, path, *, store=None, edition=None)`, where `iter` is a `vortex.Array`, `ArrayIterator`, `pyarrow.Table` or `RecordBatchReader`, and `path` is a **`str`**.
- In `Support_Files/Ressources/Compression.py` the data is already converted with `df.to_arrow()`. The str-type error comes from the path: `CLEAN_DATA_DIR/"master.vortex"` is a `pathlib.Path`.
- Fix: `vx.io.write(df.to_arrow(), str(CLEAN_DATA_DIR / "master.vortex"))`.
- The user stopped the local reproduction (vortex 0.95.0, polars 2.2.0, pyarrow 26.0.1 in `venv`) before it finished.

**Files changed:** None

### #3 · 2026-11-28 19:56 · 🐛 Debugging

**Query**
> ok found out that you cannot pass a path

**Answer**
- Confirmed: the `path` argument of `vx.io.write()` only accepts a `str`, so wrap the `Path` with `str(...)`. The Polars DataFrame still needs `.to_arrow()` first.

**Files changed:** None

### #4 · 2026-11-28 19:57 · 💡 Opinion / Advice

**Query**
> is there anything that can compress further than a parquet ?

**Answer**
- Checked `master.parquet` from its metadata only: 707 MB, 3.18 M rows, about 400 columns, almost all `float64` inside structs, already compressed with zstd.
- Short answer: switching format matters less than tuning the data and the Parquet settings.
- Options, roughly in order of likely gain:
  - Sort the rows by firm, then date.
  - Change `float64` to `float32` (lossy).
  - Use the byte-stream-split encoding for floats.
  - Raise the zstd level to 22, or use brotli 11.
  - Vortex may come out smaller for decimal-like doubles because of its ALP encoding, and it is faster to scan.
- Not worth it: ORC, Feather or Arrow IPC; re-compressing the Parquet file with 7z or xz; extreme compressors such as cmix or zpaq.
- No benchmark was run: actual savings on this file still need to be measured.

**Files changed:** None

### #5 · 2026-11-28 20:02 · 🐛 Debugging

**Query**
> I assume that it does not allow for Strings as the Permno do have some strings in it . OSError: BYTE_STREAM_SPLIT only supports FLOAT, DOUBLE, INT32, INT64 and FIXED_LEN_BYTE_ARRAY

**Answer**
- Correct that strings aren't supported. But in `master.parquet`, `PERMNO` is `int64`.
- `use_byte_stream_split=True` applies the encoding to every column. The write fails on the string fields (`INFO.TICKER`, `INFO.COMPANY_NAME`, `INFO.EXCHANGE`, `MARKET.DELIST_*`) and would also fail on the 3 bool columns.
- Fix: pass a list of the 377 float column paths, written with dots for struct fields such as `INFO.PRICE`. Also pass `use_dictionary=` the list of all other columns; otherwise Parquet keeps dictionary encoding on the floats and never uses byte-stream-split.
- Tested on a small table in pyarrow 26: floats end up `BYTE_STREAM_SPLIT`, the rest keep dictionary, and the data reads back unchanged.
- Caveat: with dictionary off, repeated values (forward-filled fundamentals) may compress worse. Compare file sizes.

**Files changed:** None
