/**
 * Tests for extensions/plain-voice.ts, driven through the ExtensionAPI pi
 * gives it, with a stand-in `factory` first on PATH that writes down its
 * arguments and standard input. The stand-in's behaviour is picked by
 * FAKE_FACTORY_MODE: hang, fail, or anything else returned as the setting.
 * All texts are made up.
 */

import assert from "node:assert/strict";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync, mkdirSync, chmodSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import plainVoiceExtension from "../extensions/plain-voice.ts";

const REPLY = "The notebooks indexer failed again on this Mac, so lessons stopped saving for six hours. Nothing was lost because a second copy route kept working.";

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
let stdin = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (chunk) => { stdin += chunk; });
process.stdin.on("end", () => {
	const log = process.env.FAKE_FACTORY_LOG;
	if (log) {
		fs.appendFileSync(log, JSON.stringify({ argv: process.argv.slice(2), stdin }) + "\\n");
	}
	const mode = process.env.FAKE_FACTORY_MODE || "record";
	if (mode === "hang") {
		if (process.env.FAKE_FACTORY_PID) {
			fs.writeFileSync(process.env.FAKE_FACTORY_PID, String(process.pid));
		}
		setTimeout(() => {}, 30000);
		return;
	}
	if (mode === "fail") {
		process.stderr.write("stand-in factory failed\\n");
		process.exit(9);
	}
	process.stdout.write(JSON.stringify({ setting: mode, text: null, reason: "" }) + "\\n");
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

	const pi = {
		on(name, handler) {
			handlers.set(name, handler);
		},

		registerCommand() {},

		registerMarkdownTransformer(transformer) {
			transformers.push(transformer);
		},
	};

	plainVoiceExtension(pi);

	const ctx = (mode = "tui") => ({
		mode,
		hasUI: mode === "tui",
		ui: {
			notify(message, level) {
				notifies.push({ message, level });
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
	t.after(() => {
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

		rmSync(dir, { recursive: true, force: true });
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

	const drawnText = (text) => {
		let drawn = text;

		for (const transformer of transformers) {
			drawn = transformer(drawn, { messageType: "assistant", isStreaming: false, availableWidth: 80 });
		}

		return drawn;
	};

	return { ctx, delay, drawnText, emptyDir, handlers, notifies, readLog, applyEnv, waitForLog };
}

/** One assistant message as agent_end reports it. */
function assistant(content, stopReason = "stop") {
	return { role: "assistant", content, stopReason };
}

async function runTurn(harness, messages, { aborted = false, mode = "tui" } = {}) {
	const ctx = harness.ctx(mode);
	await harness.handlers.get("agent_start")({ type: "agent_start" }, ctx);
	await harness.handlers.get("agent_end")({ type: "agent_end", messages }, ctx);
	await harness.handlers.get("agent_settled")({ type: "agent_settled", aborted }, ctx);
}

async function settledDelay(harness, messages, options) {
	await runTurn(harness, messages, options);
	await harness.delay(400);
}

/**
 * One settled reply and the next prompt after it: settling must not wait
 * for the factory, and the next prompt must be taken at once, with the
 * voice section in place as proof the prompt ran.
 */
async function settleAndNextPrompt(harness, label) {
	const ctx = harness.ctx();
	await harness.handlers.get("agent_start")({ type: "agent_start" }, ctx);
	await harness.handlers.get("agent_end")({ type: "agent_end", messages: [assistant([{ type: "text", text: REPLY }])] }, ctx);
	const started = performance.now();
	await harness.handlers.get("agent_settled")({ type: "agent_settled", aborted: false }, ctx);
	assert.ok(performance.now() - started < 1000, `${label} factory delayed settling`);
	const sections = {};
	const promptStarted = performance.now();
	await harness.handlers.get("before_agent_start")({ type: "before_agent_start", systemPromptOptions: { sections } }, ctx);
	assert.ok(performance.now() - promptStarted < 1000, `${label} factory delayed the next prompt`);
	assert.equal(sections.plain_voice, BASELINE_VOICE);
}

void test("hands the closing reply whole, once, with the pane name in a Manager pane", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FACTORY_PM_AGENT: "pm-madeup", FACTORY_MANAGER_PID: String(process.pid) });
	await runTurn(harness, [assistant([{ type: "text", text: REPLY }])]);
	const calls = await harness.waitForLog(1);
	assert.equal(calls.length, 1);
	assert.deepEqual(calls[0].argv, ["plain", "--reply", "--pane", "pm-madeup"]);
	assert.equal(calls[0].stdin, REPLY);
});

void test("hands the closing reply whole, once, without a pane name elsewhere", async (t) => {
	const harness = makeHarness(t);
	harness.applyEnv({ FACTORY_MANAGER_PID: null, FACTORY_PM_AGENT: null });
	await runTurn(harness, [assistant([{ type: "text", text: REPLY }])]);
	const calls = await harness.waitForLog(1);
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
	const calls = await harness.waitForLog(1);
	assert.equal(calls.length, 1);
	assert.equal(calls[0].stdin, "First part of the answer. Second part follows.");
});

void test("hands over only the last message of a run with progress lines, and only once", async (t) => {
	const harness = makeHarness(t);
	await runTurn(harness, [
		assistant([{ type: "text", text: "Checking the notebooks now." }, { type: "toolCall", id: "call-1", name: "bash", arguments: { command: "true" } }], "toolUse"),
		{ role: "toolResult", toolCallId: "call-1", toolName: "bash", content: [{ type: "text", text: "checked" }] },
		assistant([{ type: "text", text: REPLY }]),
	]);
	const calls = await harness.waitForLog(1);
	await harness.delay(300);
	assert.equal(harness.readLog().length, 1);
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
	assert.deepEqual(harness.readLog(), []);
});

void test("hands over nothing for thinking only", async (t) => {
	const harness = makeHarness(t);
	await settledDelay(harness, [assistant([{ type: "thinking", thinking: "Work out what to say next." }])]);
	assert.deepEqual(harness.readLog(), []);
});

void test("hands over nothing when the settle reports an abort the message does not", async (t) => {
	const harness = makeHarness(t);
	await settledDelay(harness, [assistant([{ type: "text", text: REPLY }])], { aborted: true });
	assert.deepEqual(harness.readLog(), []);
});

void test("hands over nothing when the last message ended aborted", async (t) => {
	const harness = makeHarness(t);
	await settledDelay(harness, [assistant([{ type: "text", text: REPLY }], "aborted")], { aborted: false });
	assert.deepEqual(harness.readLog(), []);
});

void test("hands over nothing for a turn that ended in an error", async (t) => {
	const harness = makeHarness(t);
	await settledDelay(harness, [assistant([{ type: "text", text: REPLY }], "error")]);
	assert.deepEqual(harness.readLog(), []);
});

void test("hands over nothing without a screen", async (t) => {
	const harness = makeHarness(t);
	await settledDelay(harness, [assistant([{ type: "text", text: REPLY }])], { mode: "json" });
	assert.deepEqual(harness.readLog(), []);
});

for (const setting of ["record", "off"]) {
	void test(`draws byte for byte the same text with the setting on ${setting}`, async (t) => {
		const harness = makeHarness(t);
		harness.applyEnv({ FAKE_FACTORY_MODE: setting, FACTORY_MANAGER_PID: null, FACTORY_PM_AGENT: null });
		await runTurn(harness, [assistant([{ type: "text", text: REPLY }])]);
		const calls = await harness.waitForLog(1);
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
			const calls = await harness.waitForLog(1);
			assert.equal(calls.length, 1);
			assert.equal(calls[0].stdin, REPLY);
			await harness.delay(400);
		}

		assert.deepEqual(harness.notifies, []);
		assert.equal(harness.drawnText(REPLY), REPLY);
	});
}

void test("the prompt rules and the messages handed to the model are the same as before for one made-up exchange", async (t) => {
	const harness = makeHarness(t);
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
	await harness.handlers.get("agent_start")({ type: "agent_start" }, ctx);

	const messageEnd = harness.handlers.get("message_end");

	if (messageEnd) {
		for (let index = 0; index < handed.length; index += 1) {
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

	await harness.handlers.get("agent_end")({ type: "agent_end", messages: handed }, ctx);
	await harness.handlers.get("agent_settled")({ type: "agent_settled", aborted: false }, ctx);
	assert.deepEqual(handed, expected);
});
