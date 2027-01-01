# Plain words proof: muse-sdk/muse-ember-1.1 (thinking off)

- Date: 2027-01-01
- Messages: 12 made-up messages in `eval/plain-proof/messages.json` (closing replies, questions, a plan, a release question, news). No real project, client or conversation is in them.
- Rewording program: `bin/plain-voice-reword`, with the model above written into a temporary settings file for the run.
- Reader and facts judge model: openrouter/openai/gpt-6.1-terra (thinking low), called fresh with no tools, skills or context files, so it knows nothing but the text in front of it. The original and the plain version were judged in separate calls.
- The original holds every fact listed for it, by construction. Whether the plain version kept each listed fact was judged by the facts judge.

## Original and plain version

| Measure | Original | Plain version |
| --- | --- | --- |
| Internal names left | 26 | 17 |
| Listed facts kept | 53/53 | 49/53 |
| Phrases a reader that knows nothing could not follow | 14 | 14 |

## Timing, tokens, refusals and failures

- Median seconds per rewrite: 3.6
- Slowest rewrite: 4.9 seconds
- Tokens over measured rewrites: 21265 input, 3811 output (12 measured, 0 not reported)
- Rewrites refused by the rewriter's own check: 0
- Rewrites that failed: 0

## Verdict for this model

- Fewer phrases were unclear after than before: no (14 before, 14 after)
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
The program that makes this computer's searchable list of lessons from finished work failed again [zqx-3.7].

body:
A run that saves lessons from finished work [k7] was blocked for 4 minutes because the service that connects this computer to work happening elsewhere [Map service] returned 503. A second way now copies the work and tries again when needed, so nothing is lost and tonight's lessons will be saved.

- Facts added that the original does not hold: The indexer makes a searchable list of lessons from finished work.; The Map service connects this computer to work happening elsewhere.

### cache-warmer-finished (closing-reply)

Original:

body:
The bq-2 cache warmer finished its overnight pass: 12,000 entries were preloaded into the quick-look store before the morning rush, and the store's hit rate is back at 98%. No reader saw a delay while it ran.

Plain version:

body:
The job that runs overnight to prepare answers in advance has finished: 12,000 answers were loaded into the fast store before the morning rush, and 98% of lookups now find their answer there right away. No reader saw a delay while it ran.

- Facts lost: the store's hit rate is back at 98%

### startup-crash-fixed (closing-reply)

Original:

heading:
Version 2.4.1 is out for the early group.

body:
The fix is in atlas/fix-481: version 2.4.1 no longer closes on open for the 300 people in the early group. The cause was an empty saved list, which the first screen now handles. The release notes are at https://example.com/releases/2.4.1.

Plain version:

heading:
Version 2.4.1 is ready for the people trying it before everyone else.

body:
The fix is ready [atlas/fix-481]: version 2.4.1 no longer closes when opened for the 300 people trying it before everyone else. The cause was a saved list with nothing in it from an earlier time the app was used, and the first screen shown when the app opens now copes with that. The release notes are at https://example.com/releases/2.4.1.

- Facts added that the original does not hold: The saved list was from an earlier time the app was used.

### search-caught-up (closing-reply)

Original:

body:
Search is current again. The reindex cron caught up shard-9 after 2 hours behind, so all 48,000 documents are findable, and tonight's run starts from a clean slate at 03:00.

Plain version:

body:
Search results now include the newest documents again. The scheduled nightly job that rebuilds the search index has finished catching up on one part of the index that had fallen 2 hours behind, so all 48,000 documents can be found, and tonight's run starting at 03:00 will begin with nothing left over from earlier delays.

- Facts added that the original does not hold: The reindexing job runs nightly.

### choose-the-weekly-report (question)

Original:

body:
The weekly-digest job can send your summary on Friday morning, or the kpi-export can send it on Monday. Which do you prefer?

Question 1: Friday morning, from the weekly-digest job.

Question 2: Monday morning, from the kpi-export.

Plain version:

body:
A scheduled task that sends your weekly summary can send it on Friday morning [weekly-digest], or a different scheduled task can send it on Monday morning [kpi-export]. Which do you prefer?

