# Plain words proof: anthropic/claude-haiku-5-5 (thinking off)

- Date: 2027-01-01
- Messages: 12 made-up messages in `eval/plain-proof/messages.json` (closing replies, questions, a plan, a release question, news). No real project, client or conversation is in them.
- Rewording program: `bin/plain-voice-reword`, with the model above written into a temporary settings file for the run.
- Reader and facts judge model: openrouter/openai/gpt-6.1-terra (thinking low), called fresh with no tools, skills or context files, so it knows nothing but the text in front of it. The original and the plain version were judged in separate calls.
- The original holds every fact listed for it, by construction. Whether the plain version kept each listed fact was judged by the facts judge.

## Original and plain version

| Measure | Original | Plain version |
| --- | --- | --- |
| Internal names left | 26 | 16 |
| Listed facts kept | 53/53 | 49/53 |
| Phrases a reader that knows nothing could not follow | 15 | 1 |

## Timing, tokens, refusals and failures

- Median seconds per rewrite: 1.8
- Slowest rewrite: 2.5 seconds
- Tokens over measured rewrites: 24044 input, 1751 output (12 measured, 0 not reported)
- Rewrites refused by the rewriter's own check: 0
- Rewrites that failed: 0

## Verdict for this model

- Fewer phrases were unclear after than before: yes (15 before, 1 after)
- Every listed fact was kept in the plain version: no
- Rewrites longer than 8 seconds: 0

Missing measurements (named here, and never counted as good above):

None. Every measurement was made.

## Plain versions that lost a fact or changed a meaning

### notebook-indexer-stopped (closing-reply)

Original:

heading:
The zqx-3.7 indexer failed again on this Mac.

body:
Run k7, which saves lessons from finished work, was blocked for 4 minutes because the Map service returned 503. A second route now copies the work with retries, so nothing is lost and tonight's lessons will be saved.

Plain version:

heading:
The search indexer for the notes app failed again on this Mac.

body:
A job that saves lessons from finished agent work was stuck for 4 minutes because a map service returned an error (503). A second way of copying the work, which tries again when it fails, has now been added, so nothing is lost and tonight's lessons will be saved.

- Meanings changed: The work whose lessons are saved is narrowed from finished work to finished agent work.
- Facts added that the original does not hold: The indexer is a search indexer for a notes app.; The finished work is agent work.; The second route has been added.

### cache-warmer-finished (closing-reply)

Original:

body:
The bq-2 cache warmer finished its overnight pass: 12,000 entries were preloaded into the quick-look store before the morning rush, and the store's hit rate is back at 98%. No reader saw a delay while it ran.

Plain version:

body:
The overnight job that fills the app's quick-answer store finished its run. It loaded 12,000 recent answers into the store before the morning rush began, and the share of lookups answered straight from the store is back at 98%. No reader experienced a delay while the job ran.

- Meanings changed: The 12,000 entries are described as recent answers, narrowing what was preloaded.
- Facts added that the original does not hold: The store belongs to an app.; The preloaded entries were recent answers.

### startup-crash-fixed (closing-reply)

Original:

heading:
Version 2.4.1 is out for the early group.

body:
The fix is in atlas/fix-481: version 2.4.1 no longer closes on open for the 300 people in the early group. The cause was an empty saved list, which the first screen now handles. The release notes are at https://example.com/releases/2.4.1.

Plain version:

heading:
Version 2.4.1 is out for the early testing group.

body:
The fix is in the branch named atlas/fix-481. Version 2.4.1 no longer shuts itself down right after it opens for the 300 people in the early testing group. The problem happened when the app found an empty list saved from an earlier session. The first screen now handles that empty list correctly. The release notes are at https://example.com/releases/2.4.1.

- Meanings changed: The cause is narrowed to an empty list saved from an earlier session.
- Facts added that the original does not hold: atlas/fix-481 is a branch.; The empty list was saved from an earlier session.

### choose-the-weekly-report (question)

Original:

body:
The weekly-digest job can send your summary on Friday morning, or the kpi-export can send it on Monday. Which do you prefer?

Question 1: Friday morning, from the weekly-digest job.

Question 2: Monday morning, from the kpi-export.

Plain version:

body:
Two existing jobs can each send your weekly summary, but on different days. The first is the weekly-digest job, which can send your summary on Friday morning. The second is the kpi-export job, which can send it on Monday. Which do you prefer?

Question 1: Friday morning, sent by the weekly-digest job.

Question 2: Monday morning, sent by the kpi-export job.

- Facts added that the original does not hold: Both jobs already exist.; The summary is weekly.; The kpi-export is a job.

### approve-old-file-archive (question)

Original:

body:
Should the retention sweep rs-4 move files older than 7 years into cold storage? About 40,000 files would move, they would stay readable within 1 day, and nothing would be deleted. You have 90 days to object before the first sweep runs.

