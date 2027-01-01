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
 * When a turn ends on a screen, the closing reply is handed whole and
 * once to `factory plain --reply` on standard input, in the background
 * and unawaited, so a hanging, failing or absent command delays nothing
 * and shows nothing. That command knows whether plain wording is on,
 * recording or off and does the rest; this extension never calls a
 * model or the rewriter itself, and never touches the conversation
 * the model reads.
 */
import { spawn } from "node:child_process";
import type { AgentEndEvent, ExtensionAPI } from "@earendil-works/pi-coding-agent";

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

type Mode = "strict" | "relaxed" | "off";

/** One message of a run, as `agent_end` reports it. */
type RunMessage = AgentEndEvent["messages"][number];

/** The assistant messages among a run's messages. */
type AssistantRunMessage = Extract<RunMessage, { role: "assistant" }>;

/**
 * The closing reply of a run: the text of its last assistant message when
 * that message carries no tool call, as one whole piece. A message ending
 * in a tool call is a progress line, thinking carries no text, and an
 * aborted or failed ending is not a reply put to the person, so each of
 * those gives an empty string and hands over nothing. Text parts are
 * joined with nothing between them, so the reply goes over byte for byte
 * as the agent wrote it; joining with a separator would add characters
 * the reply never had.
 */
function closingReplyOf(messages: ReadonlyArray<RunMessage>): string {
	const last = [...messages].reverse().find((message): message is AssistantRunMessage => message.role === "assistant");

	if (last === undefined || last.stopReason === "aborted" || last.stopReason === "error") {
		return "";
	}

	if (last.content.some((part) => part.type === "toolCall")) {
		return "";
	}

	return last.content.flatMap((part) => (part.type === "text" ? [part.text] : [])).join("");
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

/**
 * Hands one closing reply to `factory plain --reply` on standard input
 * and returns at once. The child is detached and unawaited, its output is
 * discarded, and every failure to start it is swallowed, because while
 * the layer records or is off the person must see and wait for nothing
 * new: a factory that hangs, fails or is absent leaves the reply as
 * written and the next prompt taken at once. Awaiting it would put that
 * command's worst day on the person's next turn.
 */
function handOver(reply: string): void {
	const pane = paneAgent();
	const args = pane === "" ? ["plain", "--reply"] : ["plain", "--reply", "--pane", pane];

	try {
		const child = spawn("factory", args, { detached: true, stdio: ["pipe", "ignore", "ignore"] });
		child.on("error", () => {});
		child.stdin?.on("error", () => {});
		child.stdin?.end(reply);
		child.unref();
	} catch {
		// No factory could be started, so the reply stands as written.
	}
}

export default function plainVoiceExtension(pi: ExtensionAPI): void {
	let mode: Mode = "strict";

	/** The closing reply of the run going on, as `agent_end` read it, handed over once when the run settles. */
	let closingReply = "";

	/** Clears what the next run reads, for a run that ended however it ended. */
	const resetRun = (): void => {
		closingReply = "";
	};

	pi.on("agent_start", async () => {
		resetRun();
	});

	pi.on("agent_end", async (event) => {
		closingReply = closingReplyOf(event.messages);
	});

	// The handover runs at `agent_settled`, the point pi has finished the turn for good and
	// says whether the person aborted it, which `agent_end` does not. Nothing is handed over
	// without a screen: pi has nowhere to draw, so there is no closing reply to reword.
	pi.on("agent_settled", async (event, ctx) => {
		const reply = closingReply;
		resetRun();

		if (event.aborted || reply === "" || ctx.mode !== "tui") {
			return;
		}

		handOver(reply);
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
		description: "Show or set plain-voice enforcement (strict|relaxed|off, session only)",
		handler: async (args, ctx) => {
			const want = args.trim().toLowerCase();

			if (want === "strict" || want === "relaxed" || want === "off") {
				mode = want;
				ctx.ui.notify(`plain-voice: ${mode}`, "info");

				return;
			}

			ctx.ui.notify(`plain-voice: ${mode} (strict|relaxed|off)`, "info");
		},
	});
}