Question 1: Friday morning, from the first scheduled task.

Question 2: Monday morning, from the second scheduled task.

- Facts added that the original does not hold: The summary is weekly.; Both the weekly-digest job and the kpi-export are scheduled tasks.

### approve-old-file-archive (question)

Original:

body:
Should the retention sweep rs-4 move files older than 7 years into cold storage? About 40,000 files would move, they would stay readable within 1 day, and nothing would be deleted. You have 90 days to object before the first sweep runs.

Plain version:

body:
Should we once a year move old files that are rarely opened into cheaper storage that takes longer to reach [rs-4] if those files are older than 7 years? About 40,000 files would move, they would stay readable within 1 day, and nothing would be deleted. You have 90 days to object before the first move runs.

- Meanings changed: The sweep would target only files that are rarely opened, rather than all files older than 7 years.
- Facts added that the original does not hold: The sweep would run once a year.; The storage would be cheaper.

### book-the-workshop-room (question)

Original:

body:
The roomcast-bridge booked Room 4 for Thursday at 14:00, but the projector panel px-2 is still being repaired and will not be ready. Should the workshop move to Room 9, which seats 20 people, or stay in Room 4 without a projector?

Plain version:

body:
The booking tool [roomcast-bridge] has reserved Room 4 for Thursday at 14:00, but the projector [px-2] is still being repaired and will not be ready. Should the workshop move to Room 9, which seats 20 people, or stay in Room 4 without a projector?

- Meanings changed: The projector is described as being repaired, rather than its panel.

### photo-storage-plan (plan)

Original:

heading:
Plan: move photos to the photo-bucket px-9 in 3 steps.

body:
Step 1 on Monday: the migration job m-12 copies 900,000 photos to photo-bucket px-9 while the old copies stay in place. Step 2 on Wednesday: 10 sample albums are checked by hand. Step 3 next Monday: the old copies are deleted only if every check passes. If a check fails, the move stops and the photos stay where they are.

Plain version:

heading:
Plan: move your photos to their new home in 3 steps [photo-bucket px-9].

body:
Step 1 on Monday: a program that does the moving [m-12] copies 900,000 photos to the new home while the old copies stay where they are. Step 2 on Wednesday: a person looks at 10 sample albums by hand to check them. Step 3 next Monday: the old copies are deleted only if every check passes. If a check fails, the move stops and the photos stay where they are.

- Facts added that the original does not hold: The photos belong to the reader.

### price-change-news (news)

Original:

body:
From 1 February the Team plan goes from $12 to $15 a month. The billing meter bm-3 will show the change on the next invoice, and yearly plans keep the $12 price until they renew.

Plain version:

body:
From 1 February, the plan for teams will cost $15 a month instead of $12 a month. The system that counts how much you use [bm-3] will show the new price on the next bill you receive, and if you pay for a whole year at once you will keep paying $12 until that year ends and you sign up again.

- Meanings changed: Yearly plans are described as requiring payment for a whole year at once, and renewal as signing up again.
- Facts added that the original does not hold: The billing system counts how much you use.

## Plain versions that say the same content twice

None. No plain version in this run repeats the same content in plain words and again nearly as in the original.

## Per-message results

