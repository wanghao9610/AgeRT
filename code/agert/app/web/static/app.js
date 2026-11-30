/**
 * @fileoverview Client-side controller for the AgeRT web UI.
 *
 * Manages the WebSocket connection to the AgeRT web server, renders escaped
 * HTML chat entries sent by the server, uploads and previews multimodal file
 * attachments, handles interactive approval/question prompts, maintains
 * per-chat draft prompts and command/path autocomplete menus, and binds
 * keyboard/mouse interactions.
 *
 * Security model: finished entries and pending question bodies arrive as
 * server-escaped HTML and are inserted via `innerHTML`, raster previews load
 * exclusively from same-origin `media/...` routes under `img-src 'self'`, and
 * all client-originated strings (statuses, error toasts, chat titles, thinking
 * previews) are written strictly via `textContent` or `createTextNode`.
 */

/**
 * Shorthand DOM lookup by element ID.
 *
 * @param {string} id - Element `id` attribute value.
 * @returns {HTMLElement | null} Matching element, if present.
 */
const $ = (id) => document.getElementById(id);

// ============================================================================
// Constants & Mutable Client State
// ============================================================================

/** Pixel threshold from the bottom within which auto-follow stays engaged. */
const NEAR = 60;
/** Grace period (ms) after showing a prompt during which key answers are ignored. */
const GRACE = 400;
/** Context utilization ratio above which the token meter enters warning state. */
const HIGH = 0.8;
/** Custom WebSocket close code sent by the server when authentication fails. */
const DENIED = 4401;
/** Ordered permission modes cycled by Shift+Tab and the mode selector bar. */
const MODES = ["ask", "edits", "auto"];

/** @type {WebSocket | null} Active WebSocket instance. */
let socket = null;
/** @type {string} Bearer token parsed from the URL hash, storage, or unlock form. */
let token = "";
/** @type {boolean} Whether the active WebSocket is connected and authenticated. */
let online = false;
/** @type {number} Timeout ID for auto-hiding the transient error toast. */
let toasted = 0;

/** @type {Array<{id: string, title?: string, working?: boolean, asking?: boolean}>} */
let chats = [];
/** @type {string | null} ID of the currently displayed chat session. */
let chat = null;
/** @type {{status?: object, live?: object | null, pending?: object | null}} */
let state = {};
/** @type {Map<number, {id: number, kind: string, html: string, text: string}>} */
let texts = new Map();
/** @type {Array<{name: string, usage: string, description: string}>} */
let commands = [];
/** @type {Array<[string, string]>} Keybinding hint pairs rendered for `?`. */
let shortcuts = [];
/** @type {Map<string | null, string>} Unsent composer drafts keyed by chat ID. */
const drafts = new Map();
/** @type {Map<string | null, Array<{id: string, uri: string, mime: string, name: string, size: number, kind: string, inline?: boolean, preview_url: string}>>} Staged upload attachments keyed by chat ID. */
const attachments = new Map();
/** @type {Map<string, number>} Number of in-flight HTTP file uploads per chat ID. */
const uploading = new Map();
/** @type {number} Monotonic counter invalidating superseded connect attempts. */
let attempt = 0;

/** @type {Array<{label: string, text: string, value?: string}>} Active popup menu rows. */
let menu = [];
/** @type {number} Currently highlighted index in `menu`. */
let index = 0;
/** @type {number | null} Index into recalled user prompts, or null when typing fresh. */
let recalled = null;
/** @type {number} `performance.now()` timestamp when the current pending ask opened. */
let asked = 0;
/** @type {boolean} Whether log scrolling automatically pins to the newest entry. */
let following = true;

// ============================================================================
// DOM & Local Storage Helpers
// ============================================================================

/**
 * Create an element with an optional class list and plain text content.
 *
 * @param {string} tag - HTML tag name.
 * @param {string} [className=""] - CSS class string.
 * @param {string} [text=""] - Plain text assigned via `textContent`.
 * @returns {HTMLElement} Newly created element.
 */
function el(tag, className = "", text = "") {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;
  return node;
}

/**
 * Create a non-submitting `<button>` element bound to a click handler.
 *
 * @param {string} className - CSS class string.
 * @param {string} text - Visible button label.
 * @param {(event: MouseEvent) => void} act - Click event listener.
 * @returns {HTMLButtonElement} Configured button element.
 */
function button(className, text, act) {
  const node = el("button", className, text);
  node.type = "button";
  node.addEventListener("click", act);
  return node;
}

/**
 * Persist a key/value pair in `localStorage`, ignoring quota/privacy errors.
 *
 * @param {string} key - Storage key name.
 * @param {string} value - Value to store.
 * @returns {void}
 */
function keep(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {}
}

/**
 * Read a key from `localStorage`, returning `null` if storage is unavailable.
 *
 * @param {string} key - Storage key name.
 * @returns {string | null} Stored value, or `null` when missing or blocked.
 */
function kept(key) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

// ============================================================================
// WebSocket Transport & Link Authentication
// ============================================================================

/**
 * Exchange the Bearer token for an HttpOnly SameSite=Strict cookie so same-origin
 * `<img>` thumbnails under `/media/...` authenticate cleanly under `img-src 'self'`.
 *
 * @returns {Promise<void>}
 */
async function auth() {
  if (!token) return;
  try {
    await fetch("auth", {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    });
  } catch {}
}

