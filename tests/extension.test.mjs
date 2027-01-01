/**
 * Tests for extensions/plain-voice.ts, driven through the ExtensionAPI pi
 * gives it, with a stand-in `factory` first on PATH that writes down its
 * arguments and standard input. The stand-in answers `plain --mode` with
 * the setting its mode names, `plain --reply` with a plain version or a
 * reason, and `plain --reply --kept` from kept versions only. Modes:
 * record, off, on, on-slow (a reply after 500ms), on-slower (after
 * 2s), on-failed (a reason), on-null-failed (no text and a reason),
 * on-partly (a mix and a reason), on-command-fails (an exit),
 * on-garbage (an answer in no agreed shape), on-hang-reply (no answer
 * to a reply) and hang (no answer to any call, --mode included),
 * on-half-hang-reply (half a line, then no answer),
 * on-late-close (the line at once, closing only after 12s),
 * on-split-line (the line in two pieces, then a late close),
 * on-late-write (the line at once, then new files in the test folder),
 * hang-mode (no answer to --mode), fail.
 * All texts are made up.
 */

import assert from "node:assert/strict";
import { existsSync, mkdtempSync, readFileSync, renameSync, rmSync, writeFileSync, mkdirSync, chmodSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import plainVoiceExtension from "../extensions/plain-voice.ts";

const REPLY = "The notebooks indexer failed again on this Mac, so lessons stopped saving for six hours. Nothing was lost because a second copy route kept working.";

const PLAIN_REPLY = "The notebook indexer stopped again on this Mac, so lessons stopped saving for six hours. Nothing was lost because a second copy route kept working.";

const REPLY_2 = "The backup copy kept the lessons safe while the indexer was down, and retries will replay the missing hours tonight.";

const PLAIN_REPLY_2 = "A second copy kept the lessons safe while the indexer was down. Retries will save the missing hours tonight.";

const REPLY_MARKS = "The indexer stopped {{for six hours|for six hours while nobody was looking at the Mac}} and lessons stopped saving.";

const PLAIN_REPLY_MARKS = "The notebook indexer stopped {{for six hours today|for six hours today while nobody was looking at the Mac}}, and lessons stopped saving.";

const REPLY_SPLIT = "First part of the answer. Second part follows.";
const PLAIN_REPLY_SPLIT = "The plain answer has two parts.";
const LINKS_REPLY = "The run cost $12 and nothing was lost. See madeup-abc.1 and README.md.";
const PLAIN_LINKS_REPLY = "The run cost twelve dollars and nothing was lost. See the made-up record and the notes file.";
const MERMAID_REPLY = "The flow is:\n\n```mermaid\ngraph TD\n A-->B\n```\n\nNothing was lost.";
const PLAIN_MERMAID_REPLY = "The flow works like this:\n\n```mermaid\ngraph TD\n A-->B\n```\n\nNothing was lost.";
const DONE_REPLY = "Done.";
const PLAIN_DONE_REPLY = "All finished.";
const TESTS_PASS = "Tests pass.";
const PLAIN_TESTS_PASS = "All tests pass.";
const MERMAID_TILDE_REPLY = "The flow is:\n\n~~~mermaid\ngraph TD\n A-->B\n~~~\n\nNothing was lost.";
const PLAIN_MERMAID_TILDE_REPLY = "The flow works like this:\n\n~~~mermaid\ngraph TD\n A-->B\n~~~\n\nNothing was lost.";
const MERMAID_CAPS_REPLY = "The flow is:\n\n```Mermaid\ngraph TD\n A-->B\n```\n\nNothing was lost.";
const PLAIN_MERMAID_CAPS_REPLY = "The flow works like this:\n\n```Mermaid\ngraph TD\n A-->B\n```\n\nNothing was lost.";
const MERMAID_SPACE_REPLY = "The flow is:\n\n``` mermaid\ngraph TD\n A-->B\n```\n\nNothing was lost.";
const PLAIN_MERMAID_SPACE_REPLY = "The flow works like this:\n\n``` mermaid\ngraph TD\n A-->B\n```\n\nNothing was lost.";
const MERMAID_TWO_REPLY = "The flow is:\n\n```mermaid\ngraph TD\n A-->B\n```\n```mermaid\ngraph TD\n A-->B\n```\n\nNothing was lost.";
const PLAIN_MERMAID_TWO_REPLY = "The flow works like this:\n\n```mermaid\ngraph TD\n A-->B\n```\n```mermaid\ngraph TD\n A-->B\n```\n\nNothing was lost.";
const LINKS_MERMAID_REPLY = "The run cost $12 and nothing was lost. See README.md.\n\n```mermaid\ngraph TD\n A-->B\n```\n\nNothing was lost.";
const PLAIN_LINKS_MERMAID_REPLY = "The run cost twelve dollars and nothing was lost. See the notes file.\n\n```mermaid\ngraph TD\n A-->B\n```\n\nNothing was lost.";
const MERMAID_TITLE_REPLY = "The flow is:\n\n```mermaid title=Flow\ngraph TD\n A-->B\n```\n\nNothing was lost.";
const PLAIN_MERMAID_TITLE_REPLY = "The flow works like this:\n\n```mermaid title=Flow\ngraph TD\n A-->B\n```\n\nNothing was lost.";
const DIAGRAM_FIRST_PART = "```mermaid\ngraph TD\n A-->B\n```";
const DIAGRAM_FIRST_REPLY = DIAGRAM_FIRST_PART + "Nothing was lost.";
const PLAIN_DIAGRAM_FIRST_REPLY = "```mermaid\ngraph TD\n A-->B\n```\n\nEverything is safe.";
const TWOPART_REPLY = "All is checked.Nothing waits on you.";
const PLAIN_TWOPART_REPLY = "Everything is checked. Nothing is waiting on you.";
const EQUAL_PARTS_REPLY = "Done.Done.";
const PLAIN_EQUAL_PARTS_REPLY = "All finished. All finished.";
const NOTHING_REPLY = "Nothing waits on you.";
const PLAIN_NOTHING_REPLY = "Nothing is waiting on you.";
const MIX_REPLY = "A second copy kept the lessons safe while the indexer was down, and retries will replay the missing hours tonight.";
const MIX_TWOPART_REPLY = "Everything is checked. Nothing waits on you.";
const PARTLY_REASON = "part of the reply was already in plain words";
const PARTLY_BY_ORIGINAL = { [REPLY_2]: MIX_REPLY, [TWOPART_REPLY]: MIX_TWOPART_REPLY };
const PLAIN_BY_ORIGINAL = { [REPLY]: PLAIN_REPLY, [REPLY_2]: PLAIN_REPLY_2, [REPLY_MARKS]: PLAIN_REPLY_MARKS, [REPLY_SPLIT]: PLAIN_REPLY_SPLIT, [LINKS_REPLY]: PLAIN_LINKS_REPLY, [MERMAID_REPLY]: PLAIN_MERMAID_REPLY, [DONE_REPLY]: PLAIN_DONE_REPLY, [TESTS_PASS]: PLAIN_TESTS_PASS, [MERMAID_TILDE_REPLY]: PLAIN_MERMAID_TILDE_REPLY, [MERMAID_CAPS_REPLY]: PLAIN_MERMAID_CAPS_REPLY, [MERMAID_SPACE_REPLY]: PLAIN_MERMAID_SPACE_REPLY, [MERMAID_TWO_REPLY]: PLAIN_MERMAID_TWO_REPLY, [LINKS_MERMAID_REPLY]: PLAIN_LINKS_MERMAID_REPLY, [MERMAID_TITLE_REPLY]: PLAIN_MERMAID_TITLE_REPLY, [TWOPART_REPLY]: PLAIN_TWOPART_REPLY, [EQUAL_PARTS_REPLY]: PLAIN_EQUAL_PARTS_REPLY, [DIAGRAM_FIRST_REPLY]: PLAIN_DIAGRAM_FIRST_REPLY, [NOTHING_REPLY]: PLAIN_NOTHING_REPLY };

const BASELINE_VOICE = `Plain artifact voice: write for a stranger opening this cold.
Full sentences, full words, concrete actors and actions.
Keep each artifact self-contained, with context restated inside.
State each claim beside its evidence, number, or file path.
Match wording and detail to the reader's stated level.
Give comments as the reason behind the choice and the alternative passed over.
Conclusion first, then evidence. No ceremony, hedging, or summary restatement.
State the outcome, not the deliberation; give the reader only what they need to trust or use it; keep each sentence in the section whose subject it is.
State the chosen thing only; never name the rejected option or use project process words.
No em dashes or en dashes in the final text; use a period, comma, colon, or parentheses.
Name things fully: no coined labels (the gap, the issue, the fix); every comparison names both sides; define a project term before first use.
Deeper checks: skill plain-voice (AI writing patterns in skills/plain-voice/references/ai-patterns.md). Fast check: skills/plain-voice/scripts/hygiene_gate.py.`;

const STANDIN_FACTORY = `#!/usr/bin/env node
const fs = require("node:fs");
const path = require("node:path");
const PLAIN_BY_ORIGINAL = ${JSON.stringify(PLAIN_BY_ORIGINAL)};
const PARTLY_BY_ORIGINAL = ${JSON.stringify(PARTLY_BY_ORIGINAL)};
const PARTLY_REASON = ${JSON.stringify(PARTLY_REASON)};
let stdin = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (chunk) => { stdin += chunk; });
process.stdin.on("end", () => {
	const log = process.env.FAKE_FACTORY_LOG;
	if (log) {
		fs.appendFileSync(log, JSON.stringify({ argv: process.argv.slice(2), stdin }) + "\\n");
	}
	const argv = process.argv.slice(2);
	const mode = process.env.FAKE_FACTORY_MODE || "record";
	const settingFor = (value) => (value.startsWith("on") ? "on" : value === "record" || value === "off" ? value : "record");
	const plainFor = (text) => (Object.prototype.hasOwnProperty.call(PLAIN_BY_ORIGINAL, text) ? PLAIN_BY_ORIGINAL[text] : text);
	const partlyFor = (text) => (Object.prototype.hasOwnProperty.call(PARTLY_BY_ORIGINAL, text) ? PARTLY_BY_ORIGINAL[text] : text);
	const send = (value) => process.stdout.write(JSON.stringify(value) + "\\n");
	if (mode === "hang") {
		if (process.env.FAKE_FACTORY_PID) {
			fs.writeFileSync(process.env.FAKE_FACTORY_PID, String(process.pid));
		}
		setTimeout(() => {}, 30000);
		return;
	}
	if (mode === "hang-mode" && argv[1] === "--mode") {
		if (process.env.FAKE_FACTORY_PID) {
			fs.writeFileSync(process.env.FAKE_FACTORY_PID, String(process.pid));
		}
		setTimeout(() => {}, 30000);
		return;
	}
	if (argv[1] === "--mode") {
		send({ setting: settingFor(mode) });
		return;
	}
	if (argv.includes("--kept")) {
		const setting = settingFor(mode);
		if (mode === "on-partly" && setting === "on") {
			send({ setting, text: partlyFor(stdin), reason: PARTLY_REASON });
		} else {
			send({ setting, text: setting === "on" ? (stdin === "Nothing waits on you." ? stdin : plainFor(stdin)) : null, reason: "" });
		}
		return;
	}
	if (mode === "on-half-hang-reply") {
		if (process.env.FAKE_FACTORY_PID) {
			fs.writeFileSync(process.env.FAKE_FACTORY_PID, String(process.pid));
		}
		process.stdout.write('{"setting":"on","text":"half a plain version');
		setTimeout(() => {}, 30000);
		return;
	}
	if (mode === "on-late-close") {
		if (process.env.FAKE_FACTORY_PID) {
			fs.writeFileSync(process.env.FAKE_FACTORY_PID, String(process.pid));
		}
		send({ setting: "on", text: partlyFor(stdin), reason: PARTLY_REASON });
		setTimeout(() => { process.exit(9); }, 12000);
		return;
	}
	if (mode === "on-split-line") {
		if (process.env.FAKE_FACTORY_PID) {
			fs.writeFileSync(process.env.FAKE_FACTORY_PID, String(process.pid));
		}
		const line = JSON.stringify({ setting: "on", text: plainFor(stdin), reason: "" }) + String.fromCharCode(10);
		const cut = Math.floor(line.length / 2);
		process.stdout.write(line.slice(0, cut));
		setTimeout(() => { process.stdout.write(line.slice(cut)); setTimeout(() => {}, 4000); }, 300);
		return;
	}
	if (mode === "on-hang-reply") {
		if (process.env.FAKE_FACTORY_PID) {
			fs.writeFileSync(process.env.FAKE_FACTORY_PID, String(process.pid));
		}
		setTimeout(() => {}, 30000);
		return;
	}
	if (mode === "fail" || mode === "on-command-fails") {
		process.stderr.write("stand-in factory failed\\n");
		process.exit(9);
	}
	if (mode === "on-garbage") {
		send("not the agreed object");
		return;
	}
	if (mode === "on-failed") {
		send({ setting: "on", text: stdin, reason: "the model gave nothing" });
		return;
	}
	if (mode === "on-null-failed") {
		send({ setting: "on", text: null, reason: "the model gave nothing" });
		return;
	}
	if (mode === "on-partly") {
		send({ setting: "on", text: partlyFor(stdin), reason: PARTLY_REASON });
		return;
	}
	if (mode === "on-late-write") {
		send({ setting: "on", text: plainFor(stdin), reason: "" });
		if (log) {
			let written = 0;
			const timer = setInterval(() => {
				written += 1;
				if (written > 500) {
					clearInterval(timer);
					return;
				}
				fs.writeFileSync(path.join(path.dirname(log), "late-write-" + written + ".txt"), "x\\n");
			}, 2);
		}
		return;
	}
	const setting = settingFor(mode);
	if (setting === "on") {
		const answer = () => send({ setting: "on", text: plainFor(stdin), reason: "" });
		if (mode === "on-slower") {
			setTimeout(answer, 2000);
		} else if (mode === "on-slow") {
			setTimeout(answer, 500);
		} else {
			answer();
		}
		return;
	}
	send({ setting, text: null, reason: "" });
});
`;

const ENV_KEYS = ["PATH", "FAKE_FACTORY_LOG", "FAKE_FACTORY_MODE", "FAKE_FACTORY_PID", "FACTORY_PM_AGENT", "FACTORY_MANAGER_PID"];

async function delay(milliseconds) {
	await new Promise((resolve) => {
		setTimeout(resolve, milliseconds);
	});
}

/** One fake pi: it records the handlers and transformers the extension registers. */
function makeHarness(t) {
	const dir = mkdtempSync(join(tmpdir(), "plain-voice-extension-"));
	const binDir = join(dir, "bin");
	const emptyDir = join(dir, "empty-bin");
	mkdirSync(binDir, { recursive: true });
	mkdirSync(emptyDir, { recursive: true });
	const standin = join(binDir, "factory");
	writeFileSync(standin, STANDIN_FACTORY);
	chmodSync(standin, 0o755);
	const log = join(dir, "factory-calls.jsonl");
	const pidFile = join(dir, "factory.pid");
	const savedEnv = { ...process.env };
	const handlers = new Map();
	const transformers = [];
	const notifies = [];
	const commands = new Map();
	let sessionEntries = [];
	let branchEntries = null;
	let redraws = 0;

	const fakeTui = {
		invalidate() {
			redraws += 1;
		},

		requestRender() {
			redraws += 1;
		},
	};

	const pi = {
		on(name, handler) {
			handlers.set(name, handler);
		},

		registerCommand(name, command) {
			commands.set(name, command);
		},

		registerMarkdownTransformer(transformer) {
			transformers.push(transformer);
		},
	};

	plainVoiceExtension(pi);

	const ctx = (mode = "tui") => ({
		mode,
		hasUI: mode === "tui",
		sessionManager: {
			buildContextEntries() {
				return branchEntries ?? sessionEntries;
			},

			getEntries() {
				return sessionEntries;
			},
		},
		ui: {
			notify(message, level) {
				notifies.push({ message, level });
			},

			setWidget(_key, factory) {
				if (factory) {
					factory(fakeTui, {});
				}
			},
		},
	});

	const applyEnv = (overrides) => {
		for (const key of ENV_KEYS) {
			delete process.env[key];
		}

		process.env.PATH = binDir + ":" + (savedEnv.PATH ?? "");
		process.env.FAKE_FACTORY_LOG = log;
		process.env.FAKE_FACTORY_PID = pidFile;

		for (const [key, value] of Object.entries(overrides)) {
			if (value === null) {
				delete process.env[key];
			} else {
				process.env[key] = value;
			}
		}
	};

	applyEnv({ FAKE_FACTORY_MODE: "record" });
	t.after(async () => {
		for (const key of ENV_KEYS) {
			delete process.env[key];
		}

		for (const [key, value] of Object.entries(savedEnv)) {
			process.env[key] = value;
		}

		if (existsSync(pidFile)) {
			const pid = Number(readFileSync(pidFile, "utf8").trim());

			if (pid > 0) {
				try {
					process.kill(pid, "SIGKILL");
				} catch {
					// The stand-in already ended.
				}
			}
		}

		// Move the folder aside before removing it. A stand-in can still be
		// writing into the folder after the test ended, and a recursive
		// removal lists what is there and then fails on its final rmdir
		// when a file arrived after the list was taken. Retrying removal
		// at the old path would wait for the writer to stop; moving the
		// folder first ends the race at once, because a late write then
		// finds no folder at the old path. The moved folder is removed
		// with retries, for a write that landed as the folder moved.
		const removedDir = `${dir}-removed`;

		if (existsSync(dir)) {
			renameSync(dir, removedDir);
			const deadline = Date.now() + 10_000;

			while (existsSync(removedDir)) {
				try {
					rmSync(removedDir, { recursive: true, force: true });
				} catch (error) {
					if (Date.now() >= deadline) {
						throw error;
					}

					await delay(50);
				}
			}
		}
	});

	const readLog = () => {
		if (!existsSync(log)) {
			return [];
		}

		return readFileSync(log, "utf8").split("\n").filter((line) => line !== "").map((line) => JSON.parse(line));
	};

	const waitForLog = async (count) => {
		const deadline = Date.now() + 3000;

		while (Date.now() < deadline) {
			const calls = readLog();

			if (calls.length >= count) {
				return calls;
			}

			await delay(25);
		}

		return readLog();
	};

	const drawnText = (text, { isStreaming = false, messageType = "assistant" } = {}) => {
		let drawn = text;

		for (const transformer of transformers) {
			drawn = transformer(drawn, { messageType, isStreaming, availableWidth: 80 });
		}

		return drawn;
	};

	const setSessionEntries = (entries) => {
		sessionEntries = entries;
	};

	const setBranchEntries = (entries) => {
		branchEntries = entries;
	};

	return { ctx, delay, drawnText, emptyDir, handlers, notifies, readLog, applyEnv, waitForLog, commands, transformers, setSessionEntries, setBranchEntries, pidFile, readRedraws: () => redraws };
}

/** One assistant message as pi reports it. */
function assistant(content, stopReason = "stop") {
	return { role: "assistant", content, stopReason };
}

/** A stand-in for pi-links, put before this extension's transformer as pi applies them in order: a Bead id and a file path become angle-target links and a dollar amount is escaped. */
function linksLike(markdown) {
	return markdown
		.replaceAll("$12", String.raw`\$12`)
		.replaceAll("madeup-abc.1", "[madeup-abc.1](<http://127.0.0.1:3917/#/board?issue=madeup-abc.1&workspace=/repo>)")
		.replaceAll("README.md", "[README.md](<file:///repo/README.md>)");
}

/** A stand-in for pi's mermaid transformer, which always runs first: a block in any fence pi draws (the language name trimmed and in any letter case) becomes diagram rows in code spans, with a line break after the last row, as pi writes it. */
function mermaidLike(markdown) {
	return markdown.replaceAll(/(`{3,}|~{3,})[ \t]*mermaid[^\n]*\n[\s\S]*?\n\1[^\n]*\n?/gi, "`graph TD`\n`A ──▶ B`\n");
}

async function runTurn(harness, messages, { mode = "tui" } = {}) {
	const ctx = harness.ctx(mode);

	for (const message of messages) {
		await runMessage(harness, message, ctx);
	}
}

async function settledDelay(harness, messages, options) {
	await runTurn(harness, messages, options);
	await harness.delay(400);
}

/** Runs one message through the per-message handlers pi fires for it, when the extension registers them. */
async function runMessage(harness, message, ctx = harness.ctx()) {
	const start = harness.handlers.get("message_start");
	const update = harness.handlers.get("message_update");
	const end = harness.handlers.get("message_end");

	if (start) {
		await start({ type: "message_start", message }, ctx);
	}

	if (update) {
		await update({ type: "message_update", message, assistantMessageEvent: { type: "text_delta", delta: "x" } }, ctx);
	}

	if (end) {
		await end({ type: "message_end", message }, ctx);
	}
}

/** The calls that ask the factory to reword a reply, kept-version lookups aside. */
function replyCalls(calls) {
	return calls.filter((call) => call.argv[0] === "plain" && call.argv[1] === "--reply" && !call.argv.includes("--kept"));
}

/**
 * Waits for streaming text to be held back, drawing it again and again
 * as pi draws streaming text again and again. For a completed reply this
 * would supply redraws pi never makes, so completed replies are waited
 * for with drawnWhenRedrawn below instead.
 */
async function waitForDrawn(harness, text, expected, timeout = 4000, drawOptions = {}) {
	const deadline = Date.now() + timeout;
	let drawn = harness.drawnText(text, drawOptions);

	while (Date.now() < deadline) {
		drawn = harness.drawnText(text, drawOptions);

		if (drawn === expected) {
			return drawn;
		}

		await harness.delay(25);
	}

	return drawn;
}

/**
 * Draws one text once, as pi draws it, and then draws it again only when
 * the fake terminal has been invalidated since the last draw, as pi
 * redraws a completed reply only when the extension asks it to. Polling
 * the transformer instead would supply the redraws pi never makes and
 * hide a missing requestRedraw.
 */
async function drawnWhenRedrawn(harness, text, expected, timeout = 4000, drawOptions = {}) {
	let drawn = harness.drawnText(text, drawOptions);
	const deadline = Date.now() + timeout;

	while (drawn !== expected && Date.now() < deadline) {
		const redrawsSeen = harness.readRedraws();

		while (harness.readRedraws() === redrawsSeen && Date.now() < deadline) {
			await harness.delay(10);
		}

		if (Date.now() >= deadline) {
			break;
		}

		drawn = harness.drawnText(text, drawOptions);
	}

	return drawn;
}

/**
 * Starts a message and waits until the setting is known to be on, as pi
 * draws streaming text while the setting answer lands. A completed reply
 * is then handed over with the setting already known, as a real message
 * that streamed for a while is handed over, so the redraw after its
 * answer is the one that draws its plain version.
 */
async function settingOn(harness) {
	const ctx = harness.ctx();
	await harness.handlers.get("message_start")({ type: "message_start", message: assistant([{ type: "text", text: "Checking now." }]) }, ctx);
	assert.equal(await waitForDrawn(harness, "Checking now.", "", 4000, { isStreaming: true }), "");
}

/** Whether a process id is still running, as far as signalling it with signal 0 can tell. */
function pidIsRunning(pid) {
	try {
		process.kill(pid, 0);

		return true;
	} catch {
		return false;
	}
}

/** Waits until the stand-in using the pid file has written its process id there. */
async function waitForStandinPid(harness, timeout = 4000) {
	const deadline = Date.now() + timeout;

	while (Date.now() < deadline) {
		if (existsSync(harness.pidFile)) {
			const pid = Number(readFileSync(harness.pidFile, "utf8").trim());

			if (pid > 0) {
				return pid;
			}
		}

		await harness.delay(25);
	}

	return Number.NaN;
}

/** Waits until the stand-in has been asked to reword a given number of replies. */
async function waitForReplyCalls(harness, count, timeout = 4000) {
	const deadline = Date.now() + timeout;
	let calls = replyCalls(harness.readLog());

	while (Date.now() < deadline) {
		calls = replyCalls(harness.readLog());

		if (calls.length >= count) {
			return calls;
		}

		await harness.delay(25);
	}

	return calls;
}

/**
 * Times the handlers pi itself awaits, each on its own: session_start,
 * message_start and message_end for one finished reply and for the
 * next message after it. Pi waits for each handler before it shows or
 * continues a message, so each one must return at once however the
 * factory behaved: hanging on every call, failing or absent. The
 * next prompt must then still run, with the voice section in place as
 * proof it ran.
 */
async function settleAndNextPrompt(harness, label) {
	const ctx = harness.ctx();

	const timed = async (what, run) => {
		const startedAt = performance.now();
		await run();
		const elapsed = performance.now() - startedAt;
		assert.ok(elapsed < 1000, `${label} factory delayed ${what} by ${Math.round(elapsed)} ms`);
	};

	await timed("session start", () => harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, ctx));

	for (const text of [REPLY, REPLY_2]) {
		const message = assistant([{ type: "text", text }]);
		await timed("the start of a message", () => harness.handlers.get("message_start")({ type: "message_start", message }, ctx));
		await timed("the end of a message", () => harness.handlers.get("message_end")({ type: "message_end", message }, ctx));
	}

	const sections = {};
	await harness.handlers.get("before_agent_start")({ type: "before_agent_start", systemPromptOptions: { sections } }, ctx);
	assert.equal(sections.plain_voice, BASELINE_VOICE);
}

void test("hands the closing reply whole, once, with the pane name in a Manager pane", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FACTORY_PM_AGENT: "pm-madeup", FACTORY_MANAGER_PID: String(process.pid) });
	await runTurn(harness, [assistant([{ type: "text", text: REPLY }])]);
	const calls = await waitForReplyCalls(harness, 1);
	assert.equal(calls.length, 1);
	assert.deepEqual(calls[0].argv, ["plain", "--reply", "--pane", "pm-madeup"]);
	assert.equal(calls[0].stdin, REPLY);
});

void test("hands the closing reply whole, once, without a pane name elsewhere", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FACTORY_MANAGER_PID: null, FACTORY_PM_AGENT: null });
	await runTurn(harness, [assistant([{ type: "text", text: REPLY }])]);
	const calls = await waitForReplyCalls(harness, 1);
	assert.equal(calls.length, 1);
	assert.deepEqual(calls[0].argv, ["plain", "--reply"]);
	assert.equal(calls[0].stdin, REPLY);
});

void test("hands a reply split across text parts whole, joined as written", async (t) => {
	const harness = makeHarness(t);
	await runTurn(harness, [
		assistant([
			{ type: "text", text: "First part of the answer. " },
			{ type: "thinking", thinking: "Work out the second part." },
			{ type: "text", text: "Second part follows." },
		]),
	]);
	const calls = await waitForReplyCalls(harness, 1);
	assert.equal(calls.length, 1);
	assert.equal(calls[0].stdin, "First part of the answer. Second part follows.");
});

void test("hands over only the closing message of a run with progress lines, and only once", async (t) => {
	const harness = makeHarness(t);
	await runTurn(harness, [
		assistant([{ type: "text", text: "Checking the notebooks now." }, { type: "toolCall", id: "call-1", name: "bash", arguments: { command: "true" } }], "toolUse"),
		{ role: "toolResult", toolCallId: "call-1", toolName: "bash", content: [{ type: "text", text: "checked" }] },
		assistant([{ type: "text", text: REPLY }]),
	]);
	const calls = await waitForReplyCalls(harness, 1);
	await harness.delay(300);
	assert.equal(replyCalls(harness.readLog()).length, 1);
	assert.equal(calls[0].stdin, REPLY);
});

void test("hands over nothing for a progress line ending in a tool call", async (t) => {
	const harness = makeHarness(t);
	await settledDelay(harness, [
		assistant([
			{ type: "text", text: "Checking the notebooks now." },
			{ type: "toolCall", id: "call-1", name: "bash", arguments: { command: "true" } },
		], "toolUse"),
	]);
	assert.deepEqual(replyCalls(harness.readLog()), []);
});

void test("hands over nothing for thinking only", async (t) => {
	const harness = makeHarness(t);
	await settledDelay(harness, [assistant([{ type: "thinking", thinking: "Work out what to say next." }])]);
	assert.deepEqual(replyCalls(harness.readLog()), []);
});

void test("hands over a finished reply whose message did not end aborted", async (t) => {
	// A finished reply is handed over when it finishes: a prompt typed while
	// the agent worked can carry on after it in the same run, and that reply
	// must be handed over then, whatever later work does.
	const harness = makeHarness(t);
	await runTurn(harness, [assistant([{ type: "text", text: REPLY }])]);
	const calls = await waitForReplyCalls(harness, 1);
	assert.equal(replyCalls(calls).length, 1);
	assert.equal(replyCalls(calls)[0].stdin, REPLY);
});

void test("hands over nothing when the last message ended aborted", async (t) => {
	const harness = makeHarness(t);
	await settledDelay(harness, [assistant([{ type: "text", text: REPLY }], "aborted")]);
	assert.deepEqual(replyCalls(harness.readLog()), []);
});

void test("hands over nothing for a turn that ended in an error", async (t) => {
	const harness = makeHarness(t);
	await settledDelay(harness, [assistant([{ type: "text", text: REPLY }], "error")]);
	assert.deepEqual(replyCalls(harness.readLog()), []);
});

void test("hands over nothing without a screen", async (t) => {
	const harness = makeHarness(t);
	await settledDelay(harness, [assistant([{ type: "text", text: REPLY }])], { mode: "json" });
	assert.deepEqual(replyCalls(harness.readLog()), []);
});

for (const setting of ["record", "off"]) {
	void test(`draws byte for byte the same text with the setting on ${setting}`, async (t) => {
		const harness = makeHarness(t);
		harness.applyEnv({ FAKE_FACTORY_MODE: setting, FACTORY_MANAGER_PID: null, FACTORY_PM_AGENT: null });
		await runTurn(harness, [assistant([{ type: "text", text: REPLY }])]);
		const calls = await waitForReplyCalls(harness, 1);
		assert.equal(calls.length, 1);
		const drawn = harness.drawnText(REPLY);
		assert.equal(Buffer.compare(Buffer.from(drawn, "utf8"), Buffer.from(REPLY, "utf8")), 0);
	});
}

for (const [mode, label] of [["hang", "Hanging"], ["fail", "Failing"], ["absent", "Absent"]]) {
	void test(`${label} factory delays nothing, shows nothing, and the next prompt is taken at once`, async (t) => {
		const harness = makeHarness(t);

		if (mode === "absent") {
			harness.applyEnv({ FACTORY_MANAGER_PID: null, FACTORY_PM_AGENT: null, PATH: harness.emptyDir });
		} else {
			harness.applyEnv({ FAKE_FACTORY_MODE: mode, FACTORY_MANAGER_PID: null, FACTORY_PM_AGENT: null });
		}

		await settleAndNextPrompt(harness, label);

		// Give the failure time to arrive before judging what was shown: an absent
		// factory's spawn error and a failing one's exit land after settling returns.
		if (mode === "absent") {
			await harness.delay(600);
		} else {
			const calls = await waitForReplyCalls(harness, 2);
			assert.equal(calls.length, 2);
			const handedOver = new Set(calls.map((call) => call.stdin));
			assert.ok(handedOver.has(REPLY), "the first reply was not handed over");
			assert.ok(handedOver.has(REPLY_2), "the second reply was not handed over");
			await harness.delay(400);
		}

		assert.deepEqual(harness.notifies, []);
		assert.equal(harness.drawnText(REPLY), REPLY);
	});
}

void test("once the layer is on, a hanging factory delays at most the first message start and no later one", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on" });
	const ctx = harness.ctx();
	// Establish the layer as on, and no mode ask in flight: streaming text is
	// held back only once the setting is known, and the second start below
	// waits for a fresh ask that answers, so it ends with none in flight.
	const checking = assistant([{ type: "text", text: "Checking now." }]);
	await harness.handlers.get("message_start")({ type: "message_start", message: checking }, ctx);
	assert.equal(await waitForDrawn(harness, "Checking now.", "", 4000, { isStreaming: true }), "");
	await harness.handlers.get("message_start")({ type: "message_start", message: checking }, ctx);

	harness.applyEnv({ FAKE_FACTORY_MODE: "hang" });
	const elapsed = [];

	for (const text of ["Checking one.", "Checking two.", "Checking three."]) {
		const startedAt = performance.now();
		await harness.handlers.get("message_start")({ type: "message_start", message: assistant([{ type: "text", text }]) }, ctx);
		elapsed.push(performance.now() - startedAt);
	}

	assert.ok(elapsed[0] < 3000, `the first message start waited ${Math.round(elapsed[0])} ms for the hanging factory`);
	assert.ok(elapsed[1] < 1000, `the second message start was delayed ${Math.round(elapsed[1])} ms by the hanging factory`);
	assert.ok(elapsed[2] < 1000, `the third message start was delayed ${Math.round(elapsed[2])} ms by the hanging factory`);
});

for (const setting of ["record", "on", "off"]) {
	void test(`the prompt rules and the messages handed to the model are the same as before on ${setting} for one made-up exchange`, async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: setting });
	const ctx = harness.ctx();
	const sections = {};
	const result = await harness.handlers.get("before_agent_start")({ type: "before_agent_start", systemPromptOptions: { sections } }, ctx);
	assert.equal(result, undefined);
	assert.equal(sections.plain_voice, BASELINE_VOICE);

	const messages = [
		{ role: "user", content: "What happened to the notebooks?", timestamp: 1 },
		assistant([{ type: "text", text: REPLY }]),
	];

	const expected = structuredClone(messages);
	let handed = messages;

	const messageStart = harness.handlers.get("message_start");
	const messageUpdate = harness.handlers.get("message_update");
	const messageEnd = harness.handlers.get("message_end");

	for (let index = 0; index < handed.length; index += 1) {
		if (messageStart) {
			await messageStart({ type: "message_start", message: handed[index] }, ctx);
		}

		if (messageUpdate) {
			await messageUpdate({ type: "message_update", message: handed[index], assistantMessageEvent: { type: "text_delta", delta: "x" } }, ctx);
		}

		if (messageEnd) {
			const replaced = await messageEnd({ type: "message_end", message: handed[index] }, ctx);

			if (replaced?.message) {
				handed[index] = replaced.message;
			}
		}
	}

	const contextHandler = harness.handlers.get("context");

	if (contextHandler) {
		const replaced = await contextHandler({ type: "context", messages: handed }, ctx);
		handed = replaced?.messages ?? handed;
	}

	const contextWithSystem = harness.handlers.get("context_with_system");

	if (contextWithSystem) {
		const replaced = await contextWithSystem({ type: "context_with_system", messages: handed }, ctx);
		handed = replaced?.messages ?? handed;
	}

	const beforeProviderRequest = harness.handlers.get("before_provider_request");

	if (beforeProviderRequest) {
		const payload = await beforeProviderRequest({ type: "before_provider_request", payload: { messages: handed } }, ctx);
		handed = payload?.messages;
	}

	assert.deepEqual(handed, expected);
	});
}

void test("with the layer on, no streaming text is drawn and a completed progress line stands as written", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on" });
	const ctx = harness.ctx();

	const progress = assistant([
		{ type: "text", text: "Checking the notebooks now." },
		{ type: "toolCall", id: "call-1", name: "bash", arguments: { command: "true" } },
	], "toolUse");

	await harness.handlers.get("message_start")({ type: "message_start", message: progress }, ctx);
	const calls = await harness.waitForLog(1);
	assert.deepEqual(calls[0].argv, ["plain", "--mode"]);
	assert.equal(await waitForDrawn(harness, "Checking the notebooks now.", "", 4000, { isStreaming: true }), "");
	await harness.handlers.get("message_end")({ type: "message_end", message: progress }, ctx);
	assert.equal(harness.drawnText("Checking the notebooks now.", { isStreaming: false }), "Checking the notebooks now.");
	await harness.delay(300);
	assert.deepEqual(replyCalls(harness.readLog()), []);
	assert.equal(harness.readLog().length, 1, `the completed progress line was not looked up among kept versions either: ${JSON.stringify(harness.readLog())}`);
});

void test("with the layer on, a closing reply shows Writing the plain version, then the plain version only", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-slow" });
	const ctx = harness.ctx();
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, ctx);
	const message = assistant([{ type: "text", text: REPLY }]);
	await harness.handlers.get("message_start")({ type: "message_start", message }, ctx);
	assert.equal(await waitForDrawn(harness, REPLY, "", 4000, { isStreaming: true }), "");
	await harness.handlers.get("message_end")({ type: "message_end", message }, ctx);
	assert.equal(await drawnWhenRedrawn(harness, REPLY, "Writing the plain version"), "Writing the plain version");
	const drawn = await drawnWhenRedrawn(harness, REPLY, PLAIN_REPLY, 4000);
	assert.equal(drawn, PLAIN_REPLY);
	const calls = await waitForReplyCalls(harness, 1);
	assert.equal(calls[0].stdin, REPLY);
});

void test("with the layer on, a failed rewrite draws the original with Not reworded and the reason", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-failed" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);
	await runTurn(harness, [assistant([{ type: "text", text: REPLY }])]);
	const drawn = await drawnWhenRedrawn(harness, REPLY, `${REPLY}\n\nNot reworded: the model gave nothing`);
	assert.equal(drawn, `${REPLY}\n\nNot reworded: the model gave nothing`);
});

void test("with the layer on, a malformed answer draws the original with Not reworded and the reason", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-garbage" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);
	await runTurn(harness, [assistant([{ type: "text", text: REPLY }])]);
	const drawn = await drawnWhenRedrawn(harness, REPLY, `${REPLY}\n\nNot reworded: the plain version could not be written`);
	assert.equal(drawn, `${REPLY}\n\nNot reworded: the plain version could not be written`);
});

void test("with the layer on, a command that fails draws the original with Not reworded and the reason", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-command-fails" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);
	await runTurn(harness, [assistant([{ type: "text", text: REPLY }])]);
	const drawn = await drawnWhenRedrawn(harness, REPLY, `${REPLY}\n\nNot reworded: the plain version could not be written`);
	assert.equal(drawn, `${REPLY}\n\nNot reworded: the plain version could not be written`);
});

void test("with the layer on, a command that gives no answer within 10 seconds draws the original with Not reworded and the reason", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-hang-reply" });
	const ctx = harness.ctx();
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, ctx);
	const message = assistant([{ type: "text", text: REPLY }]);
	await harness.handlers.get("message_start")({ type: "message_start", message }, ctx);
	await harness.handlers.get("message_end")({ type: "message_end", message }, ctx);
	assert.equal(await drawnWhenRedrawn(harness, REPLY, "Writing the plain version"), "Writing the plain version");
	await harness.delay(9000);
	assert.equal(harness.drawnText(REPLY), "Writing the plain version");
	assert.equal(await drawnWhenRedrawn(harness, REPLY, `${REPLY}\n\nNot reworded: the plain version was not written in time`), `${REPLY}\n\nNot reworded: the plain version was not written in time`);
});

for (const setting of ["record", "off"]) {
	void test(`with the setting on ${setting}, streaming text stands as written`, async (t) => {
		const harness = makeHarness(t);
		harness.applyEnv({ FAKE_FACTORY_MODE: setting });
		const ctx = harness.ctx();
		const message = assistant([{ type: "text", text: REPLY }]);
		await harness.handlers.get("message_start")({ type: "message_start", message }, ctx);
		assert.equal(harness.drawnText(REPLY, { isStreaming: true }), REPLY);
	});
}

void test("a closing reply split across text parts is drawn as one plain version", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-slow" });
	const ctx = harness.ctx();
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, ctx);

	const message = assistant([
		{ type: "text", text: "First part of the answer. " },
		{ type: "thinking", thinking: "Work out the second part." },
		{ type: "text", text: "Second part follows." },
	]);

	await harness.handlers.get("message_start")({ type: "message_start", message }, ctx);
	await harness.handlers.get("message_end")({ type: "message_end", message }, ctx);
	assert.equal(await drawnWhenRedrawn(harness, "First part of the answer.", "Writing the plain version"), "Writing the plain version");
	assert.equal(harness.drawnText("Second part follows."), "");
	assert.equal(await drawnWhenRedrawn(harness, "First part of the answer.", PLAIN_REPLY_SPLIT), PLAIN_REPLY_SPLIT);
	assert.equal(harness.drawnText("First part of the answer."), PLAIN_REPLY_SPLIT);
	assert.equal(harness.drawnText("Second part follows."), "");
});

void test("/voice original draws every reworded reply as its original, and again as its plain version", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);
	await runTurn(harness, [assistant([{ type: "text", text: REPLY }])]);
	await runTurn(harness, [assistant([{ type: "text", text: REPLY_2 }])]);
	assert.equal(await drawnWhenRedrawn(harness, REPLY, PLAIN_REPLY), PLAIN_REPLY);
	assert.equal(await drawnWhenRedrawn(harness, REPLY_2, PLAIN_REPLY_2), PLAIN_REPLY_2);
	const voice = harness.commands.get("voice");
	assert.ok(voice);
	const ctx = harness.ctx();
	const redrawsBefore = harness.readRedraws();
	await voice.handler("original", ctx);
	await harness.delay(50);
	assert.ok(harness.readRedraws() > redrawsBefore, "switching to the originals asked the screen to redraw");
	assert.equal(harness.drawnText(REPLY), `${REPLY}\n\nAs the agent wrote it`);
	assert.equal(harness.drawnText(REPLY_2), `${REPLY_2}\n\nAs the agent wrote it`);
	await voice.handler("original", ctx);
	assert.equal(harness.drawnText(REPLY), PLAIN_REPLY);
	await voice.handler("", ctx);
	assert.ok(harness.notifies.at(-1).message.includes("original"));
	assert.equal(harness.drawnText(REPLY_2), PLAIN_REPLY_2);
});

void test("stretchtext marks in a plain version still fold", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);
	await runTurn(harness, [assistant([{ type: "text", text: REPLY_MARKS }])]);
	assert.equal(await drawnWhenRedrawn(harness, REPLY_MARKS, PLAIN_REPLY_MARKS), PLAIN_REPLY_MARKS);
	// A stand-in for the stretchtext transformer, registered after this one as pi applies them in order:
	// a closed stretch folds to its short form, so the plain version's own short form must be what shows.
	harness.transformers.push((markdown) => markdown.replaceAll(/\{\{([^|]+)\|[^}]+\}\}/g, "$1"));
	assert.equal(harness.drawnText(REPLY_MARKS), "The notebook indexer stopped for six hours today, and lessons stopped saving.");
});

void test("after a restart on the same conversation, earlier replies are drawn from kept versions without rewording again", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on" });
	harness.setSessionEntries([{ id: "entry-1", type: "message", message: assistant([{ type: "text", text: REPLY }]) }]);
	const sessionStart = harness.handlers.get("session_start");
	assert.ok(sessionStart);
	await sessionStart({ type: "session_start", reason: "startup" }, harness.ctx());
	assert.deepEqual(harness.readLog().filter((call) => call.argv.includes("--kept")), [], "no kept version is asked for before the reply is drawn");
	const drawn = await drawnWhenRedrawn(harness, REPLY, PLAIN_REPLY, 4000);
	assert.equal(drawn, PLAIN_REPLY);
	const calls = harness.readLog();
	assert.deepEqual(replyCalls(calls), []);
	const kept = calls.filter((call) => call.argv.includes("--kept"));
	assert.equal(kept.length, 1);
	assert.equal(kept[0].stdin, REPLY);
});

for (const setting of ["record", "on"]) {
	void test(`a reply carried on past by a queued prompt and the later reply are each handed over once on ${setting}`, async (t) => {
		const harness = makeHarness(t);
		harness.applyEnv({ FAKE_FACTORY_MODE: setting });

		await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());

		const messages = [
			assistant([{ type: "text", text: REPLY }]),
			{ role: "user", content: "What about the backup copy?" },
			assistant([{ type: "text", text: REPLY_2 }]),
		];

		await runTurn(harness, messages);
		const calls = await waitForReplyCalls(harness, 2);
		assert.equal(calls.length, 2);
		assert.ok(calls.some((call) => call.stdin === REPLY));
		assert.ok(calls.some((call) => call.stdin === REPLY_2));

		if (setting === "record") {
			assert.equal(Buffer.compare(Buffer.from(harness.drawnText(REPLY), "utf8"), Buffer.from(REPLY, "utf8")), 0);
			assert.equal(Buffer.compare(Buffer.from(harness.drawnText(REPLY_2), "utf8"), Buffer.from(REPLY_2, "utf8")), 0);
		} else {
			assert.equal(await drawnWhenRedrawn(harness, REPLY, PLAIN_REPLY), PLAIN_REPLY);
			assert.equal(await drawnWhenRedrawn(harness, REPLY_2, PLAIN_REPLY_2), PLAIN_REPLY_2);
		}
	});
}

void test("a reply changed by an earlier transformer still shows the waiting line, then its plain version", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-slow" });
	harness.transformers.unshift(linksLike);
	const ctx = harness.ctx();
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, ctx);
	const message = assistant([{ type: "text", text: LINKS_REPLY }]);
	await harness.handlers.get("message_start")({ type: "message_start", message }, ctx);
	await harness.handlers.get("message_end")({ type: "message_end", message }, ctx);
	assert.equal(await drawnWhenRedrawn(harness, LINKS_REPLY, "Writing the plain version"), "Writing the plain version");
	assert.equal(await drawnWhenRedrawn(harness, LINKS_REPLY, PLAIN_LINKS_REPLY), PLAIN_LINKS_REPLY);
	const kept = harness.readLog().filter((call) => call.argv.includes("--kept"));
	assert.deepEqual(kept, []);
});

void test("a reply with a mermaid block changed by the earlier mermaid transformer still shows its plain version", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-slow" });
	harness.transformers.unshift(mermaidLike);
	const ctx = harness.ctx();
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, ctx);
	const message = assistant([{ type: "text", text: MERMAID_REPLY }]);
	await harness.handlers.get("message_start")({ type: "message_start", message }, ctx);
	await harness.handlers.get("message_end")({ type: "message_end", message }, ctx);
	assert.equal(await drawnWhenRedrawn(harness, MERMAID_REPLY, "Writing the plain version"), "Writing the plain version");
	assert.equal(await drawnWhenRedrawn(harness, MERMAID_REPLY, PLAIN_MERMAID_REPLY), PLAIN_MERMAID_REPLY);
});

void test("two closing replies with the same words under record are each handed over once, and a switch counts for the next", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "record" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await runTurn(harness, [assistant([{ type: "text", text: DONE_REPLY }])]);
	await runTurn(harness, [assistant([{ type: "text", text: DONE_REPLY }])]);
	let calls = await waitForReplyCalls(harness, 2);
	assert.equal(calls.length, 2);
	assert.equal(harness.drawnText(DONE_REPLY), DONE_REPLY);
	// Switched on part-way: the next reply with the same words is handed over
	// again and drawn plain, and the earlier ones with its words share that
	// version, wherever they stand. The setting answer lands while this
	// message streams, before it ends, as it does for a real message;
	// handed over at once, the reply's own answer could overtake it and
	// the waiting line would never stand.
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-slow" });
	const ctx = harness.ctx();
	const third = assistant([{ type: "text", text: DONE_REPLY }]);
	// A setting ask from the record turns may still be in flight and be
	// the one a start shares, answering record; asking again at a later
	// start, as the next message would, starts the on ask.
	let streamed = harness.drawnText(DONE_REPLY, { isStreaming: true });
	const startDeadline = Date.now() + 4000;

	while (streamed !== "" && Date.now() < startDeadline) {
		await harness.handlers.get("message_start")({ type: "message_start", message: third }, ctx);
		streamed = await waitForDrawn(harness, DONE_REPLY, "", 250, { isStreaming: true });
	}

	assert.equal(streamed, "");
	await harness.handlers.get("message_end")({ type: "message_end", message: third }, ctx);
	calls = await waitForReplyCalls(harness, 3);
	assert.equal(calls.length, 3);
	assert.equal(await drawnWhenRedrawn(harness, DONE_REPLY, "Writing the plain version"), "Writing the plain version");
	assert.equal(await drawnWhenRedrawn(harness, DONE_REPLY, PLAIN_DONE_REPLY), PLAIN_DONE_REPLY);
	assert.equal(harness.drawnText(DONE_REPLY), PLAIN_DONE_REPLY);
	assert.equal(harness.drawnText(DONE_REPLY), PLAIN_DONE_REPLY);
});

void test("a reply that repeats an earlier one live is handed over again, and the plain version already there stands until the new answer", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);
	await runTurn(harness, [assistant([{ type: "text", text: DONE_REPLY }])]);
	assert.equal(await drawnWhenRedrawn(harness, DONE_REPLY, PLAIN_DONE_REPLY), PLAIN_DONE_REPLY);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-slow" });
	await runTurn(harness, [assistant([{ type: "text", text: DONE_REPLY }])]);
	const calls = await waitForReplyCalls(harness, 2);
	assert.equal(calls.length, 2);
	assert.equal(harness.drawnText(DONE_REPLY), PLAIN_DONE_REPLY);
	assert.equal(await drawnWhenRedrawn(harness, DONE_REPLY, PLAIN_DONE_REPLY), PLAIN_DONE_REPLY);
	assert.equal(harness.drawnText(DONE_REPLY), PLAIN_DONE_REPLY);
});

void test("a progress line with the same words as a closing reply is drawn like it, the accepted limit of finding replies by their words", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);

	const progress = assistant([
		{ type: "text", text: TESTS_PASS },
		{ type: "toolCall", id: "call-1", name: "bash", arguments: { command: "true" } },
	], "toolUse");

	await runTurn(harness, [progress, assistant([{ type: "text", text: TESTS_PASS }])]);
	await waitForReplyCalls(harness, 1);
	assert.equal(await drawnWhenRedrawn(harness, TESTS_PASS, PLAIN_TESTS_PASS), PLAIN_TESTS_PASS);
	assert.equal(harness.drawnText(TESTS_PASS), PLAIN_TESTS_PASS);
});

void test("a split reply that was not reworded keeps its parts and carries the mark on the last part", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-failed" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);

	const message = assistant([
		{ type: "text", text: "First part of the answer. " },
		{ type: "thinking", thinking: "Work out the second part." },
		{ type: "text", text: "Second part follows." },
	]);

	await runTurn(harness, [message]);
	const second = "Second part follows.";
	const drawn = await drawnWhenRedrawn(harness, second, "Second part follows.\n\nNot reworded: the model gave nothing");

	assert.equal(harness.drawnText("First part of the answer."), "First part of the answer.");
	assert.equal(drawn, "Second part follows.\n\nNot reworded: the model gave nothing");
});

void test("after a restart, earlier replies with the same words share one kept version and are drawn plain wherever they stand", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on" });
	harness.setSessionEntries([
		{ id: "entry-1", type: "message", message: assistant([{ type: "text", text: DONE_REPLY }]) },
		{ id: "entry-2", type: "message", message: assistant([{ type: "text", text: DONE_REPLY }]) },
	]);
	const sessionStart = harness.handlers.get("session_start");
	assert.ok(sessionStart);
	await sessionStart({ type: "session_start", reason: "startup" }, harness.ctx());
	const drawn = await drawnWhenRedrawn(harness, DONE_REPLY, PLAIN_DONE_REPLY);
	assert.equal(drawn, PLAIN_DONE_REPLY);
	assert.equal(harness.drawnText(DONE_REPLY), PLAIN_DONE_REPLY);
	const calls = harness.readLog();
	assert.deepEqual(replyCalls(calls), []);
	assert.equal(calls.filter((call) => call.argv.includes("--kept")).length, 1);
});

void test("a factory that gives no mode answer lets the message begin with its text as written", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "hang-mode" });
	const ctx = harness.ctx();
	const message = assistant([{ type: "text", text: REPLY }]);
	const started = performance.now();
	await harness.handlers.get("message_start")({ type: "message_start", message }, ctx);
	assert.ok(performance.now() - started < 1000, "the pane waited for the mode ask rather than letting the message begin at once");
	assert.equal(harness.drawnText(REPLY, { isStreaming: true }), REPLY);
	await harness.handlers.get("message_end")({ type: "message_end", message }, ctx);
	const calls = await waitForReplyCalls(harness, 1);
	assert.equal(calls[0].stdin, REPLY);
	assert.equal(harness.drawnText(REPLY), REPLY);
});

void test("a mermaid reply in a tilde fence still shows its plain version", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-slow" });
	harness.transformers.unshift(mermaidLike);
	const ctx = harness.ctx();
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, ctx);
	const message = assistant([{ type: "text", text: MERMAID_TILDE_REPLY }]);
	await harness.handlers.get("message_start")({ type: "message_start", message }, ctx);
	await harness.handlers.get("message_end")({ type: "message_end", message }, ctx);
	assert.equal(await drawnWhenRedrawn(harness, MERMAID_TILDE_REPLY, "Writing the plain version"), "Writing the plain version");
	assert.equal(await drawnWhenRedrawn(harness, MERMAID_TILDE_REPLY, PLAIN_MERMAID_TILDE_REPLY), PLAIN_MERMAID_TILDE_REPLY);
});

void test("after a restart, a new reply with the same words as an earlier one stays plain on every draw", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on" });
	harness.setSessionEntries([{ id: "entry-1", type: "message", message: assistant([{ type: "text", text: NOTHING_REPLY }]) }]);
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	assert.equal(harness.drawnText(NOTHING_REPLY), NOTHING_REPLY);
	await settingOn(harness);
	await runTurn(harness, [assistant([{ type: "text", text: NOTHING_REPLY }])]);
	assert.equal(await drawnWhenRedrawn(harness, NOTHING_REPLY, PLAIN_NOTHING_REPLY), PLAIN_NOTHING_REPLY);
	assert.equal(harness.drawnText(NOTHING_REPLY), PLAIN_NOTHING_REPLY);
	assert.equal(harness.drawnText(NOTHING_REPLY), PLAIN_NOTHING_REPLY);
	// Equal words share one version, so the earlier reply stands plain too.
	assert.equal(harness.drawnText(NOTHING_REPLY), PLAIN_NOTHING_REPLY);
});

void test("after a restart under record, an earlier reply changed by pi-links is drawn plain once the layer is switched on, looked up in the session's words", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "record" });
	harness.transformers.unshift(linksLike);
	harness.setSessionEntries([{ id: "entry-1", type: "message", message: assistant([{ type: "text", text: LINKS_REPLY }]) }]);
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await harness.delay(300);
	assert.deepEqual(harness.readLog().filter((call) => call.argv.includes("--kept")), []);
	assert.equal(harness.drawnText(LINKS_REPLY), linksLike(LINKS_REPLY));
	harness.applyEnv({ FAKE_FACTORY_MODE: "on" });
	const ctx = harness.ctx();
	await harness.handlers.get("message_start")({ type: "message_start", message: assistant([{ type: "text", text: "Checking now." }]) }, ctx);
	const drawn = await drawnWhenRedrawn(harness, LINKS_REPLY, PLAIN_LINKS_REPLY);
	assert.equal(drawn, PLAIN_LINKS_REPLY);
	const kept = harness.readLog().filter((call) => call.argv.includes("--kept"));
	assert.equal(kept.length, 1);
	assert.equal(kept[0].stdin, LINKS_REPLY);
	assert.deepEqual(replyCalls(harness.readLog()), []);
});

void test("after a restart, a split reply with no kept version is drawn part by part as written", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on" });

	const message = assistant([
		{ type: "text", text: "Alpha part. " },
		{ type: "thinking", thinking: "Work out the second part." },
		{ type: "text", text: "Beta part." },
	]);

	harness.setSessionEntries([{ id: "entry-1", type: "message", message }]);
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	assert.deepEqual(harness.readLog().filter((call) => call.argv.includes("--kept")), [], "no kept version is asked for before the reply is drawn");
	assert.equal(harness.drawnText("Alpha part."), "Alpha part.");
	const deadline = Date.now() + 4000;
	let redrawsSeen = harness.readRedraws();

	while (harness.readLog().filter((call) => call.argv.includes("--kept")).length === 0 && Date.now() < deadline) {
		while (harness.readRedraws() === redrawsSeen && Date.now() < deadline) {
			await harness.delay(10);
		}

		redrawsSeen = harness.readRedraws();
		harness.drawnText("Alpha part.");
	}

	assert.equal(harness.readLog().filter((call) => call.argv.includes("--kept")).length, 1, "the kept version was never asked for");
	await harness.delay(300);
	assert.equal(harness.drawnText("Alpha part."), "Alpha part.");
	assert.equal(harness.drawnText("Beta part."), "Beta part.");
	assert.deepEqual(replyCalls(harness.readLog()), []);
});

const CHANGED_REPLIES = [
	["a reply with links and a dollar amount", LINKS_REPLY, PLAIN_LINKS_REPLY],
	["a reply with a mermaid block", MERMAID_REPLY, PLAIN_MERMAID_REPLY],
	["a reply with a mermaid fence written Mermaid", MERMAID_CAPS_REPLY, PLAIN_MERMAID_CAPS_REPLY],
	["a reply with a mermaid fence written with a space before the name", MERMAID_SPACE_REPLY, PLAIN_MERMAID_SPACE_REPLY],
	["a reply with two mermaid blocks and no blank line between them", MERMAID_TWO_REPLY, PLAIN_MERMAID_TWO_REPLY],
	["a reply with links, a dollar amount and a mermaid diagram", LINKS_MERMAID_REPLY, PLAIN_LINKS_MERMAID_REPLY],
	["a reply with a mermaid fence with a title after the language name", MERMAID_TITLE_REPLY, PLAIN_MERMAID_TITLE_REPLY],
];

for (const [label, original, plain] of CHANGED_REPLIES) {
	void test(`${label} changed by the earlier transformers shows the waiting line, then its plain version, live`, async (t) => {
		const harness = makeHarness(t);
		harness.applyEnv({ FAKE_FACTORY_MODE: "on-slow" });
		// Pi applies its mermaid transformer first, then pi-links, then this extension.
		harness.transformers.unshift(mermaidLike, linksLike);
		const ctx = harness.ctx();
		const message = assistant([{ type: "text", text: original }]);
		await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, ctx);
		await harness.handlers.get("message_start")({ type: "message_start", message }, ctx);
		await harness.handlers.get("message_end")({ type: "message_end", message }, ctx);
		assert.equal(await drawnWhenRedrawn(harness, original, "Writing the plain version"), "Writing the plain version");
		assert.equal(await drawnWhenRedrawn(harness, original, plain), plain);
		assert.deepEqual(harness.readLog().filter((call) => call.argv.includes("--kept")), []);
	});

	void test(`${label} changed by the earlier transformers is drawn in plain words after a restart, looked up in the session's words`, async (t) => {
		const harness = makeHarness(t);
		harness.applyEnv({ FAKE_FACTORY_MODE: "on" });
		harness.transformers.unshift(mermaidLike, linksLike);
		harness.setSessionEntries([{ id: "entry-1", type: "message", message: assistant([{ type: "text", text: original }]) }]);
		await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
		assert.deepEqual(harness.readLog().filter((call) => call.argv.includes("--kept")), [], "no kept version is asked for before the reply is drawn");
		assert.equal(await drawnWhenRedrawn(harness, original, plain), plain);
		const kept = harness.readLog().filter((call) => call.argv.includes("--kept"));
		assert.equal(kept.length, 1);
		assert.equal(kept[0].stdin, original);
		assert.deepEqual(replyCalls(harness.readLog()), []);
	});
}

void test("a third reply with the same words before the second answer keeps the plain version already there", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);
	await runTurn(harness, [assistant([{ type: "text", text: DONE_REPLY }])]);
	assert.equal(await drawnWhenRedrawn(harness, DONE_REPLY, PLAIN_DONE_REPLY), PLAIN_DONE_REPLY);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-slower" });
	await runTurn(harness, [assistant([{ type: "text", text: DONE_REPLY }])]);
	assert.equal(harness.drawnText(DONE_REPLY), PLAIN_DONE_REPLY);
	await runTurn(harness, [assistant([{ type: "text", text: DONE_REPLY }])]);
	assert.equal(harness.drawnText(DONE_REPLY), PLAIN_DONE_REPLY);
	const calls = await waitForReplyCalls(harness, 3);
	assert.equal(calls.length, 3);
	assert.equal(await drawnWhenRedrawn(harness, DONE_REPLY, PLAIN_DONE_REPLY), PLAIN_DONE_REPLY);
});