Plain version:

body:
Should we move files older than 7 years into cheaper cold storage during a yearly cleanup? About 40,000 files would be moved. They would still be readable again within 1 day, and nothing would be deleted. You have 90 days to object before the first cleanup runs.

- Facts added that the original does not hold: The cold storage is cheaper.; The cleanup happens yearly.

### book-the-workshop-room (question)

Original:

body:
The roomcast-bridge booked Room 4 for Thursday at 14:00, but the projector panel px-2 is still being repaired and will not be ready. Should the workshop move to Room 9, which seats 20 people, or stay in Room 4 without a projector?

Plain version:

body:
The booking system reserved Room 4 for Thursday at 14:00. However, the projector in that room, which is the part called px-2, is still being repaired and will not be ready in time. Should the workshop move to Room 9, which seats 20 people, or stay in Room 4 without a projector?

- Meanings changed: The plain version says the projector itself, rather than its panel, is being repaired.
- Facts added that the original does not hold: The projector itself is called px-2.

## Plain versions that say the same content twice

None. No plain version in this run repeats the same content in plain words and again nearly as in the original.

## Per-message results

| Message | Kind | Rewrite | Seconds | Tokens in/out | Internal names | Facts kept | Unclear phrases |
| --- | --- | --- | --- | --- | --- | --- | --- |
| notebook-indexer-stopped | closing-reply | reworded | 2.3 | 2025/153 | 3 -> 1 | 5/6 | 3 -> 0 |
| cache-warmer-finished | closing-reply | reworded | 2.5 | 1993/124 | 2 -> 0 | 4/5 | 1 -> 0 |
| startup-crash-fixed | closing-reply | reworded | 2.4 | 2019/173 | 1 -> 1 | 4/5 | 1 -> 1 |
| search-caught-up | closing-reply | reworded | 1.9 | 1976/142 | 2 -> 1 | 4/4 | 1 -> 0 |
| mail-queue-checked | closing-reply | reworded | 1.5 | 2012/154 | 3 -> 2 | 5/5 | 2 -> 0 |
| choose-the-weekly-report | question | reworded | 1.6 | 1996/170 | 4 -> 4 | 3/3 | 2 -> 0 |
| approve-old-file-archive | question | reworded | 1.5 | 1989/125 | 2 -> 1 | 5/5 | 1 -> 0 |
| book-the-workshop-room | question | reworded | 1.7 | 2001/130 | 2 -> 1 | 3/4 | 1 -> 0 |
| photo-storage-plan | plan | reworded | 2.5 | 2071/203 | 3 -> 3 | 5/5 | 0 -> 0 |
| ship-version-3-question | release-question | reworded | 1.9 | 2005/168 | 2 -> 2 | 4/4 | 2 -> 0 |
| new-search-live-news | news | reworded | 1.6 | 1975/112 | 1 -> 0 | 4/4 | 0 -> 0 |
| price-change-news | news | reworded | 1.6 | 1982/97 | 1 -> 0 | 3/3 | 1 -> 0 |

## Original and plain texts

### notebook-indexer-stopped (closing-reply)

Original:

heading:
The zqx-3.7 indexer failed again on this Mac.

body:
Run k7, which saves lessons from finished work, was blocked for 4 minutes because the Map service returned 503. A second route now copies the work with retries, so nothing is lost and tonight's lessons will be saved.

Plain version:

heading:
The search indexer for the notes app failed again on this Mac.

body:
A job that saves lessons from finished agent work was stuck for 4 minutes because a map service returned an error (503). A second way of copying the work, which tries again when it fails, has now been added, so nothing is lost and tonight's lessons will be saved.

Phrases a reader that knows nothing could not follow in the original: zqx-3.7; k7; Map service

Phrases a reader that knows nothing could not follow in the plain version: none

### cache-warmer-finished (closing-reply)

Original:

body:
The bq-2 cache warmer finished its overnight pass: 12,000 entries were preloaded into the quick-look store before the morning rush, and the store's hit rate is back at 98%. No reader saw a delay while it ran.

Plain version:

body:
The overnight job that fills the app's quick-answer store finished its run. It loaded 12,000 recent answers into the store before the morning rush began, and the share of lookups answered straight from the store is back at 98%. No reader experienced a delay while the job ran.

Phrases a reader that knows nothing could not follow in the original: bq-2

Phrases a reader that knows nothing could not follow in the plain version: none

### startup-crash-fixed (closing-reply)

Original:

heading:
Version 2.4.1 is out for the early group.

body:
The fix is in atlas/fix-481: version 2.4.1 no longer closes on open for the 300 people in the early group. The cause was an empty saved list, which the first screen now handles. The release notes are at https://example.com/releases/2.4.1.