/**
 * Exchange the auth cookie, open a WebSocket connection, and attach handlers.
 *
 * Guards against superseded connect attempts via `attempt` and stale socket
 * events (for example after a hash change or manual unlock) by verifying
 * `opened === socket`.
 *
 * @returns {Promise<void>}
 */
async function connect() {
  const seq = ++attempt;
  // Clear active socket before awaiting /auth so closing a superseded socket
  // cannot fire stale onclose/showGate handlers during the async gap.
  socket = null;
  setOnline(false);
  await auth();
  if (seq !== attempt) return;
  const url = new URL("ws", location.href);
  url.protocol = url.protocol.replace("http", "ws");
  url.hash = url.search = "";
  const opened = (socket = new WebSocket(url));
  // Authenticate immediately on open and request the active chat (if any).
  opened.onopen = () => opened.send(JSON.stringify({ token, chat }));
  opened.onmessage = (event) => {
    if (opened !== socket) return;
    const message = JSON.parse(event.data);
    setOnline(true);
    HANDLERS[message.type](message);
    // Scroll synchronously before browser layout/scroll events fire, otherwise
    // DOM growth would look as if the user manually scrolled away from bottom.
    if (following) showLatest();
  };
  opened.onclose = (event) => {
    if (opened !== socket) return;
    setOnline(false);
    if (event.code === DENIED) showGate();
    else setTimeout(() => opened === socket && connect(), 1000);
  };
}

/**
 * Update connection status indicators and composer button availability.
 *
 * @param {boolean} value - True once a valid server message is received.
 * @returns {void}
 */
function setOnline(value) {
  online = value;
  $("offline").hidden = online;
  if (online) $("gate").hidden = true;
  showSend();
}

/**
 * Send a typed JSON command scoped to the active chat over WebSocket.
 *
 * @param {string} type - Server command name (e.g. `"submit"`, `"mode"`).
 * @param {Record<string, unknown>} [data={}] - Extra payload fields.
 * @returns {boolean} True if transmitted, false when currently offline.
 */
function send(type, data = {}) {
  if (!online || socket?.readyState !== WebSocket.OPEN) return false;
  socket.send(JSON.stringify({ type, chat, ...data }));
  return true;
}

/**
 * Extract auth token and target chat ID from the URL fragment (`#...`).
 *
 * Fragments are never transmitted in HTTP requests. When a token is present in
 * the link, it is cached in `localStorage` and scrubbed from the visible URL.
 *
 * @returns {void}
 */
function readLink() {
  const link = new URLSearchParams(location.hash.slice(1));
  token = link.get("token") ?? kept("agert.token") ?? "";
  chat = link.get("chat") ?? chat;
  if (link.has("token")) keep("agert.token", token);
  showLink();
}

/**
 * Rewrite the browser URL without reloading to keep `#chat=...` current while
 * stripping any `#token=...` parameter from the address bar.
 *
 * @returns {void}
 */
function showLink() {
  history.replaceState(null, "", chat ? `#chat=${chat}` : location.pathname + location.search);
}

/**
 * Display the token-unlock overlay when the server rejects credentials.
 *
 * @returns {void}
 */
function showGate() {
  $("gate-error").textContent = $("gate").hidden ? "" : "That link does not match the running AgeRT server.";
  $("gate").hidden = false;
  $("link").focus();
}

// ============================================================================
// Inbound Server Message Dispatch
// ============================================================================

/** @type {Record<string, (message: any) => void>} */
const HANDLERS = {
  /** Replace the sidebar chat list and refresh active-chat indicators. */
  chats(message) {
    chats = message.chats;
    // Evict staged attachments, upload counters, and drafts for closed chats.
    const active = new Set(chats.map((item) => item.id));
    for (const id of [...attachments.keys()]) {
      if (!active.has(id)) attachments.delete(id);
    }
    for (const id of [...uploading.keys()]) {
      if (!active.has(id)) uploading.delete(id);
    }
    for (const id of [...drafts.keys()]) {
      if (!active.has(id)) drafts.delete(id);
    }
    if (chat && !active.has(chat)) showAttachments();
    showChats();
  },

  /** Switch to or initialize a full chat view with history, commands, and state. */
  chat(message) {
    if (message.chat !== chat) {
      // Preserve unsent input for the previous chat and restore the target's draft.
      if (alive(chat)) drafts.set(chat, $("prompt").value);
      setPrompt(drafts.get(message.chat) ?? "");
      document.body.classList.remove("side");
    }
    chat = message.chat;
    commands = message.commands;
    shortcuts = message.shortcuts;
    recalled = null;
    texts = new Map();
    $("log").replaceChildren();
    message.entries.forEach(addEntry);
    apply(message.state);
    showAttachments();
    showLink();
    showChats();
    showWelcome();
    showLatest();
    // Avoid popping virtual keyboards on touch devices on automatic chat load.
    if (!state.pending && matchMedia("(hover: hover)").matches) $("prompt").focus();
  },

  /** Append a single finalized entry belonging to the currently visible chat. */
  entry(message) {
    if (message.chat !== chat) return;
    addEntry(message.entry);
    showWelcome();
  },

  /** Remove entries invalidated by server-side truncation or rewind. */
  cut(message) {
    if (message.chat !== chat) return;
    for (const id of message.ids) {
      texts.delete(id);
      $(`entry-${id}`)?.remove();
    }
    showWelcome();
  },

  /** Apply partial state updates (status, live stream, pending prompt). */
  state(message) {
    if (message.chat === chat) apply(message);
  },

  /** Populate the prompt box from server-initiated prefill (e.g. slash actions). */
  fill(message) {
    if (message.chat !== chat || (message.keep && $("prompt").value)) return;
    setPrompt(message.text);
    $("prompt").focus();
  },

  /** Populate `@path` completion suggestions if the cursor token still matches. */
  paths(message) {
    if (pathWord() !== message.word) return;
    showMenu(message.paths.map((path) => ({ label: path, text: "", value: `@${path}` })));
  },

  /** Show a transient error notification banner. */
  error(message) {
    toast(message.text);
  },
};