void test("after a restart, an earlier reply on another branch of the session is in the table and drawn plain", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on" });
	const current = { id: "entry-current", type: "message", message: assistant([{ type: "text", text: REPLY }]) };
	const otherBranch = { id: "entry-branch", type: "message", message: assistant([{ type: "text", text: REPLY_2 }]) };
	harness.setSessionEntries([current, otherBranch]);
	harness.setBranchEntries([current]);
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	assert.equal(await drawnWhenRedrawn(harness, REPLY_2, PLAIN_REPLY_2), PLAIN_REPLY_2);
	assert.equal(await drawnWhenRedrawn(harness, REPLY, PLAIN_REPLY), PLAIN_REPLY);
	assert.deepEqual(replyCalls(harness.readLog()), []);
	assert.equal(harness.readLog().filter((call) => call.argv.includes("--kept")).length, 2);
});

void test("/voice original keeps the Not reworded mark on a reply that could not be reworded", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-failed" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);
	await runTurn(harness, [assistant([{ type: "text", text: REPLY }])]);
	const marked = `${REPLY}\n\nNot reworded: the model gave nothing`;
	assert.equal(await drawnWhenRedrawn(harness, REPLY, marked), marked);
	const voice = harness.commands.get("voice");
	assert.ok(voice);
	await voice.handler("original", harness.ctx());
	assert.equal(harness.drawnText(REPLY), marked);
	await voice.handler("original", harness.ctx());
	assert.equal(harness.drawnText(REPLY), marked);
});