Plain version:

heading:
Version 2.4.1 is out for the early testing group.

body:
The fix is in the branch named atlas/fix-481. Version 2.4.1 no longer shuts itself down right after it opens for the 300 people in the early testing group. The problem happened when the app found an empty list saved from an earlier session. The first screen now handles that empty list correctly. The release notes are at https://example.com/releases/2.4.1.

Phrases a reader that knows nothing could not follow in the original: atlas/fix-481

Phrases a reader that knows nothing could not follow in the plain version: atlas/fix-481

### search-caught-up (closing-reply)

Original:

body:
Search is current again. The reindex cron caught up shard-9 after 2 hours behind, so all 48,000 documents are findable, and tonight's run starts from a clean slate at 03:00.

Plain version:

body:
Search is up to date again. The job that refreshes the search index on a schedule caught up one section of the index, called shard-9 (the section of the index that holds part of the documents), after that section had fallen 2 hours behind. All 48,000 documents can now be found in search, and tonight's refresh begins from a clean starting point at 03:00.

Phrases a reader that knows nothing could not follow in the original: shard-9

Phrases a reader that knows nothing could not follow in the plain version: none

### mail-queue-checked (closing-reply)

Original:

body:
The mail queue is empty. smtp-relay-q held 212 messages for 3 minutes while its connection pool warmed up; all 212 were retried and delivered, and none was lost. You can check the queue yourself:

```
queuectl status smtp-relay-q
```

Plain version:

body:
The mail queue is empty now. The outgoing mail relay [smtp-relay-q] held 212 messages for 3 minutes while it got its connections ready. All 212 were then sent again and delivered, and none was lost. You can check the queue yourself with this command:

```
queuectl status smtp-relay-q
```

Phrases a reader that knows nothing could not follow in the original: smtp-relay-q; queuectl

Phrases a reader that knows nothing could not follow in the plain version: none

### choose-the-weekly-report (question)

Original:

body:
The weekly-digest job can send your summary on Friday morning, or the kpi-export can send it on Monday. Which do you prefer?

Question 1: Friday morning, from the weekly-digest job.

Question 2: Monday morning, from the kpi-export.

Plain version:

body:
Two existing jobs can each send your weekly summary, but on different days. The first is the weekly-digest job, which can send your summary on Friday morning. The second is the kpi-export job, which can send it on Monday. Which do you prefer?

Question 1: Friday morning, sent by the weekly-digest job.

Question 2: Monday morning, sent by the kpi-export job.

Phrases a reader that knows nothing could not follow in the original: weekly-digest; kpi-export

Phrases a reader that knows nothing could not follow in the plain version: none

### approve-old-file-archive (question)

Original:

body:
Should the retention sweep rs-4 move files older than 7 years into cold storage? About 40,000 files would move, they would stay readable within 1 day, and nothing would be deleted. You have 90 days to object before the first sweep runs.

Plain version:

body:
Should we move files older than 7 years into cheaper cold storage during a yearly cleanup? About 40,000 files would be moved. They would still be readable again within 1 day, and nothing would be deleted. You have 90 days to object before the first cleanup runs.

Phrases a reader that knows nothing could not follow in the original: rs-4

Phrases a reader that knows nothing could not follow in the plain version: none

### book-the-workshop-room (question)

Original:

body:
The roomcast-bridge booked Room 4 for Thursday at 14:00, but the projector panel px-2 is still being repaired and will not be ready. Should the workshop move to Room 9, which seats 20 people, or stay in Room 4 without a projector?

Plain version:

body:
The booking system reserved Room 4 for Thursday at 14:00. However, the projector in that room, which is the part called px-2, is still being repaired and will not be ready in time. Should the workshop move to Room 9, which seats 20 people, or stay in Room 4 without a projector?

Phrases a reader that knows nothing could not follow in the original: roomcast-bridge

Phrases a reader that knows nothing could not follow in the plain version: none

### photo-storage-plan (plan)

Original:

heading:
Plan: move photos to the photo-bucket px-9 in 3 steps.

body:
Step 1 on Monday: the migration job m-12 copies 900,000 photos to photo-bucket px-9 while the old copies stay in place. Step 2 on Wednesday: 10 sample albums are checked by hand. Step 3 next Monday: the old copies are deleted only if every check passes. If a check fails, the move stops and the photos stay where they are.

Plain version:

heading:
Plan: move photos to the new photo storage bucket px-9 in 3 steps.

body:
Step 1 on Monday: a copying job (named m-12 in the project) copies 900,000 photos into the new bucket px-9, and the old copies stay where they are. Step 2 on Wednesday: 10 sample albums are checked by hand. Step 3 next Monday: the old copies are deleted, but only if every check has passed. If any check fails, the move stops and the photos stay where they are.

