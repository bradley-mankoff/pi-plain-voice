/**
 * plain-voice — enforce plain artifact voice in Pi chat.
 *
 * Adds the voice rules as a system prompt section on `before_agent_start`
 * so every turn writes for a stranger opening the artifact cold: full
 * sentences, full words, concrete actors, each claim beside its
 * evidence. `/voice` reports state; `/voice strict|relaxed|off`
 * changes enforcement for this session only.
 *
 * No automatic gate runs. The agent rewrites on request via skill
 * `plain-voice` and runs `skills/plain-voice/scripts/hygiene_gate.py`
 * before committing docs or sending prose drafts.
 *
 * Closing replies are shown in plain words once the Factory's plain
 * words layer is on. The extension asks `factory plain --mode` before
 * each assistant message begins, so switching the layer counts from the
 * next message, but it waits for that answer only while the last known
 * setting is on and the last ask was answered: while the last known
 * setting is record, off or not yet known, and after an ask has gone
 * unanswered, the ask runs without holding the message up. With the
 * layer on, no streaming text is drawn; when a
 * message finishes without a tool call, the whole reply goes to
 * `factory plain --reply` and a short line, "Writing the plain
 * version", stands in its place until the answer is there, then the
 * plain version only. Where only part of a reply could be reworded,
 * the factory answers with that mix and a reason: the mix is drawn in
 * the place of the whole reply with a "Partly reworded" line and the
 * reason below it, and only a text that is the original again, or no
 * text at all, draws the original marked "Not reworded" with the
 * reason. A reply that ends in a tool call is a progress line and
 * stands as written. With the layer recording or off, replies are
 * still handed over whole and once (the trial records unseen) and
 * are drawn exactly as written. A rewrite that failed, or a command
 * that gives no answer within 10 seconds, draws the original marked
 * "Not reworded" with the reason. An answer is taken as soon as its
 * first complete line has arrived and the command is left to end by
 * itself, because the factory prints its line well before it closes;
 * what it does afterwards, its exit included, changes nothing.
 * `/voice original` switches the pane's reworded replies, mixes
 * included, to their originals, each ending with the line "As the
 * agent wrote it", and the same command again switches back.
 * After a restart, earlier closing replies are put into the
 * table from the session's own messages whatever the setting is, and
 * with the layer on a kept version is looked up the first time such a
 * reply is drawn, in the words the session holds, so nothing is
 * reworded twice. Drawing uses a markdown transformer, which changes
 * only the screen: the messages handed to the model always hold the
 * originals, and this extension never calls a model or the rewriter
 * itself.
 *
 * A drawn text finds its version by its words alone, and by nothing
 * else: pi hands the drawing a text and, for a live message, nothing
 * that says which message it is, so there is one table from a text's
 * key to its version and no order of messages, session id, draw pass
 * or message object is used. Equal words share one version, as they
 * do in the Factory, which keeps versions by their text. The limits
 * that follow are accepted: a progress line with the same words as a
 * closing reply is drawn like it; two replies that differ only in a
 * link target or a diagram share the newer one's version; a reply
 * with an empty key, such as a diagram alone, stands as written.
 */
import { spawn } from "node:child_process";
import { StringDecoder } from "node:string_decoder";

import type { AgentEndEvent, ExtensionAPI, MarkdownTransformContext } from "@earendil-works/pi-coding-agent";

const VOICE = [
	"Plain artifact voice: write for a stranger opening this cold.",
	"Full sentences, full words, concrete actors and actions.",
	"Keep each artifact self-contained, with context restated inside.",
	"State each claim beside its evidence, number, or file path.",
	"Match wording and detail to the reader's stated level.",
	"Give comments as the reason behind the choice and the alternative passed over.",
	"Conclusion first, then evidence. No ceremony, hedging, or summary restatement.",
	"State the outcome, not the deliberation; give the reader only what they need to trust or use it; keep each sentence in the section whose subject it is.",
	"State the chosen thing only; never name the rejected option or use project process words.",
	"No em dashes or en dashes in the final text; use a period, comma, colon, or parentheses.",
	"Name things fully: no coined labels (the gap, the issue, the fix); every comparison names both sides; define a project term before first use.",
	"Deeper checks: skill plain-voice (AI writing patterns in skills/plain-voice/references/ai-patterns.md). Fast check: skills/plain-voice/scripts/hygiene_gate.py.",
].join("\n");