void test("a reply whose first part is a diagram alone draws its plain version in its first part with a key", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);

	const reply = assistant([
		{ type: "text", text: DIAGRAM_FIRST_PART },
		{ type: "thinking", thinking: "Work out the last words." },
		{ type: "text", text: "Nothing was lost." },
	]);

	await runTurn(harness, [reply]);
	assert.equal(await drawnWhenRedrawn(harness, "Nothing was lost.", PLAIN_DIAGRAM_FIRST_REPLY), PLAIN_DIAGRAM_FIRST_REPLY);
	assert.equal(harness.drawnText(DIAGRAM_FIRST_PART), DIAGRAM_FIRST_PART);
});

void test("a two-part reply sent again after failing draws the plain version only, with no stale mark under it", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-failed" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);

	const reply = assistant([
		{ type: "text", text: "All is checked." },
		{ type: "thinking", thinking: "Work out the last words." },
		{ type: "text", text: "Nothing waits on you." },
	]);

	await runTurn(harness, [reply]);
	const marked = "Nothing waits on you.\n\nNot reworded: the model gave nothing";
	assert.equal(await drawnWhenRedrawn(harness, "Nothing waits on you.", marked), marked);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on" });
	await runTurn(harness, [reply]);
	assert.equal(await drawnWhenRedrawn(harness, "All is checked.", PLAIN_TWOPART_REPLY), PLAIN_TWOPART_REPLY);
	assert.equal(harness.drawnText("Nothing waits on you."), "");
	assert.equal(harness.drawnText("All is checked."), PLAIN_TWOPART_REPLY);
});

