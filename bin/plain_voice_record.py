"""The insider-word record shared by the two plain-voice programs.

One SQLite file, `words.sqlite3`, in the same config folder as the
rewriter's `settings.json` (`PI_PLAIN_VOICE_CONFIG_DIR` when that
variable is set, otherwise `pi-plain-voice` under `XDG_CONFIG_HOME` or
`~/.config`). Only `plain-voice-reword` (writing, and reading marks for
its prompt) and `plain-voice-words` (reading and marking) open it.

Interface:

- `record_rewrite(originals, plain, named_words)` counts one accepted
  rewrite. A named word or term (counted once, whichever spellings
  of it the model named) that stands in the original and not in
  the plain version adds one to `reworded`, creating its record if
  needed. A word already recorded that stands in both versions adds
  one to `kept`, whether or not the model named it this time. A
  named word that is not in the original, or that stands in both
  versions without being recorded yet, counts
  for nothing. Each counted word gets the rewrite time as `last` and
  the pieces of original lines that used it prepended to its
  examples, newest rewrite first and at most three. Whether a word
  still stands is judged outside link addresses and fenced code
  blocks, which must stay exactly as written, and with the same
  capital and small letters as the model named the word in this
  rewrite. A recorded word the model did not name this time is
  judged by its recorded spelling, unless no replacement has been
  counted for it yet (its spelling is then still the one he typed
  for his mark), when capitals are ignored. When such a word is
  first counted as replaced, the model's spelling becomes the
  stored one. So "Run" and an ordinary
  "run" differ there, although they are one word in the record.
  Words in inline code count as text. The count happens in one
  `BEGIN IMMEDIATE` transaction with a one-second busy timeout, so
  two rewrites ending together are both counted instead of one
  overwriting the other.
- `list_words()` returns every item, most often reworded first. An
  item is a dict with `word`, `reworded`, `kept`, `mark` (`known`,
  `explain` or None, None being treated as explain), `last` (an ISO
  time or None) and `examples` (up to three pieces of original
  lines, newest first).
  A folder with no record yet gives an empty list and creates nothing.
- `set_mark(word, mark)` sets `known` or `explain` and returns that
  word's item, adding the word with both counts 0, no `last` and no
  examples when it is not recorded yet. Words match whatever the case
  of the letters; the first spelling seen is the one kept, except
  that a word held only from a mark takes the model's spelling when
  it is first counted as replaced.
- `marked_words()` returns `(known, explain)` display words for the
  rewriter's prompt: only the words he actually marked. A recorded
  word with no mark is not sent; the prompt already says every
  insider word not listed as known is explained, so sending the
  whole record would only grow the prompt.

A record that cannot be used raises `RecordError`. The rewriter alone
treats that gently: no marks reach its prompt and nothing is recorded,
but its plain version still goes back, because the record is a record
of the rewrite, not part of it.
"""

import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

RECORD_NAME = "words.sqlite3"
# How long a writer waits for the record when the other program holds
# it. The transaction itself takes milliseconds, so two rewrites
# ending together only wait for that, and a stuck lock costs a second
# rather than outwaiting the caller's own time limit.
BUSY_MS = 1000


class RecordError(Exception):
    """The record cannot be read or written."""


def config_folder():
    """The one config folder holding settings.json and the record."""
    config_dir = os.environ.get("PI_PLAIN_VOICE_CONFIG_DIR")
    if config_dir:
        return Path(config_dir)
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "pi-plain-voice"


def record_path():
    """The one record file for this package on this Mac."""
    return config_folder() / RECORD_NAME


def _display(word):
    """The word as shown: whitespace tidied, letters as first given."""
    return " ".join(str(word).split())


# Lone surrogates (half an emoji, cut by a caller) cannot be stored
# by SQLite at all; stored text carries the replacement character
# instead, so one such sentence cannot lose the whole count.
_SURROGATE = re.compile("[%s-%s]" % (chr(0xD800), chr(0xDFFF)))


