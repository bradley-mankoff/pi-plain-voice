# Plain words proof: openrouter/openai/gpt-6.1-terra (thinking low)

- Date: 2027-01-01
- Messages: 12 made-up messages in `eval/plain-proof/messages.json` (closing replies, questions, a plan, a release question, news). No real project, client or conversation is in them.
- Rewording program: `bin/plain-voice-reword`, with the model above written into a temporary settings file for the run.
- Reader and facts judge model: openrouter/openai/gpt-6.1-terra (thinking low), called fresh with no tools, skills or context files, so it knows nothing but the text in front of it. The original and the plain version were judged in separate calls.
- The original holds every fact listed for it, by construction. Whether the plain version kept each listed fact was judged by the facts judge.

## Original and plain version

| Measure | Original | Plain version |
| --- | --- | --- |
| Internal names left | 26 | 9 |
| Listed facts kept | 53/53 | 51/53 |
| Phrases a reader that knows nothing could not follow | 13 | 5 |

## Timing, tokens, refusals and failures

- Median seconds per rewrite: 3.6
- Slowest rewrite: 4.9 seconds
- Tokens over measured rewrites: 17042 input, 2480 output (12 measured, 0 not reported)
- Rewrites refused by the rewriter's own check: 0
- Rewrites that failed: 0

## Verdict for this model

- Fewer phrases were unclear after than before: yes (13 before, 5 after)
- Every listed fact was kept in the plain version: no
- Rewrites longer than 8 seconds: 0

Missing measurements (named here, and never counted as good above):

None. Every measurement was made.

## Plain versions that lost a fact or changed a meaning

### approve-old-file-archive (question)

Original:

body:
Should the retention sweep rs-4 move files older than 7 years into cold storage? About 40,000 files would move, they would stay readable within 1 day, and nothing would be deleted. You have 90 days to object before the first sweep runs.

Plain version:

body:
Should a scheduled process move files older than 7 years to a different place for storage? About 40,000 files would move, they would remain readable within 1 day, and none would be deleted. You have 90 days to object before the process runs for the first time.

- Facts lost: the sweep would move files older than 7 years into long-term storage for rarely opened files
- Facts added that the original does not hold: The process is scheduled.

### new-search-live-news (news)

Original:

body:
The new search-index v9 is live for all 1,200 teams since Monday. Results now arrive in under 1 second, old saved searches keep working, and the old index will be switched off on 15 February.

Plain version:

body:
Since Monday, all 1,200 teams have been using the new system that provides search results [search-index v9]. Results now arrive in under 1 second, old saved searches still work, and the old search system will be switched off on 15 February.

- Meanings changed: Being live for all teams is changed to all teams having used it since Monday.
- Facts added that the original does not hold: All 1,200 teams have been using the new system since Monday.

## Plain versions that say the same content twice

None. No plain version in this run repeats the same content in plain words and again nearly as in the original.

## Per-message results

| Message | Kind | Rewrite | Seconds | Tokens in/out | Internal names | Facts kept | Unclear phrases |
| --- | --- | --- | --- | --- | --- | --- | --- |
| notebook-indexer-stopped | closing-reply | reworded | 4.9 | 1435/335 | 3 -> 2 | 6/6 | 3 -> 0 |
| cache-warmer-finished | closing-reply | reworded | 2.7 | 1412/157 | 2 -> 0 | 5/5 | 1 -> 0 |
| startup-crash-fixed | closing-reply | reworded | 3.2 | 1442/188 | 1 -> 1 | 5/5 | 1 -> 1 |
| search-caught-up | closing-reply | reworded | 3.2 | 1405/174 | 2 -> 1 | 4/4 | 0 -> 1 |
| mail-queue-checked | closing-reply | reworded | 3.6 | 1416/191 | 3 -> 1 | 5/5 | 2 -> 2 |
| choose-the-weekly-report | question | reworded | 2.1 | 1409/111 | 4 -> 0 | 3/3 | 1 -> 0 |
| approve-old-file-archive | question | reworded | 4.4 | 1409/205 | 2 -> 0 | 4/5 | 1 -> 0 |
| book-the-workshop-room | question | reworded | 4.7 | 1417/234 | 2 -> 0 | 4/4 | 1 -> 0 |
| photo-storage-plan | plan | reworded | 3.6 | 1463/227 | 3 -> 2 | 5/5 | 0 -> 0 |
| ship-version-3-question | release-question | reworded | 4.1 | 1423/275 | 2 -> 0 | 4/4 | 2 -> 0 |
| new-search-live-news | news | reworded | 3.5 | 1406/145 | 1 -> 1 | 3/4 | 0 -> 0 |
| price-change-news | news | reworded | 4.6 | 1405/238 | 1 -> 1 | 3/3 | 1 -> 1 |

## Original and plain texts

### notebook-indexer-stopped (closing-reply)

Original:

heading:
The zqx-3.7 indexer failed again on this Mac.

body:
Run k7, which saves lessons from finished work, was blocked for 4 minutes because the Map service returned 503. A second route now copies the work with retries, so nothing is lost and tonight's lessons will be saved.

Plain version:

heading:
The service that builds the searchable list [zqx-3.7 indexer] failed again on this Mac.

body:
The task that saves lessons from finished work [k7] was blocked for 4 minutes because a service returned a 503 error. Another route now copies the work and tries again if it fails, so nothing is lost and tonight's lessons will be saved.

Phrases a reader that knows nothing could not follow in the original: zqx-3.7 indexer; k7; Map service

Phrases a reader that knows nothing could not follow in the plain version: none

### cache-warmer-finished (closing-reply)

Original:

body:
The bq-2 cache warmer finished its overnight pass: 12,000 entries were preloaded into the quick-look store before the morning rush, and the store's hit rate is back at 98%. No reader saw a delay while it ran.