/**
 * Display a temporary status/error toast for 6 seconds.
 *
 * @param {string} text - Error message to display.
 * @returns {void}
 */
function toast(text) {
  $("toast").textContent = text;
  $("toast").hidden = false;
  clearTimeout(toasted);
  toasted = setTimeout(() => ($("toast").hidden = true), 6000);
}

// ============================================================================
// Log Rendering & UI State Updates
// ============================================================================

/**
 * Append a rendered entry card to the conversation log and cache its metadata.
 *
 * @param {{id: number, kind: string, html: string, text: string}} entry - Server entry payload.
 * @returns {void}
 */
function addEntry(entry) {
  const node = el("article", `entry ${entry.kind}`);
  node.id = `entry-${entry.id}`;
  node.innerHTML = entry.html;
  texts.set(entry.id, entry);
  dress(node);
  $("log").append(node);
}

/**
 * Enhance server-rendered HTML with client-only styles and interactive buttons.
 *
 * Applies `data-grow` flex weights (avoiding inline `style` attributes in
 * server HTML) and injects "Copy" buttons into `.code` blocks.
 *
 * @param {HTMLElement} node - Container element whose descendants are decorated.
 * @returns {void}
 */
function dress(node) {
  for (const part of node.querySelectorAll("[data-grow]")) part.style.flexGrow = part.dataset.grow;
  for (const part of node.querySelectorAll(".code")) {
    const copy = el("button", "copy", "Copy");
    copy.type = "button";
    part.append(copy);
  }
}

/**
 * Merge partial state fields into `state` and refresh matching UI sections.
 *
 * @param {{status?: object, live?: object | null, pending?: object | null}} parts - State delta.
 * @returns {void}
 */
function apply(parts) {
  Object.assign(state, parts);
  if ("status" in parts) showStatus(parts.status);
  if ("live" in parts) showLive(parts.live);
  if ("pending" in parts) showPending(parts.pending);
}

/**
 * Render the sidebar chat list (newest first) and update the window title.
 *
 * Closing a chat requires a two-click confirmation (`sure` state) to prevent
 * accidental deletion, resetting if the pointer leaves the row.
 *
 * @returns {void}
 */
function showChats() {
  $("chats").replaceChildren(
    ...chats
      .map((item) => {
        const node = el("div", "chat");
        node.classList.toggle("here", item.id === chat);
        node.classList.toggle("working", item.working);
        node.classList.toggle("asking", item.asking);
        const name = button("name", "", () => send("open", { chat: item.id }));
        name.append(el("span", "", item.title || "New chat"));
        if (item.id === chat) name.setAttribute("aria-current", "true");
        if (item.asking) name.title = "Waiting for you";
        const shut = button("shut", "×", () => {
          if (shut.classList.contains("sure")) send("close", { chat: item.id });
          shut.classList.add("sure");
          shut.textContent = "Close?";
        });
        shut.setAttribute("aria-label", "Close the chat for good");
        shut.title = "Close the chat for good";
        // Disarm pending close confirmation if the user moves off the row.
        node.addEventListener("mouseleave", () => {
          shut.classList.remove("sure");
          shut.textContent = "×";
        });
        node.append(name, shut);
        return node;
      })
      .reverse(),
  );
  const here = chats.find((item) => item.id === chat);
  const title = here?.title || "New chat";
  const sign = here?.asking ? "? " : here?.working ? "● " : "";
  $("title").textContent = here?.title ?? "";
  document.title = `${sign}${title} · AgeRT`;
}

/**
 * Update header metadata, permission mode toggles, context meter, and queue.
 *
 * @param {{
 *   directory: string,
 *   model: string,
 *   details: string[],
 *   mode: string,
 *   context: number,
 *   limit: number,
 *   queue: string[],
 *   working?: boolean
 * }} status - Current session status snapshot.
 * @returns {void}
 */
function showStatus(status) {
  $("place").textContent = $("where").textContent = status.directory;
  $("about").textContent = [status.model, ...status.details].join(" · ");
  $("model").textContent = [status.model, ...status.details].join(" · ");
  for (const node of $("modes").children) {
    node.setAttribute("aria-pressed", String(node.dataset.mode === status.mode));
  }
  for (const mode of MODES) $("composer").classList.toggle(mode, mode === status.mode);
  const part = status.limit ? Math.min(1, status.context / status.limit) : 0;
  $("meter").hidden = !status.context;
  $("meter").classList.toggle("high", part > HIGH);
  $("meter").querySelector("svg").hidden = !status.limit;
  $("meter").title = status.limit
    ? `Last call: ${status.context.toLocaleString()} input tokens. The history is compacted beyond ~${status.limit.toLocaleString()}.`
    : `Last call: ${status.context.toLocaleString()} input tokens`;
  $("arc").style.strokeDasharray = `${part * 100} 100`;
  $("context").textContent = count(status.context);
  // Display only the first line of each queued prompt in the queue pill list.
  $("queue").replaceChildren(...status.queue.map((text) => el("li", "", text.split("\n")[0])));
  showSend();
}

