import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";

import { startRecording, type Recording } from "./recorder";
import { pickLang, signInError, tr, type TextKey } from "./text";

/** What the app core (Rust) tells the window. The device token never reaches this page. */
interface Status {
  signed_in: boolean;
  device_name: string;
  assistant_name: string;
}
interface SignInStart {
  user_code: string;
}
interface Approval {
  id: string;
  summary: string;
  tool: string;
}
type ChatEvent =
  | { kind: "delta"; text: string }
  | { kind: "done"; text: string }
  | { kind: "error"; detail: string };

const lang = pickLang(navigator.language);
const t = (key: TextKey, vars?: Record<string, string>) => tr(lang, key, vars);
const app = document.getElementById("app")!;

function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  props: Partial<HTMLElementTagNameMap[K]> & { className?: string } = {},
  ...children: (Node | string | null)[]
): HTMLElementTagNameMap[K] {
  const node = Object.assign(document.createElement(tag), props);
  for (const child of children) if (child !== null) node.append(child);
  return node;
}

function errorText(err: unknown): string {
  return typeof err === "string" && err.length < 300 ? err : t("error");
}

// --- signed out -----------------------------------------------------------------------------

function renderSignIn(message?: string) {
  const button = el("button", { className: "primary", textContent: t("signInButton") });
  button.onclick = async () => {
    button.disabled = true;
    try {
      const start = await invoke<SignInStart>("start_sign_in");
      renderWaiting(start.user_code);
    } catch (err) {
      renderSignIn(errorText(err));
    }
  };
  app.replaceChildren(
    el(
      "section",
      { className: "center" },
      el("div", { className: "avatar", textContent: "S", ariaHidden: "true" }),
      el("h1", { textContent: t("signInTitle") }),
      el("p", { className: "hint", textContent: t("signInIntro") }),
      message ? el("p", { className: "alert", role: "alert", textContent: message }) : null,
      button,
    ),
  );
}

function renderWaiting(code: string) {
  const again = el("button", { className: "small", textContent: t("openAgain") });
  again.onclick = () => void invoke("open_sign_in_page");
  const cancel = el("button", { className: "small", textContent: t("cancel") });
  cancel.onclick = async () => {
    await invoke("cancel_sign_in");
    renderSignIn();
  };
  app.replaceChildren(
    el(
      "section",
      { className: "center" },
      el("p", { textContent: t("codeIntro") }),
      el("div", { className: "code", textContent: code, ariaLabel: code.split("").join(" ") }),
      el("p", { className: "hint", textContent: t("waiting") }),
      el("div", { className: "row" }, again, cancel),
    ),
  );
}

// --- signed in: the floating bar ------------------------------------------------------------