void test("a two-part reply sent again after being reworded, then failing, draws both parts with the mark on the last", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);

	const reply = assistant([
		{ type: "text", text: "All is checked." },
		{ type: "thinking", thinking: "Work out the last words." },
		{ type: "text", text: "Nothing waits on you." },
	]);

	await runTurn(harness, [reply]);
	assert.equal(await drawnWhenRedrawn(harness, "All is checked.", PLAIN_TWOPART_REPLY), PLAIN_TWOPART_REPLY);
	assert.equal(harness.drawnText("Nothing waits on you."), "");
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-failed" });
	await runTurn(harness, [reply]);
	const marked = "Nothing waits on you.\n\nNot reworded: the model gave nothing";
	assert.equal(await drawnWhenRedrawn(harness, "Nothing waits on you.", marked), marked);
	assert.equal(harness.drawnText("All is checked."), "All is checked.");
});

void test("a reply whose two parts have the same words draws its plain version, not nothing", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);

	const reply = assistant([
		{ type: "text", text: DONE_REPLY },
		{ type: "thinking", thinking: "Work out the last words." },
		{ type: "text", text: DONE_REPLY },
	]);

	await runTurn(harness, [reply]);
	assert.equal(await drawnWhenRedrawn(harness, DONE_REPLY, PLAIN_EQUAL_PARTS_REPLY), PLAIN_EQUAL_PARTS_REPLY);
	assert.equal(harness.drawnText(DONE_REPLY), PLAIN_EQUAL_PARTS_REPLY);
});