/**
 * Format a token count compactly (e.g. `1250` -> `"1.3k"`).
 *
 * @param {number} number - Raw token count.
 * @returns {string} Compact display string.
 */
function count(number) {
  return number >= 1000 ? `${(number / 1000).toFixed(1)}k` : String(number);
}

/**
 * Render the in-flight streaming assistant/tool preview area.
 *
 * @param {{
 *   text: string,
 *   first: boolean,
 *   call: string,
 *   thought: string,
 *   phase: string,
 *   elapsed: number
 * } | null} live - Active turn streaming snapshot, or `null` when idle.
 * @returns {void}
 */
function showLive(live) {
  $("live").hidden = !live;
  if (!live) return;
  set($("live-text"), live.text);
  $("live-text").className = `entry ${live.first ? "assistant" : "more"}`;
  set($("live-call"), live.call);
  $("live-thought").hidden = !live.thought;
  $("live-thought").firstElementChild.replaceChildren(el("span", "", live.thought));
  // Mutate live-region text only when the phase changes so screen readers do
  // not re-announce the status on every timer tick.
  if ($("phase").textContent !== `${live.phase}…`) $("phase").textContent = `${live.phase}…`;
  $("elapsed").textContent = `${live.elapsed}s · esc to interrupt`;
}

/**
 * Conditionally update an element's visibility and HTML without disturbing
 * existing text selection when the markup is unchanged.
 *
 * @param {HTMLElement & {shown?: string}} node - Target container node.
 * @param {string} html - Server-rendered HTML fragment (empty string hides).
 * @returns {void}
 */
function set(node, html) {
  node.hidden = !html;
  // Skip reassigning innerHTML when unchanged so user text selection survives.
  if (node.shown !== html) node.innerHTML = node.shown = html;
}

/**
 * Show the empty-state welcome screen whenever the log has no entries.
 *
 * @returns {void}
 */
function showWelcome() {
  $("welcome").hidden = $("log").childElementCount > 0;
}

/**
 * Return the number of in-flight HTTP file uploads for the active chat.
 *
 * @returns {number} Active upload count (0 when idle or no chat is selected).
 */
function uploads() {
  return chat ? uploading.get(chat) ?? 0 : 0;
}

/**
 * Sync the primary composer button between "Send" and "Interrupt" modes.
 *
 * While the agent is working and both prompt text and staged attachments are
 * empty, the button switches to an interrupt stop control; typing text or
 * attaching files switches it back to "Send next", and in-flight uploads keep
 * submission disabled until complete.
 *
 * @returns {void}
 */
function showSend() {
  const status = state.status;
  const typed = $("prompt").value.trim();
  const hasFiles = attached().length > 0;
  const busy = uploads() > 0;
  const stop = Boolean(status?.working) && !typed && !hasFiles;
  $("send").classList.toggle("stop", stop);
  $("send").textContent = stop ? "■" : "↵";
  $("send").title = stop ? "Interrupt (esc)" : status?.working ? "Send next (enter)" : "Send (enter)";
  $("send").setAttribute("aria-label", stop ? "Interrupt" : "Send");
  $("send").disabled = !online || busy || (!stop && !typed && !hasFiles);
  $("attach").disabled = !online || !chat;
}

/**
 * Return staged upload items pending for the active chat.
 *
 * @returns {Array<{id: string, uri: string, mime: string, name: string, size: number, kind: string, inline?: boolean, preview_url: string}>} Pending attachment records.
 */
function attached() {
  return attachments.get(chat) ?? [];
}

/**
 * Format a byte count into a compact label for attachment chips.
 *
 * @param {number} bytes - Payload size in bytes.
 * @returns {string} Human-readable size string (`B`, `KB`, or `MB`).
 */
function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/**
 * Render staged attachments above the composer input field.
 *
 * @returns {void}
 */
function showAttachments() {
  const items = attached();
  const count = uploads();
  const box = $("attachments");
  box.hidden = items.length === 0 && count === 0;
  const nodes = items.map((item) => {
    const chip = el("div", "att-pending");
    if (item.inline && item.preview_url?.startsWith("media/")) {
      const img = document.createElement("img");
      img.className = "att-mini";
      img.src = item.preview_url;
      img.alt = item.name;
      chip.append(img);
    } else {
      chip.append(el("b", "att-tag", item.kind.toUpperCase()));
    }
    chip.append(
      el("span", "att-name", item.name),
      el("span", "att-size muted", formatSize(item.size)),
    );
    const remove = button("att-remove", "×", () => {
      const list = attached().filter((entry) => entry.uri !== item.uri);
      if (list.length) attachments.set(chat, list);
      else attachments.delete(chat);
      showAttachments();
      showSend();
    });
    remove.setAttribute("aria-label", `Remove ${item.name}`);
    chip.append(remove);
    return chip;
  });
  if (count > 0) {
    nodes.push(el("div", "att-pending muted", `Uploading ${count} file${count === 1 ? "" : "s"}…`));
  }
  box.replaceChildren(...nodes);
  showSend();
}