async function renderBar(status: Status) {
  const name = status.assistant_name || "Tara";
  const log = el("div", { className: "body" });
  const approvals = el("div", { className: "approvals" });
  const input = el("textarea", { placeholder: t("placeholder"), ariaLabel: t("placeholder"), maxLength: 8000 });
  const send = el("button", { className: "primary", textContent: t("send") });
  const speak = el("button", { textContent: t("speak") });
  const signOut = el("button", { className: "small", textContent: t("signOut") });
  const hide = el("button", { className: "small", textContent: t("hide") });
  hide.onclick = () => void invoke("hide_bar");
  let busy = false;
  let recording: Recording | null = null;

  log.append(el("p", { className: "hint", textContent: t("hello", { name }) }));
  log.append(el("p", { className: "hint", textContent: t("hotkey") }));

  function showError(message: string) {
    log.append(el("p", { className: "alert", role: "alert", textContent: message }));
    log.scrollTop = log.scrollHeight;
  }

  async function refreshApprovals() {
    let items: Approval[] = [];
    try {
      items = await invoke<Approval[]>("pending_approvals");
    } catch {
      return;
    }
    approvals.replaceChildren();
    if (items.length === 0) return;
    const card = el("div", { className: "card" }, el("strong", { textContent: t("approvalsTitle") }));
    for (const item of items) {
      const yes = el("button", { className: "small primary", textContent: t("approve") });
      const no = el("button", { className: "small", textContent: t("reject") });
      const decide = async (approve: boolean) => {
        yes.disabled = no.disabled = true;
        try {
          await invoke("decide_approval", { id: item.id, approve });
        } catch (err) {
          showError(errorText(err));
        }
        await refreshApprovals();
      };
      yes.onclick = () => void decide(true);
      no.onclick = () => void decide(false);
      card.append(el("div", { textContent: item.summary || item.tool }), el("div", { className: "row" }, yes, no));
    }
    approvals.append(card);
  }

  async function ask() {
    const text = input.value.trim();
    if (!text || busy) return;
    busy = true;
    send.disabled = true;
    input.value = "";
    log.append(el("div", { className: "reply you", textContent: text }));
    const reply = el("div", { className: "reply", textContent: t("thinking") });
    log.append(reply);
    let first = true;
    const stop = await listen<ChatEvent>("chat", ({ payload }) => {
      if (payload.kind === "delta") {
        reply.textContent = (first ? "" : reply.textContent) + payload.text;
        first = false;
      } else if (payload.kind === "done") {
        reply.textContent = payload.text || reply.textContent;
      } else {
        reply.textContent = payload.detail;
        reply.classList.add("alert");
      }
      log.scrollTop = log.scrollHeight;
    });
    try {
      await invoke("send_message", { text });
    } catch (err) {
      reply.textContent = errorText(err);
      reply.classList.add("alert");
    } finally {
      stop();
      busy = false;
      send.disabled = false;
      input.focus();
      await refreshApprovals();
    }
  }

  async function toggleVoice() {
    if (recording) {
      recording.stop();
      return;
    }
    try {
      recording = await startRecording(
        async (audio, durationMs) => {
          recording = null;
          speak.className = "";
          speak.textContent = t("speak");
          try {
            const text = await invoke<string>("transcribe", audio, {
              headers: { "x-duration-ms": String(Math.round(durationMs)) },
            });
            input.value = input.value ? `${input.value} ${text}` : text;
            input.focus();
          } catch (err) {
            showError(errorText(err));
          }
        },
        (seconds) => {
          speak.replaceChildren(el("span", { className: "dot", ariaHidden: "true" }), `${t("listening")} 0:${String(seconds).padStart(2, "0")} · ${t("stop")}`);
        },
      );
      speak.className = "listening";
      speak.replaceChildren(el("span", { className: "dot", ariaHidden: "true" }), `${t("listening")} · ${t("stop")}`);
    } catch {
      showError(t("micBlocked"));
    }
  }

  send.onclick = () => void ask();
  speak.onclick = () => void toggleVoice();
  input.onkeydown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void ask();
    }
  };
  signOut.onclick = async () => {
    await invoke("sign_out");
    renderSignIn();
  };

  const head = el(
      "header",
      { className: "bar-head" },
      el("div", { className: "avatar", textContent: name.charAt(0).toUpperCase(), ariaHidden: "true" }),
      el("div", {}, el("div", { className: "title", textContent: name }), el("div", { className: "sub", textContent: status.device_name })),
      el("div", { className: "spacer" }),
      signOut,
      hide,
    );
  // Drag the frameless bar by its header (Tauri reads this attribute).
  head.setAttribute("data-tauri-drag-region", "");
  head.querySelectorAll("div").forEach((div) => div.setAttribute("data-tauri-drag-region", ""));
  app.replaceChildren(
    head,
    log,
    approvals,
    el("form", { className: "composer", onsubmit: (e: Event) => e.preventDefault() }, input, speak, send),
  );
  input.focus();
  await refreshApprovals();
}

// --- start -----------------------------------------------------------------------------------

async function boot() {
  await listen<{ status: "done" | "error"; code?: string; detail?: string }>("sign-in", async ({ payload }) => {
    if (payload.status === "done") await renderBar(await invoke<Status>("session_status"));
    else if (payload.code !== "store") renderSignIn(t(signInError(payload.code ?? "")));
  });
  await listen("focus-input", () => document.querySelector("textarea")?.focus());
  const status = await invoke<Status>("session_status");
  if (status.signed_in) await renderBar(status);
  else renderSignIn();
}

void boot();