def _db_text(text):
    """Text as stored: lone surrogates become one replacement char."""
    return _SURROGATE.sub(chr(0xFFFD), text)


def _key(word):
    """The identity of a word, whatever the case of its letters."""
    return _db_text(_display(word).casefold())


# Link addresses and fenced code blocks, defined once for both
# programs: the rewriter's check uses these same patterns for the
# addresses and blocks it guards, and the record judges whether a
# word still stands outside them. Both must stay exactly as
# written, so a word that stands only inside one of them (in an
# address's path, say) is not prose the reader reads, and counting
# it present would hide every replacement around it. Everything
# else counts as text, inline code included: a backticked term is
# how agents usually write an insider word, and inline code is not
# forced to stay as an address or a fenced block is.
LINK_ADDRESS = re.compile(r"https?://[^\s<>\"'`|{}\[\]]+|(?<=]\()[^)\s]+")
FENCE = re.compile(r"^[ \t]*(```+|~~~+).*?^[ \t]*\1[ \t]*$", re.M | re.S)

EXAMPLE_LIMIT = 200


def _matching_text(text):
    """The text judged for a word standing in it.

    Link addresses and fenced blocks are blanked out, character for
    character, so a match position in the result is the same
    position in the text it came from.
    """
    for pattern in (FENCE, LINK_ADDRESS):
        text = pattern.sub(lambda m: " " * len(m.group()), text)
    return text


def _word_match(text, term, ignore_case=False):
    """The whole word or term standing in this text, or None.

    Match is whole and letter for letter, capital and small alike:
    "Run" stands in "Run zq9" but not in an ordinary "run", and no
    word stands inside a longer word such as "running". Whitespace
    inside a term matches any run of whitespace in the text, so a
    term split across a line break still stands there. With
    ignore_case, capitals and small letters match each other; that
    is only for a kept word whose recorded spelling came from his
    mark alone, never from the model.
    """
    pattern = (r"(?<![0-9A-Za-z_])"
               + r"\s+".join(re.escape(part) for part in term.split())
               + r"(?![0-9A-Za-z_])")
    return re.search(pattern, text, re.I if ignore_case else 0)


def _contains(text, term, ignore_case=False):
    """Whether the whole word or term stands in this text."""
    return _word_match(text, term, ignore_case) is not None


def _cut_example(piece, match):
    """A piece longer than the limit, cut to it with the word inside.

    The match comes from the piece with link addresses blanked out,
    at the same positions, so the cut window taken from the piece
    itself still holds the word as written.
    """
    if len(piece) <= EXAMPLE_LIMIT:
        return piece
    start = match.start() - (EXAMPLE_LIMIT - (match.end() - match.start())) // 2
    start = max(0, min(start, len(piece) - EXAMPLE_LIMIT))
    return piece[start:start + EXAMPLE_LIMIT].strip()


def _sentences(texts, term, ignore_case=False):
    """Examples for the word from these texts, in the order met.

    An example comes from one line of a text: the line is divided
    after a full stop, question mark or exclamation mark followed
    by a space, and the piece that holds the word is the example,
    without the spaces around it. Lines are never joined, so a
    table gives its one row, short lines without punctuation give
    the line itself, and a term split across two lines gives no
    example here (it still counts, in record_rewrite). Fenced
    blocks are left out, as link addresses are when a piece is
    judged for holding the word.
    """
    found = []
    for text in texts:
        for line in FENCE.sub(" ", text).splitlines():
            for piece in re.split(r"(?<=[.!?])\s+", line):
                piece = piece.strip()
                if not piece:
                    continue
                match = _word_match(_matching_text(piece), term, ignore_case)
                if match is not None:
                    stored = _db_text(_cut_example(piece, match))
                    if stored not in found:
                        found.append(stored)
    return found