/**
 * Check whether a chat ID is still open in the sidebar chat list.
 *
 * @param {string | null} id - Chat identifier to verify.
 * @returns {boolean} True while the chat remains open.
 */
function alive(id) {
  return Boolean(id) && chats.some((item) => item.id === id);
}

/**
 * Upload one or more selected/dropped/pasted files to the active chat's MediaStore.
 *
 * @param {FileList | File[]} files - Files selected by the user.
 * @returns {Promise<void>}
 */
async function upload(files) {
  const list = [...files];
  const target = chat;
  if (!list.length || !alive(target) || !online) return;
  uploading.set(target, (uploading.get(target) ?? 0) + list.length);
  showAttachments();
  for (const file of list) {
    if (!alive(target)) {
      uploading.delete(target);
      showAttachments();
      break;
    }
    try {
      const form = new FormData();
      // Clipboard blobs often lack a filename; synthesize one from the MIME subtype.
      const subtype = ((file.type || "").split("/")[1]?.split(";")[0] || "").replace(/[^a-z0-9]/gi, "");
      const name = file.name || `pasted.${subtype || "bin"}`;
      form.append("file", file, name);
      const res = await fetch(`upload?chat=${encodeURIComponent(target)}`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      });
      const data = await res.json().catch(() => ({}));
      // Drop late responses if the target chat closed while the upload was in flight.
      if (!alive(target)) break;
      if (!res.ok) {
        toast(data.error || `Upload failed (${res.status})`);
      } else {
        const existing = attachments.get(target) ?? [];
        if (!existing.some((item) => item.uri === data.uri)) {
          attachments.set(target, [...existing, data]);
        }
      }
    } catch (error) {
      if (alive(target)) {
        toast(`Upload failed: ${error?.message || error}`);
      }
    } finally {
      if (!alive(target)) {
        uploading.delete(target);
      } else {
        const left = Math.max(0, (uploading.get(target) ?? 1) - 1);
        if (left > 0) uploading.set(target, left);
        else uploading.delete(target);
      }
      showAttachments();
    }
  }
}

/**
 * Show or dismiss the interactive approval/question card for `pending`.
 *
 * @param {{
 *   id: number,
 *   title: string,
 *   html: string,
 *   question: string,
 *   options: string[]
 * } | null} pending - Active question payload, or `null` to hide.
 * @returns {void}
 */
function showPending(pending) {
  if (!pending) {
    if ($("ask").hidden) return;
    const held = $("ask").contains(document.activeElement);
    $("ask").hidden = true;
    // Restore focus to the composer only if the dismissed card held focus.
    if (held) $("prompt").focus();
    return;
  }
  asked = performance.now();
  $("ask-title").textContent = pending.title;
  $("ask-body").innerHTML = pending.html;
  $("ask-body").hidden = !pending.html;
  dress($("ask-body"));
  $("ask-question").textContent = pending.question;
  $("ask-question").hidden = !pending.question;
  $("ask-options").replaceChildren(
    ...pending.options.map((option, number) => {
      const node = button("", "", () => answer(number));
      node.append(el("span", "", `${number + 1}.`), document.createTextNode(option));
      const row = el("li");
      row.append(node);
      return row;
    }),
  );
  $("ask").hidden = false;
  $("ask-body").scrollTop = 0;
  // Whoever is already typing keeps focus so their next Enter does not submit
  // an unintended option choice.
  if (!$("prompt").value) option(0)?.focus();
}

/**
 * Retrieve the button element for a zero-based pending-question option.
 *
 * @param {number} number - Zero-based option index.
 * @returns {Element | undefined} Option button element, if present.
 */
function option(number) {
  return $("ask-options").children[number]?.firstElementChild;
}

/**
 * Submit an answer (or `null` cancellation) for the active pending question.
 *
 * Enforces a short `GRACE` delay after the prompt appears so rapid keystrokes
 * intended for the composer cannot accidentally confirm an option.
 *
 * @param {number | null} number - Zero-based option index, or `null` to cancel.
 * @returns {void}
 */
function answer(number) {
  if (state.pending && performance.now() - asked > GRACE) {
    send("answer", { id: state.pending.id, index: number });
  }
}

// ============================================================================
// Scroll Tracking, Entry Actions & Clipboard
// ============================================================================

/**
 * Pin the conversation viewport to the bottom and hide the jump-to-latest pill.
 *
 * @returns {void}
 */
function showLatest() {
  following = true;
  $("jump").hidden = true;
  $("scroll").scrollTop = $("scroll").scrollHeight;
}

$("scroll").addEventListener("scroll", () => {
  const { scrollHeight, scrollTop, clientHeight } = $("scroll");
  following = scrollHeight - scrollTop - clientHeight < NEAR;
  $("jump").hidden = following;
});

// Keep pinned to the bottom as streaming updates or images resize content.
const growth = new ResizeObserver(() => following && showLatest());
growth.observe($("content"));
growth.observe($("scroll"));

$("jump").addEventListener("click", showLatest);

$("log").addEventListener("click", clicked);
$("ask").addEventListener("click", clicked);