void test("with the layer on, a partly reworded reply of one text part is drawn as its mix with Partly reworded and the reason, and no original beside it", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-partly" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);
	await runTurn(harness, [assistant([{ type: "text", text: REPLY_2 }])]);
	const drawn = `${MIX_REPLY}\n\nPartly reworded: ${PARTLY_REASON}`;
	assert.equal(await drawnWhenRedrawn(harness, REPLY_2, drawn), drawn);
	assert.equal(harness.drawnText(REPLY_2), drawn);
});

void test("with the layer on, a partly reworded reply of two text parts is drawn as its mix with Partly reworded and the reason in its first part, and its second part gives way to it", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-partly" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);

	const reply = assistant([
		{ type: "text", text: "All is checked." },
		{ type: "thinking", thinking: "Work out the last words." },
		{ type: "text", text: "Nothing waits on you." },
	]);

	await runTurn(harness, [reply]);
	const drawn = `${MIX_TWOPART_REPLY}\n\nPartly reworded: ${PARTLY_REASON}`;
	assert.equal(await drawnWhenRedrawn(harness, "All is checked.", drawn), drawn);
	assert.equal(harness.drawnText("All is checked."), drawn);
	assert.equal(harness.drawnText("Nothing waits on you."), "");
});

void test("with the layer on, an answer with no text and a filled reason draws the original with Not reworded and the reason", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-null-failed" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);
	await runTurn(harness, [assistant([{ type: "text", text: REPLY }])]);
	const drawn = `${REPLY}\n\nNot reworded: the model gave nothing`;
	assert.equal(await drawnWhenRedrawn(harness, REPLY, drawn), drawn);
});