def _stamp():
    """Now, as `2027-01-01T12:34:56Z`."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _open(path):
    conn = sqlite3.connect(str(path), timeout=BUSY_MS / 1000,
                           isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = %d" % BUSY_MS)
    return conn


def _ensure_schema(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS words ("
        " word_key TEXT PRIMARY KEY,"
        " word TEXT NOT NULL,"
        " reworded INTEGER NOT NULL DEFAULT 0,"
        " kept INTEGER NOT NULL DEFAULT 0,"
        " mark TEXT CHECK (mark IS NULL OR mark IN ('known', 'explain')),"
        " last TEXT,"
        " examples TEXT NOT NULL DEFAULT '[]')")


def _run_write(work):
    """Run work(conn) in one immediate transaction, creating the record.

    No journal-mode change comes before BEGIN IMMEDIATE: switching a
    brand-new file's journal mode can answer 'database is locked' at
    once, without waiting for the busy timeout, while the other
    rewrite is opening the same new file. The transaction lock is
    what serialises the two writers, busy timeout included.
    """
    conn = None
    try:
        path = record_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = _open(path)
        conn.execute("BEGIN IMMEDIATE")
        _ensure_schema(conn)
        result = work(conn)
        conn.execute("COMMIT")
        return result
    except (sqlite3.Error, OSError, ValueError, TypeError, IndexError) as exc:
        if conn is not None:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
        raise RecordError(str(exc) or exc.__class__.__name__) from exc
    finally:
        if conn is not None:
            conn.close()


def _examples_of(row):
    examples = json.loads(row["examples"] or "[]")
    if not isinstance(examples, list) or any(
            not isinstance(item, str) for item in examples):
        raise ValueError("record examples are not a list of sentences")
    return examples[:3]


def _item(row):
    return {
        "word": row["word"],
        "reworded": int(row["reworded"]),
        "kept": int(row["kept"]),
        "mark": row["mark"],
        "last": row["last"],
        "examples": _examples_of(row),
    }


def _merged_examples(new, old):
    merged = list(new)
    for sentence in old:
        if sentence not in merged:
            merged.append(sentence)
    return merged[:3]


def _fetch(conn, key):
    return conn.execute(
        "SELECT * FROM words WHERE word_key = ?", (key,)).fetchone()


def _record_present():
    # Path.exists() also answers False when the folder cannot be
    # read at all, which would pass an unusable record off as an
    # empty one. Only a plain missing file is absent; anything else
    # the stat cannot settle counts as present and lets the open
    # itself fail as an unusable record.
    try:
        record_path().stat()
    except FileNotFoundError:
        return False
    except OSError:
        pass
    return True


def _read_rows(query):
    """Rows from the record, read without writing to it.

    No record file yet, and a valid empty record file with no words
    table in it, both give no rows. Anything else unusable raises
    RecordError.
    """
    path = record_path()
    if not _record_present():
        return []
    conn = None
    try:
        conn = _open(path)
        return conn.execute(query).fetchall()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc):
            return []
        raise RecordError(str(exc)) from exc
    except (sqlite3.Error, OSError, ValueError, TypeError) as exc:
        raise RecordError(str(exc) or exc.__class__.__name__) from exc
    finally:
        if conn is not None:
            conn.close()


def list_words():
    """Every recorded word, most often reworded first; [] when none yet."""
    rows = _read_rows(
        "SELECT * FROM words ORDER BY reworded DESC, kept DESC,"
        " last DESC, word COLLATE NOCASE ASC")
    try:
        return [_item(row) for row in rows]
    except (ValueError, TypeError, KeyError, IndexError) as exc:
        raise RecordError(str(exc) or exc.__class__.__name__) from exc


def set_mark(word, mark):
    """Set a word's mark to known or explain and return its item."""
    if mark not in ("known", "explain"):
        raise ValueError("mark must be known or explain")
    display = _display(word)
    if not display:
        raise ValueError("word is empty")
    key = _key(word)

    def work(conn):
        row = _fetch(conn, key)
        if row is None:
            conn.execute(
                "INSERT INTO words"
                " (word_key, word, reworded, kept, mark, last, examples)"
                " VALUES (?, ?, 0, 0, ?, NULL, '[]')",
                (key, _db_text(display), mark))
        else:
            conn.execute(
                "UPDATE words SET mark = ? WHERE word_key = ?", (mark, key))
        return _item(_fetch(conn, key))

    return _run_write(work)