/**
 * Delegated click handler for expandable outputs and copy buttons inside the
 * log and pending-question body.
 *
 * @param {MouseEvent} event - Click event bubbling up from log/ask containers.
 * @returns {void}
 */
function clicked(event) {
  const node = event.target.closest("button");
  if (node?.matches(".more")) {
    node.previousElementSibling.hidden = false;
    node.remove();
  } else if (node?.matches(".code .copy")) {
    copy(node, node.parentElement.querySelector("code").textContent);
  } else if (node?.matches(".end .copy")) {
    copy(node, replyBefore(node.closest(".entry")));
  }
}

/**
 * Reconstruct the full Markdown reply preceding an `.end` footer entry.
 *
 * Walks backward until the preceding `.user` entry, collecting assistant and
 * continuation (`.entry.more`) text blocks in chronological order.
 *
 * @param {Element} node - Footer `.entry` element containing the copy button.
 * @returns {string} Combined Markdown text for the assistant turn.
 */
function replyBefore(node) {
  const parts = [];
  for (let at = node.previousElementSibling; at && !at.matches(".user"); at = at.previousElementSibling) {
    if (at.matches(".assistant, .entry.more")) parts.unshift(texts.get(Number(at.id.slice(6))).text.trim());
  }
  return parts.join("\n\n");
}

/**
 * Copy text to the system clipboard and temporarily show `"Copied"` feedback.
 *
 * Falls back to a hidden `<textarea>` + `document.execCommand("copy")` when the
 * Clipboard API is unavailable (for instance on non-HTTPS local origins).
 *
 * @param {HTMLElement} node - Button whose label flashes `"Copied"`.
 * @param {string} text - Plain text or Markdown payload to copy.
 * @returns {Promise<void>}
 */
async function copy(node, text) {
  const label = node.dataset.label || node.textContent;
  node.dataset.label = label;
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    // Browsers restrict navigator.clipboard to secure contexts (HTTPS/localhost).
    const area = el("textarea");
    area.value = text;
    document.body.append(area);
    area.select();
    document.execCommand("copy");
    area.remove();
  }
  node.textContent = "Copied";
  clearTimeout(node._copyTimer);
  node._copyTimer = setTimeout(() => (node.textContent = label), 1500);
}

/**
 * Toggle expansion of all collapsible `<details>` and `"more"` output blocks.
 *
 * Opens everything if any block is still collapsed; collapses all `<details>`
 * otherwise.
 *
 * @returns {void}
 */
function foldAll() {
  const parts = [...$("log").querySelectorAll("details")];
  const open = parts.some((part) => !part.open) || $("log").querySelector("button.more");
  for (const part of parts) part.open = Boolean(open);
  for (const node of $("log").querySelectorAll("button.more")) node.click();
}

// ============================================================================
// Composer, Autocomplete Menu & Prompt Recall
// ============================================================================

/**
 * Programmatically set the prompt field value, move the caret to the end, and
 * recompute textarea sizing and suggestions.
 *
 * @param {string} text - New prompt text.
 * @returns {void}
 */
function setPrompt(text) {
  $("prompt").value = text;
  $("prompt").setSelectionRange(text.length, text.length);
  fit();
}

/**
 * Resize the composer textarea to fit its content, toggle shell-mode styling
 * when prefixed with `!`, and refresh send-button and autocomplete state.
 *
 * @returns {void}
 */
function fit() {
  const field = $("prompt");
  field.style.height = "auto";
  field.style.height = `${field.scrollHeight}px`;
  const shell = field.value.startsWith("!");
  $("composer").classList.toggle("shell", shell);
  $("mark").textContent = shell ? "!" : "❯";
  showSend();
  suggest();
}

/**
 * Return the substring of the prompt preceding the current selection start.
 *
 * @returns {string} Text before the cursor.
 */
function beforeCursor() {
  return $("prompt").value.slice(0, $("prompt").selectionStart);
}

/**
 * Extract the active `@path` token immediately before the cursor, if any.
 *
 * @returns {string | undefined} Path fragment after `@`, or `undefined`.
 */
function pathWord() {
  return /(?:^|\s)@(\S*)$/.exec(beforeCursor())?.[1];
}

/**
 * Update the popup suggestion menu based on the current prompt text (`?`
 * shortcuts, `/command` completions, or `@path` lookups).
 *
 * @returns {void}
 */
function suggest() {
  const text = $("prompt").value;
  if (text === "?") {
    showMenu(shortcuts.map(([label, about]) => ({ label, text: about })));
  } else if (/^\/\S*$/.test(text)) {
    const found = commands.filter((command) => command.name.startsWith(text.slice(1)));
    showMenu(
      found.map(({ name, usage, description }) => ({
        label: `/${name} ${usage}`.trim(),
        text: description,
        value: `/${name}`,
      })),
    );
  } else {
    showMenu([]);
    const word = pathWord();
    if (word !== undefined) send("paths", { word });
  }
}

/**
 * Render the autocomplete/shortcut popup menu from the given row definitions.
 *
 * Rows with a `value` become selectable `<button role="option">` items; rows
 * without `value` (such as `?` keyboard shortcut reference rows) render as
 * informational static `.row` elements.
 *
 * @param {Array<{label: string, text: string, value?: string}>} rows - Menu rows.
 * @returns {void}
 */
