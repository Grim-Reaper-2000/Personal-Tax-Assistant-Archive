const page = document.body;
const conversation = document.querySelector("#conversation");
const messageList = document.querySelector("#message-list");
const welcome = document.querySelector("#welcome");
const composer = document.querySelector("#composer");
const input = document.querySelector("#message-input");
const sendButton = document.querySelector("#send-button");
const newChatButton = document.querySelector("#new-chat");
const serviceStatus = document.querySelector("#service-status");
const contextStatus = document.querySelector("#context-status");
const contextProvider = document.querySelector("#context-provider");
const contextPanel = document.querySelector("#context-panel");
const contextClose = document.querySelector("#context-close");
const contextChip = document.querySelector(".context-chip");
const focusContext = document.querySelector("#focus-context");
const sidebar = document.querySelector("#sidebar");
const sidebarScrim = document.querySelector("#sidebar-scrim");
const mobileMenu = document.querySelector("#mobile-menu");
const settingsDialog = document.querySelector("#settings-dialog");
const settingsForm = document.querySelector("#settings-form");
const backendUrlInput = document.querySelector("#backend-url");
const openSettingsButton = document.querySelector("#open-settings");
const agentIdentity = document.querySelector("#agent-identity");

const queryApi = new URLSearchParams(window.location.search).get("api");
let backendUrl = queryApi || localStorage.getItem("agent-josh-backend-url") || "http://localhost:8000";
const storedAgentName = localStorage.getItem("agent-josh-agent-name") || "Guest";
const agentName = storedAgentName.trim().replace(/\s+/g, " ").slice(0, 40) || "Guest";
const userAgentLabel = `Agent ${agentName}`;
const userAgentInitials = agentName
  .split(" ")
  .slice(0, 2)
  .map((part) => part.charAt(0))
  .join("")
  .toUpperCase();
let conversationHistory = [];
let activeAssistantMessage = null;
let typingMessage = null;

function resizeInput() {
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 144)}px`;
}

function scrollToLatest() {
  conversation.scrollTop = conversation.scrollHeight;
}

function escapeHtml(value) {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function renderText(value) {
  const safe = escapeHtml(value);
  const lines = safe.split("\n");
  const html = [];
  let inList = false;

  for (const rawLine of lines) {
    const line = rawLine.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");
    const listMatch = line.match(/^\s*[-•]\s+(.+)/);
    if (listMatch) {
      if (!inList) {
        html.push("<ul>");
        inList = true;
      }
      html.push(`<li>${listMatch[1]}</li>`);
      continue;
    }
    if (inList) {
      html.push("</ul>");
      inList = false;
    }
    if (line.trim()) html.push(`<p>${line}</p>`);
  }

  if (inList) html.push("</ul>");
  return html.join("");
}

function createMessage(role, text = "") {
  page.classList.add("has-messages");
  const article = document.createElement("article");
  article.className = `message ${role}`;
  article.dataset.role = role;

  const avatar = document.createElement("div");
  avatar.className = "message-avatar";
  avatar.setAttribute("aria-hidden", "true");
  avatar.textContent = role === "assistant" ? "AJ" : userAgentInitials;

  const body = document.createElement("div");
  body.className = "message-body";
  const meta = document.createElement("div");
  meta.className = "message-meta";
  meta.textContent = role === "assistant" ? "Agent Josh" : userAgentLabel;
  const content = document.createElement("div");
  content.className = "message-content";
  content.innerHTML = renderText(text);
  body.append(meta, content);

  article.append(avatar, body);
  messageList.append(article);
  scrollToLatest();
  return { article, body, content, text };
}

function showTyping() {
  typingMessage = createMessage("assistant");
  typingMessage.content.innerHTML = '<span class="typing" aria-label="Agent Josh is thinking"><i></i><i></i><i></i></span>';
}

function removeTyping() {
  typingMessage?.article.remove();
  typingMessage = null;
}

function appendToolEvent(name) {
  if (!activeAssistantMessage) activeAssistantMessage = createMessage("assistant");
  const event = document.createElement("div");
  event.className = "tool-event";
  event.textContent = `Checking ${String(name || "connected information").replaceAll("_", " ")}`;
  activeAssistantMessage.body.insertBefore(event, activeAssistantMessage.content);
  scrollToLatest();
}

function setConnectionState(online, provider = "") {
  serviceStatus.classList.toggle("is-online", online);
  serviceStatus.classList.toggle("is-offline", !online);
  serviceStatus.querySelector("strong").textContent = online ? "Service connected" : "Service unavailable";
  serviceStatus.querySelector("small").textContent = online ? (provider || "Agent Josh core") : "Check connection settings";

  const contextLight = contextPanel.querySelector(".connection-row .status-light");
  contextLight.classList.toggle("is-online", online);
  contextLight.classList.toggle("is-offline", !online);
  contextStatus.textContent = online ? "Connected" : "Not connected";
  contextProvider.textContent = online
    ? `Using the shared Agent Josh service${provider ? ` via ${provider}` : ""}.`
    : "The web experience is ready, but the Agent Josh service could not be reached.";
}

async function checkConnection() {
  try {
    const response = await fetch(`${backendUrl}/health`, { signal: AbortSignal.timeout(3500) });
    if (!response.ok) throw new Error("Service unavailable");
    const data = await response.json();
    setConnectionState(data.status === "ok", data.backend || "");
  } catch {
    setConnectionState(false);
  }
}

function parseSseChunk(buffer, onEvent) {
  const chunks = buffer.split("\n\n");
  const remainder = chunks.pop() || "";
  for (const chunk of chunks) {
    for (const line of chunk.split("\n")) {
      if (!line.startsWith("data: ")) continue;
      const raw = line.slice(6).trim();
      if (!raw || raw === "[DONE]") continue;
      try {
        onEvent(JSON.parse(raw));
      } catch {
        // Ignore malformed partial events; the stream can continue safely.
      }
    }
  }
  return remainder;
}

async function sendMessage(text) {
  const message = text.trim();
  if (!message || sendButton.disabled) return;

  createMessage("user", message);
  conversationHistory.push({ role: "user", content: message });
  input.value = "";
  resizeInput();
  sendButton.disabled = true;
  showTyping();

  try {
    const response = await fetch(`${backendUrl}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message,
        history: conversationHistory.slice(-20),
        page_context: { platform: "web", summary: "Responsive Agent Josh web workspace" },
        source: "chat",
      }),
    });

    if (!response.ok || !response.body) {
      throw new Error((await response.text()) || `Service returned ${response.status}`);
    }

    removeTyping();
    activeAssistantMessage = null;
    let assistantText = "";
    let buffer = "";
    const reader = response.body.getReader();
    const decoder = new TextDecoder();

    const handleEvent = (event) => {
      if (event.type === "tool_call") {
        appendToolEvent(event.name);
        return;
      }
      if (event.type === "error") {
        throw new Error(event.message || "Agent Josh could not complete the request.");
      }
      if (event.type !== "text") return;
      if (!activeAssistantMessage) activeAssistantMessage = createMessage("assistant");
      assistantText += event.content || "";
      activeAssistantMessage.text = assistantText;
      activeAssistantMessage.content.innerHTML = renderText(assistantText);
      scrollToLatest();
    };

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      buffer = parseSseChunk(buffer, handleEvent);
    }
    if (buffer.trim()) parseSseChunk(`${buffer}\n\n`, handleEvent);

    if (assistantText) conversationHistory.push({ role: "assistant", content: assistantText });
  } catch (error) {
    removeTyping();
    if (!activeAssistantMessage || activeAssistantMessage.text) activeAssistantMessage = createMessage("assistant");
    activeAssistantMessage.content.innerHTML = renderText(
      `I could not reach the Agent Josh service. ${error.message}\n\nCheck the service address in Connection settings and try again.`
    );
    setConnectionState(false);
  } finally {
    sendButton.disabled = false;
    activeAssistantMessage = null;
    input.focus();
    scrollToLatest();
  }
}