def marked_words():
    """(known, explain) display words he marked; no-mark words omitted."""
    rows = _read_rows(
        "SELECT word, mark FROM words ORDER BY word COLLATE NOCASE ASC")
    known = [row["word"] for row in rows if row["mark"] == "known"]
    explain = [row["word"] for row in rows if row["mark"] == "explain"]
    return (known, explain)


def record_rewrite(originals, plain, named_words):
    """Count one accepted rewrite; see the module docstring for the rules."""
    original_texts = list(originals.values())
    plain_texts = list(plain.values())
    # Each part is blanked of links and fences on its own, as the
    # check and the examples treat it, so an unclosed fence in one
    # part cannot pair with one in another and hide the prose
    # between them.
    original_joined = "\n".join(_matching_text(t) for t in original_texts)
    plain_joined = "\n".join(_matching_text(t) for t in plain_texts)

    # Every spelling the model named for a word, in the order named;
    # the word still counts once per rewrite.
    named = {}
    for word in named_words:
        display = _display(word)
        if not display:
            continue
        spellings = named.setdefault(_key(word), [])
        if display not in spellings:
            spellings.append(display)
    gone = {}
    for key, spellings in named.items():
        for spelling in spellings:
            if (_contains(original_joined, spelling)
                    and not _contains(plain_joined, spelling)):
                gone[key] = spelling
                break
    if not gone and not record_path().exists():
        return

    def work(conn):
        stamp = _stamp()
        existing = conn.execute(
            "SELECT word_key, word, reworded FROM words").fetchall()
        for row in existing:
            if row["word_key"] in gone:
                continue
            display = row["word"]
            # A kept word is judged by the spelling the model named
            # in this rewrite, when it named one. When it did not,
            # the recorded spelling decides, unless no replacement
            # has been counted yet: then the stored spelling is
            # still the one he typed from his mark (the model's
            # spelling is adopted at the first counted replacement),
            # so his typed capitals should not decide, and case is
            # ignored.
            spelling = None
            ignore_case = False
            if row["word_key"] in named:
                for candidate in named[row["word_key"]]:
                    if (_contains(original_joined, candidate)
                            and _contains(plain_joined, candidate)):
                        spelling = candidate
                        break
            elif row["reworded"]:
                if (_contains(original_joined, display)
                        and _contains(plain_joined, display)):
                    spelling = display
            elif (_contains(original_joined, display, True)
                    and _contains(plain_joined, display, True)):
                spelling = display
                ignore_case = True
            if spelling is None:
                continue
            current = _fetch(conn, row["word_key"])
            conn.execute(
                "UPDATE words SET kept = kept + 1, last = ?,"
                " examples = ? WHERE word_key = ?",
                (stamp,
                 json.dumps(_merged_examples(
                     _sentences(original_texts, spelling, ignore_case),
                     _examples_of(current)), ensure_ascii=False),
                 row["word_key"]))
        for key, display in gone.items():
            new_examples = _sentences(original_texts, display)
            current = _fetch(conn, key)
            if current is None:
                conn.execute(
                    "INSERT INTO words"
                    " (word_key, word, reworded, kept, mark, last, examples)"
                    " VALUES (?, ?, 1, 0, NULL, ?, ?)",
                    (key, _db_text(display), stamp,
                     json.dumps(new_examples[:3], ensure_ascii=False)))
            else:
                # A word held only from his mark takes the model's
                # spelling now, at its first counted replacement, so
                # later kept counts judge by a spelling the model
                # named. Until then the stored spelling is his.
                stored = (_db_text(display) if not current["reworded"]
                          else current["word"])
                conn.execute(
                    "UPDATE words SET word = ?, reworded = reworded + 1,"
                    " last = ?, examples = ? WHERE word_key = ?",
                    (stored, stamp,
                     json.dumps(_merged_examples(
                         new_examples, _examples_of(current)),
                         ensure_ascii=False),
                     key))

    _run_write(work)