Phrases a reader that knows nothing could not follow in the original: none

Phrases a reader that knows nothing could not follow in the plain version: none

### ship-version-3-question (release-question)

Original:

body:
Version 3.2.0 is ready on the release train r-18. The new lantern feature flag would reach 5% of accounts first, with a rollback that takes 10 minutes. Should we ship on Thursday, or wait until the flag has been tested on 2 internal accounts for a week?

Plain version:

body:
Version 3.2.0 is ready to be sent out on the scheduled release track called r-18. The new feature, switched on by a setting named lantern, would first reach only 5% of accounts, and if something goes wrong, turning it back off takes 10 minutes. Should we send it out on Thursday, or wait until the setting has been tested on 2 internal accounts for a week?

Phrases a reader that knows nothing could not follow in the original: r-18; lantern

Phrases a reader that knows nothing could not follow in the plain version: none

### new-search-live-news (news)

Original:

body:
The new search-index v9 is live for all 1,200 teams since Monday. Results now arrive in under 1 second, old saved searches keep working, and the old index will be switched off on 15 February.

Plain version:

body:
The new version of the search index, which is the part that finds things when you search, is now running for all 1,200 teams, starting Monday. Searches now return results in under 1 second. Searches you saved earlier still work. The old version of the search index will be turned off on 15 February.

Phrases a reader that knows nothing could not follow in the original: none

Phrases a reader that knows nothing could not follow in the plain version: none

### price-change-news (news)

Original:

body:
From 1 February the Team plan goes from $12 to $15 a month. The billing meter bm-3 will show the change on the next invoice, and yearly plans keep the $12 price until they renew.

Plain version:

body:
Starting 1 February, the Team plan will cost $15 a month instead of $12. The billing system will show this change on your next invoice. If you are on a yearly plan, you keep paying $12 until that plan renews.

Phrases a reader that knows nothing could not follow in the original: bm-3

Phrases a reader that knows nothing could not follow in the plain version: none

## Prompt used

The rewording prompt in `bin/plain-voice-reword.prompt.txt`, verbatim as this run used it:

````text
Somebody else wrote the message below. You are rewriting it for the person who will read it. That person has not seen the plan or the code behind the message, and does not know the project's insider words and names.

Rewrite each part in plain words. Say what each thing does for the reader and why it matters to them. Use full sentences and ordinary words that a stranger can understand without any background. Explain each thing by what it does, not by what it is called inside the project.

An internal name may stand once, in brackets, where the reader needs it to answer a question or to look something up, such as a file name or a command that must be copied exactly. The explanation around it must read in plain words without the name, so the reader understands the sentence even if they skip the bracketed name. Do not leave other internal names, ids, branch names or insider words standing unexplained. Say each thing once, in one statement, and finish each fact in one clause before moving on: do not state a fact in plain words and then state it again in words close to the original, in the same sentence or a later one, and do not leave the original wording standing beside its explanation as a second statement of the same fact. Explain a thing only with what the message says it does: do not add a property the message does not state about that thing, whether that property stands elsewhere in the message or only in the background.

Under "Insider word marks" you get JSON with `known` and `explain` lists: the insider words the reader has marked. A word marked known stays as it is, with its spelling and case unchanged, and you do not explain it. A word marked explain is explained in plain words, by what the thing does for the reader, instead of standing alone unexplained. So is every other insider word or term that is not listed as known, marked or not.

Keep these exactly as they are: every number, every link, every question's number, every passage listed under "Keep exactly these passages", and every fenced code block. Do not add a number or a link that was not there. Do not change the meaning, and do not leave a part empty. Keeping a number does not keep its meaning when the words around it change what the number measures or compares: a thing older than 7 years is not a thing unused for 7 years. A question is reworded like everything else: keep asking it, with its number, in plain words, so a thing renamed in the question is renamed there too and no insider word, name or id is left standing in the question unexplained.

The words inside a {{short|long}} folding mark may be reworded like any others, and the mark may be dropped whole or may nest inside another mark. Any mark that stays must open with {{, divide once with |, and close with }}; leave no broken folding mark.

The background is given only so you understand what the message is about. It is not a part, and it is not sent to the reader as one.

Reply with only one JSON object and nothing else, in this shape: {"parts": {"name": "plain text"}, "insider_words": ["word or term"]}. Use exactly the part names given below, with plain text for every part. In `insider_words`, name each word or term you replaced or explained because it means something only inside a project, exactly as it stood in the original: an insider word, a project term, and an everyday word used in its insider sense, such as a capitalised name for a scheduled task, all count. Name a term left once in brackets too. Use an empty list when you replaced or explained no such word or term. The names are kept only so the reader can later mark the ones he knows. No markdown fence, no explanation before or after the JSON.
````