function showMenu(rows) {
  menu = rows;
  index = 0;
  $("menu").hidden = !menu.length;
  $("menu").replaceChildren(
    ...menu.map((item) => {
      const node = item.value ? button("", "", () => choose(item)) : el("div", "row");
      if (item.value) node.setAttribute("role", "option");
      if (item.value) node.tabIndex = -1;
      node.append(el("b", "", item.label), el("span", "", item.text));
      return node;
    }),
  );
  select(0);
}

/**
 * Move the active selection highlight in the popup menu (wrapping modulo length).
 *
 * @param {number} number - Target row index (may be negative or past end).
 * @returns {void}
 */
function select(number) {
  index = (number + menu.length) % menu.length || 0;
  [...$("menu").children].forEach((node, at) => {
    if (menu[at].value) node.setAttribute("aria-selected", String(at === index));
  });
  $("menu").children[index]?.scrollIntoView({ block: "nearest" });
}

/**
 * Insert the chosen menu item into the prompt, replacing either the active `@`
 * token or the entire slash-command draft.
 *
 * @param {{label: string, text: string, value: string}} item - Selected menu entry.
 * @returns {void}
 */
function choose(item) {
  const field = $("prompt");
  if (item.value.startsWith("@")) {
    const before = beforeCursor();
    const start = before.lastIndexOf("@");
    // Keep directories open for continued path completion; append space for files.
    const text = item.value + (item.value.endsWith("/") ? "" : " ");
    field.setRangeText(text, start, before.length, "end");
    fit();
  } else {
    setPrompt(item.value + (item.label === item.value ? "" : " "));
  }
  field.focus();
}

/**
 * Check whether the word at the cursor already matches a completed file path.
 *
 * @returns {boolean} True when the selected menu value is a non-directory path
 *   identical to the current token before the cursor.
 */
function complete() {
  const word = beforeCursor().split(/\s/).pop();
  return word === menu[index].value && !word.endsWith("/");
}

/**
 * Handle prompt submission, slash-command/path completion on Enter, or trailing
 * backslash line continuation (`\` + Enter).
 *
 * @returns {void}
 */
function submit() {
  const field = $("prompt");
  const chosen = menu[index]?.value;
  if (chosen?.startsWith("/")) {
    field.value = chosen;
  } else if (chosen && !complete()) {
    choose(menu[index]);
    return;
  } else if (beforeCursor().endsWith("\\")) {
    field.setRangeText("\n", field.selectionStart - 1, field.selectionStart, "end");
    fit();
    return;
  }
  const text = field.value.trim();
  const files = attached();
  if (uploads() > 0) return;
  if ((!text && !files.length) || text === "?") return;
  // Preserve the user's draft if offline so nothing is lost on send failure.
  const payload = files.length
    ? { text, attachments: files.map((item) => item.uri) }
    : { text };
  if (!send("submit", payload)) return;
  attachments.delete(chat);
  showAttachments();
  recalled = null;
  setPrompt("");
  showLatest();
}

/**
 * Step backward (`-1`) or forward (`+1`) through earlier user prompts in the
 * current chat.
 *
 * @param {number} step - Direction delta (`-1` older, `+1` newer).
 * @returns {void}
 */
function recall(step) {
  const prompts = [...texts.values()]
    .filter((entry) => entry.kind === "user" && entry.text)
    .map((entry) => entry.text);
  const at = (recalled ?? prompts.length) + step;
  if (at < 0 || at > prompts.length) return;
  recalled = at === prompts.length ? null : at;
  setPrompt(prompts[at] ?? "");
  showMenu([]);
}

/**
 * Context-sensitive Escape handler: close menu -> cancel pending question ->
 * interrupt running turn -> clear prompt.
 *
 * @returns {void}
 */
function escapeKey() {
  if (menu.length) showMenu([]);
  else if (state.pending) answer(null);
  else if (state.status?.working) send("interrupt");
  else setPrompt("");
}

/**
 * Advance the permission mode cyclically (`ask` -> `edits` -> `auto`).
 *
 * @returns {void}
 */
function cycle() {
  const at = MODES.indexOf(state.status?.mode);
  send("mode", { mode: MODES[(at + 1) % MODES.length] });
}

// ============================================================================
// Event Listeners & Initialization
// ============================================================================

$("prompt").addEventListener("input", () => {
  recalled = null;
  fit();
});

$("prompt").addEventListener("keydown", (event) => {
  // Ignore IME composition keystrokes (keyCode 229 is standard across browsers).
  if (event.isComposing || event.keyCode === 229) return;
  const choosing = menu.length > 0 && Boolean(menu[0].value);
  const field = $("prompt");
  const act = {
    Enter: () => {
      if (event.shiftKey) return false;
      if (!event.altKey) return submit();
      field.setRangeText("\n", field.selectionStart, field.selectionEnd, "end");
      fit();
    },
    j: () => {
      if (!event.ctrlKey) return false;
      field.setRangeText("\n", field.selectionStart, field.selectionEnd, "end");
      fit();
    },
    Tab: () => {
      if (event.shiftKey) return cycle();
      if (!choosing) return false;
      choose(menu[index]);
    },
    ArrowUp: () => {
      if (choosing) return select(index - 1);
      if (field.value && recalled === null) return false;
      recall(-1);
    },
    ArrowDown: () => {
      if (choosing) return select(index + 1);
      if (recalled === null) return false;
      recall(1);
    },
  }[event.key];
  if (act && act() !== false) event.preventDefault();
});