Plain version:

body:
The overnight job finished loading 12,000 entries into the fast store before the busy morning. The store is again providing answers for 98% of lookups. No reader experienced a delay while the job ran.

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
Version 2.4.1 is available to people who receive it early.

body:
The fix [atlas/fix-481] stops version 2.4.1 from closing when opened by the 300 people who receive it early. An empty saved list caused the problem, and the first screen can now handle it. You can read what changed at https://example.com/releases/2.4.1.

Phrases a reader that knows nothing could not follow in the original: atlas/fix-481

Phrases a reader that knows nothing could not follow in the plain version: atlas/fix-481

### search-caught-up (closing-reply)

Original:

body:
Search is current again. The reindex cron caught up shard-9 after 2 hours behind, so all 48,000 documents are findable, and tonight's run starts from a clean slate at 03:00.

Plain version:

body:
Search results are up to date again. The scheduled task that updates the search index caught up the part that was 2 hours behind [shard-9], so all 48,000 documents can now be found. Tonight, the task will start fresh at 03:00.

Phrases a reader that knows nothing could not follow in the original: none

Phrases a reader that knows nothing could not follow in the plain version: shard-9

### mail-queue-checked (closing-reply)

Original:

body:
The mail queue is empty. smtp-relay-q held 212 messages for 3 minutes while its connection pool warmed up; all 212 were retried and delivered, and none was lost. You can check the queue yourself:

```
queuectl status smtp-relay-q
```

Plain version:

body:
No outgoing messages are waiting to be sent. The mail service held 212 messages for 3 minutes while it prepared its connections. It then tried all 212 again and delivered them; none was lost. You can check for waiting messages yourself by running:

```
queuectl status smtp-relay-q
```

Phrases a reader that knows nothing could not follow in the original: smtp-relay-q; queuectl

Phrases a reader that knows nothing could not follow in the plain version: queuectl; smtp-relay-q

### choose-the-weekly-report (question)

Original:

body:
The weekly-digest job can send your summary on Friday morning, or the kpi-export can send it on Monday. Which do you prefer?

Question 1: Friday morning, from the weekly-digest job.

Question 2: Monday morning, from the kpi-export.

Plain version:

body:
You can receive your weekly summary on Friday morning or Monday. Which do you prefer?

Question 1: Would you prefer to receive it on Friday morning?

Question 2: Would you prefer to receive it on Monday morning?

Phrases a reader that knows nothing could not follow in the original: kpi-export

Phrases a reader that knows nothing could not follow in the plain version: none

### approve-old-file-archive (question)

Original:

body:
Should the retention sweep rs-4 move files older than 7 years into cold storage? About 40,000 files would move, they would stay readable within 1 day, and nothing would be deleted. You have 90 days to object before the first sweep runs.

Plain version:

body:
Should a scheduled process move files older than 7 years to a different place for storage? About 40,000 files would move, they would remain readable within 1 day, and none would be deleted. You have 90 days to object before the process runs for the first time.

Phrases a reader that knows nothing could not follow in the original: rs-4

Phrases a reader that knows nothing could not follow in the plain version: none

### book-the-workshop-room (question)

Original:

body:
The roomcast-bridge booked Room 4 for Thursday at 14:00, but the projector panel px-2 is still being repaired and will not be ready. Should the workshop move to Room 9, which seats 20 people, or stay in Room 4 without a projector?

Plain version:

body:
The booking tool reserved Room 4 for Thursday at 14:00, but a panel on the projector is still being repaired and will not be ready. Should the workshop move to Room 9, which seats 20 people, or stay in Room 4 without a projector?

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
Plan: move photos to a new storage location [photo-bucket px-9] in 3 steps.

body:
Step 1 on Monday: an automated task [migration job m-12] copies 900,000 photos to the new storage location while keeping the old copies in place. Step 2 on Wednesday: someone checks 10 sample albums by hand. Step 3 next Monday: the old copies are deleted only if every check passes. If a check fails, the move stops and the photos stay where they are.

Phrases a reader that knows nothing could not follow in the original: none

Phrases a reader that knows nothing could not follow in the plain version: none

### ship-version-3-question (release-question)

Original:

body:
Version 3.2.0 is ready on the release train r-18. The new lantern feature flag would reach 5% of accounts first, with a rollback that takes 10 minutes. Should we ship on Thursday, or wait until the flag has been tested on 2 internal accounts for a week?

Plain version:

body:
Version 3.2.0 is ready to release. A switch would turn the new feature on for 5% of accounts first, and the change could be reversed in 10 minutes if something goes wrong. Should we release it on Thursday, or wait until the switch has been tested on 2 accounts within the organization for a week?

Phrases a reader that knows nothing could not follow in the original: release train r-18; lantern feature flag

Phrases a reader that knows nothing could not follow in the plain version: none

### new-search-live-news (news)

Original:

body:
The new search-index v9 is live for all 1,200 teams since Monday. Results now arrive in under 1 second, old saved searches keep working, and the old index will be switched off on 15 February.

Plain version:

body:
Since Monday, all 1,200 teams have been using the new system that provides search results [search-index v9]. Results now arrive in under 1 second, old saved searches still work, and the old search system will be switched off on 15 February.

Phrases a reader that knows nothing could not follow in the original: none

Phrases a reader that knows nothing could not follow in the plain version: none

### price-change-news (news)

Original:

body:
From 1 February the Team plan goes from $12 to $15 a month. The billing meter bm-3 will show the change on the next invoice, and yearly plans keep the $12 price until they renew.

Plain version:

body:
From 1 February, the subscription for teams will cost $15 a month instead of $12. The record that shows the change on your next bill is [bm-3]. If you pay yearly, your price will remain $12 until your subscription renews.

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