function resetConversation() {
  conversationHistory = [];
  messageList.replaceChildren();
  page.classList.remove("has-messages");
  input.value = "";
  resizeInput();
  closeSidebar();
  input.focus();
}

function openSidebar() {
  sidebar.classList.add("is-open");
  sidebarScrim.classList.add("is-open");
  mobileMenu.setAttribute("aria-expanded", "true");
  mobileMenu.setAttribute("aria-label", "Close navigation");
}

function closeSidebar() {
  sidebar.classList.remove("is-open");
  sidebarScrim.classList.remove("is-open");
  mobileMenu.setAttribute("aria-expanded", "false");
  mobileMenu.setAttribute("aria-label", "Open navigation");
}

function openContext() {
  contextPanel.classList.add("is-open");
  contextChip.setAttribute("aria-expanded", "true");
  contextClose.focus();
}

function closeContext() {
  contextPanel.classList.remove("is-open");
  contextChip.setAttribute("aria-expanded", "false");
}

composer.addEventListener("submit", (event) => {
  event.preventDefault();
  sendMessage(input.value);
});

input.addEventListener("input", resizeInput);
input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    composer.requestSubmit();
  }
});

document.querySelectorAll("[data-prompt]").forEach((button) => {
  button.addEventListener("click", () => sendMessage(button.dataset.prompt || ""));
});

newChatButton.addEventListener("click", resetConversation);
mobileMenu.addEventListener("click", () => sidebar.classList.contains("is-open") ? closeSidebar() : openSidebar());
sidebarScrim.addEventListener("click", closeSidebar);
contextChip.addEventListener("click", openContext);
focusContext.addEventListener("click", () => { closeSidebar(); openContext(); });
contextClose.addEventListener("click", closeContext);

openSettingsButton.addEventListener("click", () => {
  closeSidebar();
  backendUrlInput.value = backendUrl;
  settingsDialog.showModal();
});

settingsForm.addEventListener("submit", (event) => {
  const submitter = event.submitter;
  if (submitter?.value === "cancel") return;
  event.preventDefault();
  backendUrl = backendUrlInput.value.trim().replace(/\/$/, "");
  localStorage.setItem("agent-josh-backend-url", backendUrl);
  settingsDialog.close();
  checkConnection();
});

document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  closeSidebar();
  closeContext();
});

resizeInput();
agentIdentity.textContent = `${userAgentLabel} · Your work, brought into focus`;
checkConnection();
window.requestAnimationFrame(() => {
  window.requestAnimationFrame(() => page.classList.remove("is-arriving"));
});