$("composer").addEventListener("submit", (event) => {
  event.preventDefault();
  if ($("send").classList.contains("stop")) send("interrupt");
  else submit();
});

// File picker button delegates to the hidden <input type="file"> element.
$("attach").addEventListener("click", () => $("file-input").click());

$("file-input").addEventListener("change", (event) => {
  if (event.target.files?.length) upload(event.target.files);
  // Reset value so re-selecting the same file still fires `change`.
  event.target.value = "";
});

/**
 * Extract pasted `File` objects from a clipboard payload across browsers.
 *
 * Prefers `clipboard.files` when populated and falls back to `clipboard.items`
 * for browsers that expose pasted screenshots only as DataTransferItem entries.
 *
 * @param {DataTransfer | null} clipboard - Clipboard payload from a `paste` event.
 * @returns {File[]} Extracted file objects (possibly empty).
 */
function pasted(clipboard) {
  const direct = [...(clipboard?.files ?? [])];
  if (direct.length) return direct;
  return [...(clipboard?.items ?? [])]
    .filter((item) => item.kind === "file")
    .map((item) => item.getAsFile())
    .filter(Boolean);
}

document.addEventListener("paste", (event) => {
  if (!$("gate").hidden || !online) return;
  const files = pasted(event.clipboardData);
  if (!files.length) return;
  // Preserve default text paste when both text and image representations exist.
  if (!event.clipboardData?.getData("text")) event.preventDefault();
  upload(files);
});

// Track nested dragenter/dragleave depth across child nodes so the drop highlight
// does not flicker when dragging files over elements inside #composer.
let drag = 0;
$("composer").addEventListener("dragenter", (event) => {
  if (!event.dataTransfer?.types?.includes("Files")) return;
  event.preventDefault();
  drag += 1;
  $("composer").classList.add("drag-over");
});

$("composer").addEventListener("dragover", (event) => {
  if (!event.dataTransfer?.types?.includes("Files")) return;
  event.preventDefault();
});

$("composer").addEventListener("dragleave", () => {
  drag = Math.max(0, drag - 1);
  if (drag === 0) $("composer").classList.remove("drag-over");
});

$("composer").addEventListener("drop", (event) => {
  drag = 0;
  $("composer").classList.remove("drag-over");
  if (!event.dataTransfer?.types?.includes("Files")) return;
  event.preventDefault();
  if (event.dataTransfer.files.length) upload(event.dataTransfer.files);
});

$("ask").addEventListener("keydown", (event) => {
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  const nodes = [...$("ask-options").querySelectorAll("button")];
  if (!nodes.length) return;
  const number = /^[1-9]$/.test(event.key) ? Number(event.key) - 1 : -1;
  const at = nodes.indexOf(document.activeElement);
  if (event.key === "ArrowUp" || event.key === "ArrowDown") {
    if ($("ask-body").contains(event.target)) return;
    const step = event.key === "ArrowUp" ? -1 : 1;
    const next = at < 0 ? (step > 0 ? 0 : nodes.length - 1) : (at + step + nodes.length) % nodes.length;
    nodes[next].focus();
  } else if (number >= 0 && number < nodes.length) {
    answer(number);
  } else {
    return;
  }
  event.preventDefault();
});

document.addEventListener("keydown", (event) => {
  if (event.isComposing || !$("gate").hidden) return;
  if (event.key === "Escape") {
    event.preventDefault();
    escapeKey();
  } else if (event.key === "o" && event.ctrlKey) {
    event.preventDefault();
    foldAll();
  }
});

$("modes").addEventListener("click", (event) => {
  const mode = event.target.dataset.mode;
  if (mode) send("mode", { mode });
});

$("hints").addEventListener("click", (event) => {
  const start = event.target.dataset.start;
  if (!start) return;
  setPrompt(start);
  $("prompt").focus();
});

$("new").addEventListener("click", () => send("new"));
$("open-side").addEventListener("click", () => document.body.classList.add("side"));
$("veil").addEventListener("click", () => document.body.classList.remove("side"));

$("theme").addEventListener("click", () => {
  const root = document.documentElement;
  const dark = root.dataset.theme
    ? root.dataset.theme === "dark"
    : matchMedia("(prefers-color-scheme: dark)").matches;
  root.dataset.theme = dark ? "light" : "dark";
  keep("agert.theme", root.dataset.theme);
});

$("unlock").addEventListener("submit", (event) => {
  event.preventDefault();
  const raw = $("link").value.trim();
  const hash = raw.includes("#") ? raw.slice(raw.indexOf("#") + 1) : raw;
  const parsed = new URLSearchParams(hash);
  token = parsed.get("token") ?? raw;
  if (parsed.has("chat")) chat = parsed.get("chat") || chat;
  keep("agert.token", token);
  const old = socket;
  connect();
  old?.close();
});

window.addEventListener("hashchange", () => {
  if (!location.hash.includes("token=")) return;
  readLink();
  const old = socket;
  connect();
  old?.close();
});

// Apply persisted theme preference, parse `#token`/`#chat`, and open WebSocket.
const theme = kept("agert.theme");
if (theme) document.documentElement.dataset.theme = theme;
readLink();
connect();