/** What stands on the screen in place of a closing reply while its plain version is being written. */
const PLACEHOLDER = "Writing the plain version";

/** The line ending a reply drawn as the agent wrote it while the originals are switched on. */
const AS_WRITTEN = "As the agent wrote it";

/** How long a `factory plain --reply` answer may take before the original is drawn, marked not reworded. */
const REPLY_TIMEOUT_MS = 10_000;

/** How long the pane can wait for `factory plain --mode` where it waits at all; the setting read is local and quick. */
const MODE_TIMEOUT_MS = 2000;

type Mode = "strict" | "relaxed" | "off";

/** One message of a run, as pi's events report it. */
type RunMessage = AgentEndEvent["messages"][number];

/** The Factory's plain words setting for this Mac, as its command reports it. */
type PlainSetting = "on" | "record" | "off";

/**
 * One closing reply's versions, as every text part of the reply shares
 * them through the table. The reply as written is kept whole, joined
 * with nothing between its parts, because that is the text handed to
 * the factory; the plain version is the whole reply to draw in the
 * first part's place once the factory has answered.
 */
interface ReplyEntry {
	/** The reply as the agent wrote it, every text part joined with nothing between them. */
	original: string;
	/** Whether the plain version is asked for by rewording, or only looked up among kept versions. */
	source: "reply" | "kept";
	/** Pending until the factory has answered, then done either way. */
	state: "pending" | "done";
	/** The setting the answer came back under, or the one known when the ask began. */
	setting: PlainSetting | null;
	/** The whole reply to draw when reworded or partly reworded, or null where the original stands. */
	plain: string | null;
	/** Why the reply, or part of it, was not reworded, in words the person can read; empty when it was, or nothing is shown new. */
	reason: string;
	/** The ask in flight, so a drawn text asks only once and a restart can wait for kept versions. */
	promise: Promise<void> | null;
	/**
	 * The plain version already there when the same words are handed
	 * over again. It stays on screen until the new answer comes; a
	 * failed, partly reworded or missing earlier version leaves this
	 * null, and the waiting line stands instead.
	 */
	previousPlain: string | null;
}

/** What one run of the factory command gave back. */
interface FactoryRun {
	stdout: string;
	code: number | null;
	timedOut: boolean;
	/**
	 * True when stdout holds the first complete line that was a valid
	 * answer, taken before the command closed. The code is then null,
	 * because what the command does afterwards changes nothing, and the
	 * command is left running to end by itself.
	 */
	tookLine: boolean;
}

/** The factory command's answer to one reply, as the agreed form states it. */
interface FactoryResult {
	setting: PlainSetting;
	text: string | null;
	reason: string;
}

/**
 * The closing reply of one assistant message: its text as one whole piece when
 * the message carries no tool call and did not end aborted or in an error, and
 * an empty string otherwise. A message ending in a tool call is a progress
 * line, thinking carries no text, and an aborted or failed ending is not a
 * reply put to the person, so each of those hands over nothing. Text parts are
 * joined with nothing between them, so the reply goes over byte for byte as
 * the agent wrote it; joining with a separator would add characters the
 * reply never had.
 */
function replyTextOf(message: RunMessage): string {
	if (message.role !== "assistant" || message.stopReason === "aborted" || message.stopReason === "error") {
		return "";
	}

	if (message.content.some((part) => part.type === "toolCall")) {
		return "";
	}

	return message.content.flatMap((part) => (part.type === "text" ? [part.text] : [])).join("");
}

