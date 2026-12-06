// Dependency-free UI. All text from the server/AI is inserted with textContent (never innerHTML).
const { invoke } = window.__TAURI__.core;
const { listen } = window.__TAURI__.event;
const $ = (id) => document.getElementById(id);

function show(view) {
  $("signin").hidden = view !== "signin";
  $("bar").hidden = view !== "bar";
}

function line(text, cls) {
  const p = document.createElement("p");
  p.textContent = text;
  if (cls) p.className = cls;
  $("reply").appendChild(p);
  $("reply").scrollTop = $("reply").scrollHeight;
}

async function refresh() {
  try {
    const me = await invoke("status");
    if (!me) return show("signin");
    $("who").textContent = `${me.email} · ${me.workspace.name}`;
    show("bar");
    $("prompt").focus();
  } catch (e) {
    show("signin");
    $("signin-msg").textContent = String(e);
  }
}

$("login-btn").addEventListener("click", async () => {
  $("signin-msg").textContent = "Waiting for you to finish in the browser…";
  try {
    await invoke("login");
    await refresh();
  } catch (e) {
    $("signin-msg").textContent = String(e);
  }
});

$("logout").addEventListener("click", async () => {
  await invoke("logout");
  $("reply").textContent = "";
  show("signin");
});

async function ask(text) {
  line(`You: ${text}`);
  try {
    const run = await invoke("send", { content: text });
    line(run.reply ?? "");
    for (const a of run.approvals ?? []) {
      if (a.tool !== "device_action" || a.status !== "pending") continue;
      line("Waiting for your confirmation…", "note");
      try {
        line(await invoke("handle_approval", { id: a.id }), "note");
      } catch (e) {
        line(String(e), "note");
      }
    }
  } catch (e) {
    if (String(e) === "signed_out") return show("signin");
    line(String(e), "note");
  }
}

$("ask").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const text = $("prompt").value.trim();
  if (!text) return;
  $("prompt").value = "";
  ask(text);
});

document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape") invoke("hide_bar");
});

// --- push-to-talk: the mic is on only while the button is held ---
let recorder = null;
let stream = null;
let startedAt = 0;

async function startTalking(ev) {
  ev.preventDefault();
  $("ptt").setPointerCapture?.(ev.pointerId);
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch {
    line("Microphone is not available.", "note");
    return;
  }
  const chunks = [];
  recorder = new MediaRecorder(stream);
  recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data);
  recorder.onstop = async () => {
    const duration = (Date.now() - startedAt) / 1000;
    const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
    cleanup();
    if (duration < 0.4) return;
    try {
      const bytes = Array.from(new Uint8Array(await blob.arrayBuffer()));
      const r = await invoke("transcribe", { bytes, mime: (blob.type || "audio/webm").split(";")[0], duration });
      $("prompt").value = r.text ?? "";
      $("prompt").focus();
    } catch (e) {
      line(String(e), "note");
    }
  };
  startedAt = Date.now();
  recorder.start();
  $("ptt").classList.add("on");
  $("mic").hidden = false;
}

function cleanup() {
  stream?.getTracks().forEach((t) => t.stop());
  stream = null;
  recorder = null;
  $("ptt").classList.remove("on");
  $("mic").hidden = true;
}

function stopTalking() {
  if (recorder && recorder.state !== "inactive") recorder.stop();
  else cleanup();
}

$("ptt").addEventListener("pointerdown", startTalking);
$("ptt").addEventListener("pointerup", stopTalking);
$("ptt").addEventListener("pointercancel", stopTalking);

listen("bar-shown", () => {
  refresh();
});

refresh();