void test("/voice original draws a partly reworded reply as its original with As the agent wrote it, and again as its mix with its line", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-partly" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);
	await runTurn(harness, [assistant([{ type: "text", text: REPLY_2 }])]);
	const drawn = `${MIX_REPLY}\n\nPartly reworded: ${PARTLY_REASON}`;
	assert.equal(await drawnWhenRedrawn(harness, REPLY_2, drawn), drawn);
	const voice = harness.commands.get("voice");
	assert.ok(voice);
	await voice.handler("original", harness.ctx());
	assert.equal(harness.drawnText(REPLY_2), `${REPLY_2}\n\nAs the agent wrote it`);
	await voice.handler("original", harness.ctx());
	assert.equal(harness.drawnText(REPLY_2), drawn);
});

void test("after a restart, a kept partly reworded reply is drawn as its mix with its Partly reworded line", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-partly" });
	harness.setSessionEntries([{ id: "entry-1", type: "message", message: assistant([{ type: "text", text: REPLY_2 }]) }]);
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	const drawn = `${MIX_REPLY}\n\nPartly reworded: ${PARTLY_REASON}`;
	assert.equal(await drawnWhenRedrawn(harness, REPLY_2, drawn), drawn);
	assert.deepEqual(replyCalls(harness.readLog()), []);
	const kept = harness.readLog().filter((call) => call.argv.includes("--kept"));
	assert.equal(kept.length, 1);
	assert.equal(kept[0].stdin, REPLY_2);
});