| Message | Kind | Rewrite | Seconds | Tokens in/out | Internal names | Facts kept | Unclear phrases |
| --- | --- | --- | --- | --- | --- | --- | --- |
| notebook-indexer-stopped | closing-reply | reworded | 4.9 | 1786/376 | 3 -> 3 | 6/6 | 3 -> 3 |
| cache-warmer-finished | closing-reply | reworded | 4.3 | 1765/290 | 2 -> 0 | 4/5 | 1 -> 0 |
| startup-crash-fixed | closing-reply | reworded | 4.2 | 1794/414 | 1 -> 1 | 5/5 | 1 -> 1 |
| search-caught-up | closing-reply | reworded | 3.6 | 1757/197 | 2 -> 0 | 4/4 | 1 -> 0 |
| mail-queue-checked | closing-reply | reworded | 3.0 | 1768/336 | 3 -> 2 | 5/5 | 2 -> 2 |
| choose-the-weekly-report | question | reworded | 3.6 | 1761/254 | 4 -> 2 | 3/3 | 1 -> 1 |
| approve-old-file-archive | question | reworded | 4.4 | 1761/327 | 2 -> 1 | 4/5 | 1 -> 1 |
| book-the-workshop-room | question | reworded | 3.4 | 1769/287 | 2 -> 2 | 3/4 | 1 -> 0 |
| photo-storage-plan | plan | reworded | 3.9 | 1815/398 | 3 -> 2 | 5/5 | 0 -> 2 |
| ship-version-3-question | release-question | reworded | 3.0 | 1775/315 | 2 -> 2 | 4/4 | 2 -> 2 |
| new-search-live-news | news | reworded | 3.5 | 1758/293 | 1 -> 1 | 4/4 | 0 -> 1 |
| price-change-news | news | reworded | 3.6 | 1756/324 | 1 -> 1 | 2/3 | 1 -> 1 |

## Original and plain texts

### notebook-indexer-stopped (closing-reply)

Original:

heading:
The zqx-3.7 indexer failed again on this Mac.

body:
Run k7, which saves lessons from finished work, was blocked for 4 minutes because the Map service returned 503. A second route now copies the work with retries, so nothing is lost and tonight's lessons will be saved.

Plain version:

heading:
The program that makes this computer's searchable list of lessons from finished work failed again [zqx-3.7].

body:
A run that saves lessons from finished work [k7] was blocked for 4 minutes because the service that connects this computer to work happening elsewhere [Map service] returned 503. A second way now copies the work and tries again when needed, so nothing is lost and tonight's lessons will be saved.

Phrases a reader that knows nothing could not follow in the original: zqx-3.7 indexer; k7; Map service

Phrases a reader that knows nothing could not follow in the plain version: zqx-3.7; k7; 503

### cache-warmer-finished (closing-reply)

Original:

body:
The bq-2 cache warmer finished its overnight pass: 12,000 entries were preloaded into the quick-look store before the morning rush, and the store's hit rate is back at 98%. No reader saw a delay while it ran.

Plain version:

body:
The job that runs overnight to prepare answers in advance has finished: 12,000 answers were loaded into the fast store before the morning rush, and 98% of lookups now find their answer there right away. No reader saw a delay while it ran.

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
Version 2.4.1 is ready for the people trying it before everyone else.

body:
The fix is ready [atlas/fix-481]: version 2.4.1 no longer closes when opened for the 300 people trying it before everyone else. The cause was a saved list with nothing in it from an earlier time the app was used, and the first screen shown when the app opens now copes with that. The release notes are at https://example.com/releases/2.4.1.

Phrases a reader that knows nothing could not follow in the original: atlas/fix-481

Phrases a reader that knows nothing could not follow in the plain version: atlas/fix-481

### search-caught-up (closing-reply)

Original:

body:
Search is current again. The reindex cron caught up shard-9 after 2 hours behind, so all 48,000 documents are findable, and tonight's run starts from a clean slate at 03:00.

Plain version:

body:
Search results now include the newest documents again. The scheduled nightly job that rebuilds the search index has finished catching up on one part of the index that had fallen 2 hours behind, so all 48,000 documents can be found, and tonight's run starting at 03:00 will begin with nothing left over from earlier delays.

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
The mail queue is empty. The outgoing mail queue [smtp-relay-q] held 212 messages for 3 minutes while it prepared its connections; all 212 were retried and delivered, and none was lost. You can check the queue yourself:

```
queuectl status smtp-relay-q
```

Phrases a reader that knows nothing could not follow in the original: smtp-relay-q; queuectl

Phrases a reader that knows nothing could not follow in the plain version: smtp-relay-q; queuectl

### choose-the-weekly-report (question)

Original:

body:
The weekly-digest job can send your summary on Friday morning, or the kpi-export can send it on Monday. Which do you prefer?

Question 1: Friday morning, from the weekly-digest job.

Question 2: Monday morning, from the kpi-export.