/** The non-empty text parts of one assistant message, trimmed, in the order the screen draws them. */
function textPartsOf(message: RunMessage): Array<string> {
	if (message.role !== "assistant") {
		return [];
	}

	return message.content.flatMap((part) => (part.type === "text" && part.text.trim() !== "" ? [part.text.trim()] : []));
}

/**
 * The key of a text part: the part without colour codes, link targets,
 * dollar escapes, mermaid blocks and lines that begin and end with a
 * backtick, and of what remains only the letters and digits. The same
 * function makes the key when a message finishes and when a text is
 * drawn, so a reply another transformer changed first (links added,
 * a dollar escaped, a mermaid block drawn as diagram rows) still
 * finds its version. A mermaid fence's language name is trimmed,
 * matched in any letter case and taken as its first word, as pi
 * takes it, so a fence written mermaid, Mermaid, with a space before
 * the name or with words after it leaves the key whole, as do the
 * diagram rows pi writes in their place.
 */
function textKey(text: string): string {
	const uncoloured = text
		.split("\u001b[")
		.map((part, index) => (index === 0 ? part : part.replace(/^[0-9;]*m/, "")))
		.join("");

	const unlinked = uncoloured.replaceAll(/\[([^\]\n]*)\]\((?:<[^>\n]*>|[^)\n]*)\)/g, "$1").replaceAll(String.raw`\$`, "$");

	const keptLines: Array<string> = [];
	let inMermaid = false;
	let fenceChar = "";
	let fenceLength = 0;

	for (const line of unlinked.split("\n")) {
		const trimmed = line.trim();

		if (!inMermaid) {
			const opening = trimmed.match(/^(`{3,}|~{3,})(.*)$/);

			if (opening !== null && (opening[2] ?? "").trim().split(/\s+/, 1)[0]?.toLowerCase() === "mermaid") {
				inMermaid = true;
				fenceChar = (opening[1] ?? "").charAt(0);
				fenceLength = (opening[1] ?? "").length;

				continue;
			}

			keptLines.push(line);

			continue;
		}

		const closing = fenceChar === "~" ? /^~+$/ : /^`+$/;

		if (closing.test(trimmed) && trimmed.length >= fenceLength) {
			inMermaid = false;
		}
	}

	const withoutDiagrams = keptLines.filter((line) => {
		const trimmed = line.trim();
		const isDiagramRow = trimmed.length >= 2 && trimmed.startsWith("`") && trimmed.endsWith("`");

		return !isDiagramRow;
	});

	return withoutDiagrams.join("\n").replaceAll(/[^\p{L}\p{N}]/gu, "");
}

/**
 * The agent name of a Manager's own pane, or an empty string elsewhere.
 * A Manager is the process its launcher became: the launcher exports
 * FACTORY_PM_AGENT with its number in FACTORY_MANAGER_PID and then
 * becomes pi, which keeps that number, so only a process carrying its
 * launcher's number is the Manager. An agent the Manager sent inherits
 * the name but runs under a number of its own, and the person's own pi
 * sessions carry neither variable, so both hand over without a pane name
 * and the Factory adds no background for them.
 */
function paneAgent(): string {
	const label = process.env.FACTORY_PM_AGENT ?? "";

	return label !== "" && process.env.FACTORY_MANAGER_PID === String(process.pid) ? label : "";
}

/** The arguments for asking the factory about one reply, kept versions only when asked. */
function replyArgs(kept: boolean): Array<string> {
	const pane = paneAgent();
	const args = kept ? ["plain", "--reply", "--kept"] : ["plain", "--reply"];

	return pane === "" ? args : [...args, "--pane", pane];
}

/**
 * Reads one factory answer into the agreed form. Anything else is null, so a
 * malformed answer draws the original exactly as a failed command does.
 */
function parseFactoryResult(stdout: string): FactoryResult | null {
	let parsed: unknown;

	try {
		parsed = JSON.parse(stdout);
	} catch {
		return null;
	}

	if (parsed === null || Object(parsed) !== parsed || !("setting" in parsed)) {
		return null;
	}

	const setting = parsed.setting;

	if (setting !== "on" && setting !== "record" && setting !== "off") {
		return null;
	}

	const rawText = "text" in parsed ? parsed.text : null;

	const text =
		rawText === null || rawText === undefined || rawText !== String(rawText) ? null : String(rawText);

	const reason = "reason" in parsed ? String(parsed.reason ?? "") : "";

	return { setting, text, reason };
}

/**
 * Runs the factory command with one input and waits for its answer. The
 * first complete line, ended by a line break, that is a valid answer is
 * taken at once and the command is left running to end by itself, because
 * the factory prints its line well before it closes and what it does
 * afterwards, its exit included, changes nothing. An answer with no line
 * break at its end is taken when the command closes with exit 0, as
 * before. When no complete valid line has come within the time allowed,
 * the whole process group is ended. A missing command gives null. The
 * caller decides what an unanswered command means for what is drawn.
 */
function runFactory(args: Array<string>, input: string, timeoutMs: number): Promise<FactoryRun | null> {
	return new Promise((resolve) => {
		let child;

		try {
			child = spawn("factory", args, { detached: true, stdio: ["pipe", "pipe", "ignore"] });
		} catch {
			resolve(null);

			return;
		}

		let stdout = "";
		let scannedTo = 0;
		let settled = false;
		let timedOut = false;
		const decoder = new StringDecoder("utf8");

		const timer = setTimeout(() => {
			timedOut = true;

			try {
				if (child.pid !== undefined) {
					process.kill(-child.pid, "SIGKILL");
				} else {
					child.kill("SIGKILL");
				}
			} catch {
				child.kill("SIGKILL");
			}

			// Settle here rather than on close: a process left behind in the group holding the output open must not hold the pane.
			finish({ stdout, code: null, timedOut: true, tookLine: false });
		}, timeoutMs);

		const finish = (run: FactoryRun | null): void => {
			if (settled) {
				return;
			}

			settled = true;
			clearTimeout(timer);
			resolve(run);
		};

		child.on("error", () => {
			finish(null);
		});
		child.stdout?.on("data", (chunk: Buffer) => {
			// After the answer is taken, later output changes nothing; the
			// handler still drains the pipe, so the command is left to end
			// by itself even if it writes more.
			if (settled) {
				return;
			}

			// Only the one-line answer is read; a command that streams without ending is cut off here, and at the timeout.
			if (stdout.length < 1_000_000) {
				stdout += decoder.write(chunk);
			}

			let lineEnd = stdout.indexOf("\n", scannedTo);

			while (lineEnd !== -1) {
				const line = stdout.slice(scannedTo, lineEnd);
				scannedTo = lineEnd + 1;

				if (parseFactoryResult(line) !== null) {
					finish({ stdout: line, code: null, timedOut: false, tookLine: true });

					return;
				}

				lineEnd = stdout.indexOf("\n", scannedTo);
			}
		});
		child.stdin?.on("error", () => {});
		child.on("close", (code) => {
			const rest = decoder.end();

			if (stdout.length < 1_000_000) {
				stdout += rest;
			}

			finish({ stdout, code, timedOut, tookLine: false });
		});
		child.stdin?.end(input);
	});
}

export default function plainVoiceExtension(pi: ExtensionAPI): void {
	let mode: Mode = "strict";

	/** Whether `/voice original` currently switches this pane's reworded replies back to their originals. */
	let showOriginal = false;

	/** The plain words setting last asked of the factory, or null before the first answer. */
	let knownSetting: PlainSetting | null = null;

	/** The mode ask in flight, shared so one message beginning asks once. */
	let modePromise: Promise<void> | null = null;

	/**
	 * Whether the last mode ask gave no usable answer, by hanging, failing
	 * or being absent. Once true the pane stops waiting for mode answers
	 * even where the last known setting is on, so one unanswered ask cannot
	 * delay every message that follows it. Only a usable mode answer clears
	 * it: a reply answer also names the setting, but the factory can answer
	 * a reply while its mode ask hangs, and clearing on that alone would
	 * start the waits again.
	 */
	let modeUnanswered = false;

	/**
	 * The one table from a text part's key to its version, with the
	 * part's place in its reply. Every text part of a closing reply is
	 * in the table: the first part is drawn as the waiting line or the
	 * plain version, the later ones as nothing while a plain version
	 * stands, and a part with an empty key is never entered, so it
	 * stands as written.
	 */
	const byTextKey = new Map<string, { entry: ReplyEntry; first: boolean; last: boolean }>();

	/** How many kept lookups run at once, so a long conversation's redraw asks in small turns. */
	const KEPT_IN_FLIGHT = 4;
	let keptActive = 0;
	const keptWaiting: Array<() => void> = [];

	/** Takes a place among the kept lookups running now, waiting for one to finish. */
	const acquireKept = (): Promise<void> => {
		if (keptActive < KEPT_IN_FLIGHT) {
			keptActive += 1;

			return Promise.resolve();
		}

		return new Promise((resolve) => {
			keptWaiting.push(() => {
				keptActive += 1;
				resolve();
			});
		});
	};

	/** Frees a kept lookup's place for the next waiting one. */
	const releaseKept = (): void => {
		keptActive -= 1;
		keptWaiting.shift()?.();
	};

	/** The terminal, captured from an empty widget, so an answer arriving later redraws the pane without a key. */
	let capturedTui: { invalidate(): void; requestRender(): void } | null = null;
	let redrawPending = false;

	/** Asks the screen to draw again once, after the current tick, so a plain version takes its place unasked. */
	const requestRedraw = (): void => {
		if (capturedTui === null || redrawPending) {
			return;
		}

		redrawPending = true;
		queueMicrotask(() => {
			redrawPending = false;
			capturedTui?.invalidate();
			capturedTui?.requestRender();
		});
	};

	/** Asks the factory for the setting before a message begins, so switching counts from the next one. */
	const refreshMode = (): Promise<void> => {
		if (modePromise !== null) {
			return modePromise;
		}

		modePromise = (async () => {
			let answered = false;

			try {
				const run = await runFactory(["plain", "--mode"], "", MODE_TIMEOUT_MS);

				if (run !== null && !run.timedOut && (run.tookLine || run.code === 0)) {
					const parsed = parseFactoryResult(run.stdout);

					if (parsed !== null) {
						const changed = knownSetting !== parsed.setting;

						knownSetting = parsed.setting;
						answered = true;

						// Pi draws the restored history once before this answer lands and caches
						// that drawing, so a changed setting must ask for a redraw: only then
						// does the transformer run again with the setting known, start the kept
						// lookups it held back while the setting was unknown, and draw the
						// plain versions once those answers land.
						if (changed) {
							requestRedraw();
						}
					}
				}
			} catch {
				// The setting stays as last known, so the message begins with text drawn as written.
			}

			modeUnanswered = !answered;
		})().finally(() => {
			modePromise = null;
		});

		return modePromise;
	};

	/**
	 * Starts the mode ask at a point where the pane must know the setting
	 * before it draws or carries on: a message beginning, and the start of
	 * the session. Pi awaits these handlers, so waiting here holds the
	 * message itself up. The pane therefore waits only where the waiting
	 * decides what is drawn: while the last known setting is on and the
	 * last ask was answered, because then a switch off must be learned
	 * before streaming text is held back. While the last known setting is
	 * record, off or not yet known, and after an ask has gone unanswered,
	 * the ask runs on without waiting; a switch to on is then learned from
	 * that same ask, and from a reply's own answer, without any message
	 * having been held up for it.
	 */
	const askModeBeforeStart = async (): Promise<void> => {
		if (knownSetting === "on" && !modeUnanswered) {
			await refreshMode();

			return;
		}

		void refreshMode();
	};

	/** Settles one entry from a failed or unanswered ask: marked only where the layer is on, untouched elsewhere. */
	const failEntry = (entry: ReplyEntry, timedOut: boolean): void => {
		entry.state = "done";

		if (entry.setting === "on" || knownSetting === "on") {
			entry.setting = "on";
			entry.plain = entry.original;
			entry.reason =
				entry.source === "kept" ? "" : timedOut ? "the plain version was not written in time" : "the plain version could not be written";
		} else {
			entry.setting = knownSetting;
			entry.plain = null;
			entry.reason = "";
		}
	};

	/**
	 * Settles a failed ask. A failed ask carries no setting of its own, so
	 * where the setting is not yet known the mark depends on a mode answer
	 * that may still be on its way from the ask started before the message
	 * began. Waiting for that answer here delays nothing the person waits
	 * for: this runs in the ask's own background chain, after the message
	 * has finished, and where a mode ask is already in flight that same
	 * ask is the one waited for. Where none is in flight, the last known
	 * setting stands, as it did before asks ran in the background.
	 */
	const settleFailedEntry = async (entry: ReplyEntry, timedOut: boolean): Promise<void> => {
		const pendingModeAsk = modePromise;

		if (entry.setting !== "on" && knownSetting === null && pendingModeAsk !== null) {
			await pendingModeAsk;
		}

		failEntry(entry, timedOut);
	};

	/** Settles one entry from the factory's answer and redraws, so the plain version takes its place without a key. */
	const answerEntry = async (entry: ReplyEntry, run: FactoryRun | null): Promise<void> => {
		if (run === null || run.timedOut || (!run.tookLine && run.code !== 0)) {
			await settleFailedEntry(entry, run?.timedOut ?? false);

			return;
		}

		const parsed = parseFactoryResult(run.stdout);

		if (parsed === null) {
			await settleFailedEntry(entry, false);

			return;
		}

		entry.state = "done";
		entry.setting = parsed.setting;
		entry.plain = parsed.text;
		entry.reason =
			parsed.setting === "on" ? parsed.reason || (parsed.text === null ? "the plain version could not be written" : "") : "";
		knownSetting = parsed.setting;
		requestRedraw();
	};

	/** Asks the factory to reword one reply, or only to look up its kept version, and settles its entry either way. */
	const startAsk = (entry: ReplyEntry): void => {
		entry.promise = (async () => {
			let acquired = false;

			try {
				if (entry.source === "kept") {
					await acquireKept();
					acquired = true;
				}

				const run = await runFactory(replyArgs(entry.source === "kept"), entry.original, REPLY_TIMEOUT_MS);
				await answerEntry(entry, run);
			} catch {
				await settleFailedEntry(entry, false);
			} finally {
				if (acquired) {
					releaseKept();
				}
			}

			requestRedraw();
		})();
	};

	/**
	 * Puts one closing reply into the table, every text part of it with
	 * its place among the parts that have a key, and for a reply asking
	 * to be reworded starts the ask. The same words handed over again
	 * replace the version there and are asked for again; a plain
	 * version already there, or the one a still-waiting entry is
	 * showing in its place, stays in the new entry as the one to draw
	 * until its answer comes. A kept version is not asked for here: it
	 * is looked up the first time the reply is drawn with the layer on.
	 */
	const registerReply = (original: string, parts: Array<string>, source: "reply" | "kept"): ReplyEntry => {
		const ownParts = parts.length === 0 ? [original.trim()] : parts;

		// Two parts of this same reply with the same words share the first
		// part's slot, or neither would draw the plain version.
		const seenKeys = new Set<string>();

		const keyedParts = ownParts.flatMap((part, index) => {
			const key = textKey(part);

			if (key === "" || seenKeys.has(key)) {
				return [];
			}

			seenKeys.add(key);

			return [{ key, index }];
		});

		const firstKeyed = keyedParts[0];

		const existing = firstKeyed === undefined ? undefined : byTextKey.get(firstKeyed.key);

		let previousPlain: string | null = null;

		if (existing !== undefined && existing.entry.original === original) {
			if (existing.entry.state === "pending") {
				previousPlain = existing.entry.previousPlain;
			} else if (
				existing.entry.setting === "on" &&
				existing.entry.reason === "" &&
				existing.entry.plain !== null &&
				existing.entry.plain !== existing.entry.original
			) {
				previousPlain = existing.entry.plain;
			}
		}

		const entry: ReplyEntry = {
			original,
			source,
			state: "pending",
			setting: knownSetting,
			plain: null,
			reason: "",
			promise: null,
			previousPlain,
		};

		for (const { key, index } of keyedParts) {
			byTextKey.set(key, { entry, first: index === firstKeyed?.index, last: index === keyedParts.at(-1)?.index });
		}

		if (source === "reply") {
			startAsk(entry);
		}

		return entry;
	};

	// Drawing is the transformer's alone. While a message streams with the
	// layer on, its text is held back whole. Once complete, a progress
	// line whose words are no closing reply's and every reply under
	// recording or off stand as written; a closing reply under on
	// stands as the short line until its plain version is there, then
	// as that version only, its later text parts giving way to it. A
	// partly reworded reply stands the same way, as its mix in its
	// first part's place with its Partly reworded line below it. A
	// reply that was not reworded, or whose plain version is the
	// original again, stands part by part as written, with any mark
	// after its last part. A text with no key in the table, or an
	// empty key, stands as written.
	pi.registerMarkdownTransformer((markdown, context: MarkdownTransformContext) => {
		const { messageType, isStreaming } = context;

		if (messageType !== "assistant") {
			return markdown;
		}

		if (isStreaming) {
			return knownSetting === "on" ? "" : markdown;
		}

		const key = textKey(markdown);

		if (key === "") {
			return markdown;
		}

		const slot = byTextKey.get(key);

		if (slot === undefined) {
			return markdown;
		}

		const { entry, first, last } = slot;

		if (entry.source === "kept" && entry.state === "pending" && entry.promise === null && knownSetting === "on") {
			startAsk(entry);
		}

		// A filled reason alone does not say the text is the original: only
		// comparing the two does, so a mix (a different text with a reason)
		// is drawn as a reworded reply, and anything else is not reworded.
		const mixText =
			entry.state === "done" &&
			entry.setting === "on" &&
			entry.reason !== "" &&
			entry.plain !== null &&
			entry.plain !== entry.original
				? entry.plain
				: null;

		const isMix = mixText !== null;

		const plainNow =
			entry.state === "pending"
				? entry.previousPlain
				: entry.setting === "on" && (entry.reason === "" || isMix)
					? entry.plain
					: null;

		const hasPlain = plainNow !== null && plainNow !== entry.original;

		if (showOriginal) {
			if (entry.state === "done" && entry.setting === "on" && entry.reason !== "" && !isMix) {
				return last ? `${markdown}\n\nNot reworded: ${entry.reason}` : markdown;
			}

			return hasPlain && last ? `${markdown}\n\n${AS_WRITTEN}` : markdown;
		}

		if (entry.state === "pending") {
			if (entry.previousPlain !== null) {
				return first ? entry.previousPlain : "";
			}

			if (entry.source === "kept") {
				return markdown;
			}

			return entry.setting === "on" || knownSetting === "on" ? (first ? PLACEHOLDER : "") : markdown;
		}

		if (entry.setting !== "on") {
			return markdown;
		}

		if (entry.reason !== "") {
			if (mixText !== null) {
				return first ? `${mixText}\n\nPartly reworded: ${entry.reason}` : "";
			}

			return last ? `${markdown}\n\nNot reworded: ${entry.reason}` : markdown;
		}

		if (entry.plain === null || entry.plain === entry.original) {
			return markdown;
		}

		return first ? entry.plain : "";
	});

	// Asked before a message begins, so the pane knows whether to hold its text back while it streams. The ask is awaited only where the last known setting is on and the last ask was answered (see askModeBeforeStart), so a hanging, failing or absent factory delays no message under record, off or an unknown setting, and no message at all after an ask has gone unanswered.
	pi.on("message_start", async (event, ctx) => {
		if (ctx.mode !== "tui" || event.message.role !== "assistant") {
			return;
		}

		await askModeBeforeStart();
	});

	// A finished message is handed over as it finishes: a prompt typed while
	// the agent worked can carry on after a finished reply, and that reply
	// and the later one are then each handed over once. The ask is started
	// and not awaited, so the short line can stand while the plain version
	// is written. This handler returns nothing, so the message the model
	// reads is never replaced. A message that is no closing reply goes
	// into no table, so its words stand as written unless they are a
	// closing reply's words too.
	pi.on("message_end", async (event, ctx) => {
		if (ctx.mode !== "tui") {
			return;
		}

		const text = replyTextOf(event.message);

		if (text.trim() === "") {
			return;
		}

		registerReply(text, textPartsOf(event.message), "reply");
	});

	// On startup the pane captures the terminal for later redraws, asks
	// the setting, and puts every earlier closing reply of the
	// conversation into the table from the session's own messages,
	// whatever the setting is. Every session entry is read, on every
	// branch and past every compaction, not only the current branch's
	// context, so moving to another branch later still finds them.
	// Their kept versions are looked up only when drawn with the layer
	// on, so a restart rewords nothing.
	pi.on("session_start", async (_event, ctx) => {
		if (ctx.mode !== "tui") {
			return;
		}

		try {

			// An empty widget below the editor draws nothing and takes no row; it is only how an extension gets the terminal.
			ctx.ui.setWidget?.(
				"plain-voice",
				(tui) => {
					capturedTui = tui;

					return { render: () => [], invalidate: () => {} };
				},
				{ placement: "belowEditor" },
			);
		} catch {
			// Without the terminal, later answers still land on the next draw.
		}

		await askModeBeforeStart();

		for (const sessionEntry of ctx.sessionManager?.getEntries() ?? ctx.sessionManager?.buildContextEntries() ?? []) {
			if (sessionEntry.type !== "message") {
				continue;
			}

			const text = replyTextOf(sessionEntry.message);

			if (text.trim() === "") {
				continue;
			}

			registerReply(text, textPartsOf(sessionEntry.message), "kept");
		}
	});

	// A section, not a returned `systemPrompt`: returning one freezes the prompt as it
	// stands, so sections that extensions loaded later add (stretchtext's guide) never
	// reach the model. A section key also keeps a second loaded copy from doubling it.
	pi.on("before_agent_start", async (event) => {
		const sections = event.systemPromptOptions.sections;

		if (mode === "off") {
			delete sections.plain_voice;

			return;
		}

		sections.plain_voice =
			mode === "strict"
				? VOICE
				: "Plain artifact voice (relaxed): full sentences, concrete actors, claims beside evidence.";
	});

	pi.registerCommand("voice", {
		description: "Show or set plain-voice enforcement (strict|relaxed|off, session only), or switch replies between plain and original",
		handler: async (args, ctx) => {
			const want = args.trim().toLowerCase();

			if (want === "original") {
				showOriginal = !showOriginal;
				ctx.ui.notify(showOriginal ? "plain-voice: showing originals" : "plain-voice: showing plain versions", "info");
				requestRedraw();

				return;
			}

			if (want === "strict" || want === "relaxed" || want === "off") {
				mode = want;
				ctx.ui.notify(`plain-voice: ${mode}`, "info");

				return;
			}

				ctx.ui.notify(`plain-voice: ${mode} (strict|relaxed|off|original)`, "info");
		},
	});
}