void test("when the same words come again after a partly reworded reply, the mix gives way to the waiting line", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-partly" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);
	await runTurn(harness, [assistant([{ type: "text", text: REPLY_2 }])]);
	const drawn = `${MIX_REPLY}\n\nPartly reworded: ${PARTLY_REASON}`;
	assert.equal(await drawnWhenRedrawn(harness, REPLY_2, drawn), drawn);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-slow" });
	await runTurn(harness, [assistant([{ type: "text", text: REPLY_2 }])]);
	assert.equal(harness.drawnText(REPLY_2), "Writing the plain version");
	assert.equal(await drawnWhenRedrawn(harness, REPLY_2, PLAIN_REPLY_2), PLAIN_REPLY_2);
});

void test("an answer printed at once is drawn well before 10 seconds while its factory closes only after 12 seconds, still running then and ending by itself", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-late-close" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);
	const started = Date.now();
	await runTurn(harness, [assistant([{ type: "text", text: REPLY_2 }])]);
	const drawn = `${MIX_REPLY}\n\nPartly reworded: ${PARTLY_REASON}`;
	assert.equal(await drawnWhenRedrawn(harness, REPLY_2, drawn, 4000), drawn);
	assert.ok(Date.now() - started < 9000, "the answer was drawn well before the 10 seconds were over");
	const pid = await waitForStandinPid(harness);
	assert.ok(pid > 0, "the stand-in wrote its process id");
	assert.equal(pidIsRunning(pid), true, "the stand-in was still running when its answer was drawn");
	const deadline = started + 16_000;

	while (pidIsRunning(pid) && Date.now() < deadline) {
		await harness.delay(100);
	}

	assert.equal(pidIsRunning(pid), false, "the stand-in ended by itself");
	assert.ok(Date.now() - started >= 11_000, "the stand-in was not ended by the pane at its 10 seconds");
	assert.equal(harness.drawnText(REPLY_2), drawn, "what the factory did after its line changed nothing");
});