Plain version:

body:
A scheduled task that sends your weekly summary can send it on Friday morning [weekly-digest], or a different scheduled task can send it on Monday morning [kpi-export]. Which do you prefer?

Question 1: Friday morning, from the first scheduled task.

Question 2: Monday morning, from the second scheduled task.

Phrases a reader that knows nothing could not follow in the original: kpi-export

Phrases a reader that knows nothing could not follow in the plain version: kpi-export

### approve-old-file-archive (question)

Original:

body:
Should the retention sweep rs-4 move files older than 7 years into cold storage? About 40,000 files would move, they would stay readable within 1 day, and nothing would be deleted. You have 90 days to object before the first sweep runs.

Plain version:

body:
Should we once a year move old files that are rarely opened into cheaper storage that takes longer to reach [rs-4] if those files are older than 7 years? About 40,000 files would move, they would stay readable within 1 day, and nothing would be deleted. You have 90 days to object before the first move runs.

Phrases a reader that knows nothing could not follow in the original: rs-4

Phrases a reader that knows nothing could not follow in the plain version: rs-4

### book-the-workshop-room (question)

Original:

body:
The roomcast-bridge booked Room 4 for Thursday at 14:00, but the projector panel px-2 is still being repaired and will not be ready. Should the workshop move to Room 9, which seats 20 people, or stay in Room 4 without a projector?

Plain version:

body:
The booking tool [roomcast-bridge] has reserved Room 4 for Thursday at 14:00, but the projector [px-2] is still being repaired and will not be ready. Should the workshop move to Room 9, which seats 20 people, or stay in Room 4 without a projector?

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
Plan: move your photos to their new home in 3 steps [photo-bucket px-9].

body:
Step 1 on Monday: a program that does the moving [m-12] copies 900,000 photos to the new home while the old copies stay where they are. Step 2 on Wednesday: a person looks at 10 sample albums by hand to check them. Step 3 next Monday: the old copies are deleted only if every check passes. If a check fails, the move stops and the photos stay where they are.

Phrases a reader that knows nothing could not follow in the original: none

Phrases a reader that knows nothing could not follow in the plain version: photo-bucket px-9; m-12

### ship-version-3-question (release-question)

Original:

body:
Version 3.2.0 is ready on the release train r-18. The new lantern feature flag would reach 5% of accounts first, with a rollback that takes 10 minutes. Should we ship on Thursday, or wait until the flag has been tested on 2 internal accounts for a week?

Plain version:

body:
Version 3.2.0 is ready to send out [r-18]. A new lantern feature would first reach 5% of accounts, and if something goes wrong it can be withdrawn within 10 minutes. Should we send it out on Thursday, or wait until it has been tested on 2 internal accounts for a week?

Phrases a reader that knows nothing could not follow in the original: release train r-18; lantern feature flag

Phrases a reader that knows nothing could not follow in the plain version: [r-18]; lantern feature

### new-search-live-news (news)

Original:

body:
The new search-index v9 is live for all 1,200 teams since Monday. Results now arrive in under 1 second, old saved searches keep working, and the old index will be switched off on 15 February.

Plain version:

body:
A rebuilt way of finding things is now in use for all 1,200 teams since Monday [search-index v9]. Results now arrive in under 1 second, saved searches from before keep working, and the old way of finding things will be switched off on 15 February.

Phrases a reader that knows nothing could not follow in the original: none

Phrases a reader that knows nothing could not follow in the plain version: search-index v9

### price-change-news (news)

Original:

body:
From 1 February the Team plan goes from $12 to $15 a month. The billing meter bm-3 will show the change on the next invoice, and yearly plans keep the $12 price until they renew.

Plain version:

body:
From 1 February, the plan for teams will cost $15 a month instead of $12 a month. The system that counts how much you use [bm-3] will show the new price on the next bill you receive, and if you pay for a whole year at once you will keep paying $12 until that year ends and you sign up again.

Phrases a reader that knows nothing could not follow in the original: bm-3

Phrases a reader that knows nothing could not follow in the plain version: [bm-3]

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