void test("a line that arrives in two pieces is taken whole, while the factory is still running after it", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-split-line" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await runTurn(harness, [assistant([{ type: "text", text: REPLY }])]);
	assert.equal(await drawnWhenRedrawn(harness, REPLY, PLAIN_REPLY, 3000), PLAIN_REPLY);
	const pid = await waitForStandinPid(harness);
	assert.ok(pid > 0, "the stand-in wrote its process id");
	assert.equal(pidIsRunning(pid), true, "the stand-in was still running when the whole line was drawn");
});

void test("a stand-in that prints half a line and then hangs is stopped at 10 seconds with the original drawn", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-half-hang-reply" });
	const ctx = harness.ctx();
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, ctx);
	const message = assistant([{ type: "text", text: REPLY }]);
	await harness.handlers.get("message_start")({ type: "message_start", message }, ctx);
	await harness.handlers.get("message_end")({ type: "message_end", message }, ctx);
	assert.equal(await drawnWhenRedrawn(harness, REPLY, "Writing the plain version"), "Writing the plain version");
	const pid = await waitForStandinPid(harness);
	assert.ok(pid > 0, "the stand-in wrote its process id");
	await harness.delay(9000);
	assert.equal(harness.drawnText(REPLY), "Writing the plain version");
	assert.equal(pidIsRunning(pid), true, "the stand-in was still hanging before the pane stopped it");
	const drawn = `${REPLY}\n\nNot reworded: the plain version was not written in time`;
	assert.equal(await drawnWhenRedrawn(harness, REPLY, drawn, 4000), drawn);
	const deadline = Date.now() + 3000;

	while (pidIsRunning(pid) && Date.now() < deadline) {
		await harness.delay(100);
	}

	assert.equal(pidIsRunning(pid), false, "the pane stopped the hanging stand-in");
});

/** The stand-in answers at once and then goes on writing new files into the test folder for about a second, as a lagging stand-in writes its log after a test has ended. Cleanup must hold against files added while removal is under way, so the after hook does not fail the test while the stand-in is still writing. */
void test("a stand-in that goes on writing into the test folder after its answer does not fail cleanup", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FAKE_FACTORY_MODE: "on-late-write" });
	await harness.handlers.get("session_start")({ type: "session_start", reason: "startup" }, harness.ctx());
	await settingOn(harness);
	await runTurn(harness, [assistant([{ type: "text", text: REPLY }])]);
	assert.equal(await drawnWhenRedrawn(harness, REPLY, PLAIN_REPLY), PLAIN_REPLY);
});
