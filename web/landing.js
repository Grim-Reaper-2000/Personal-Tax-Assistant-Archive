const scene = document.querySelector(".scene");
const enterButton = document.querySelector("#enter-experience");
const video = document.querySelector("#scene-video");
const soundToggle = document.querySelector("#sound-toggle");
const soundState = document.querySelector("#sound-state");
const interactionHint = document.querySelector("#enter-hint");
const commanderOnboarding = document.querySelector("#commander-onboarding");
const commanderNameForm = document.querySelector("#commander-name-form");
const commanderNameInput = document.querySelector("#commander-name");
const commanderStatus = document.querySelector("#commander-status");
const commanderWelcome = document.querySelector("#commander-welcome");
const landingWorkspaceChooser = document.querySelector("#landing-workspace-chooser");
const landingWorkspaceHeading = document.querySelector("#landing-workspace-heading");
const landingWorkspaceList = document.querySelector("#landing-workspace-list");
const landingWorkspaceStatus = document.querySelector("#landing-workspace-status");
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
let isEntering = false;
let session = null;
let website = null;
let workspaceIndex = null;
let audioContext = null;
let oceanMaster = null;
let soundEnabled = true;
let oceanNodes = [];

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>'"]/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    "'": "&#39;",
    '"': "&quot;",
  }[character]));
}

function createBrownNoiseBuffer(context, seconds = 14) {
  const frameCount = context.sampleRate * seconds;
  const buffer = context.createBuffer(2, frameCount, context.sampleRate);

  for (let channel = 0; channel < buffer.numberOfChannels; channel += 1) {
    const data = buffer.getChannelData(channel);
    let lastSample = 0;
    for (let index = 0; index < frameCount; index += 1) {
      const white = Math.random() * 2 - 1;
      lastSample = (lastSample + 0.022 * white) / 1.018;
      data[index] = lastSample * 2.9;
    }
  }
  return buffer;
}

function addModulatedOceanLayer({ buffer, filterType, frequency, gain, lfoRate, lfoDepth, pan = 0 }) {
  const source = audioContext.createBufferSource();
  const filter = audioContext.createBiquadFilter();
  const layerGain = audioContext.createGain();
  const panner = audioContext.createStereoPanner();
  const lfo = audioContext.createOscillator();
  const lfoGain = audioContext.createGain();

  source.buffer = buffer;
  source.loop = true;
  filter.type = filterType;
  filter.frequency.value = frequency;
  filter.Q.value = 0.55;
  layerGain.gain.value = gain;
  panner.pan.value = pan;
  lfo.type = "sine";
  lfo.frequency.value = lfoRate;
  lfoGain.gain.value = lfoDepth;

  source.connect(filter).connect(layerGain).connect(panner).connect(oceanMaster);
  lfo.connect(lfoGain).connect(layerGain.gain);
  source.start();
  lfo.start();
  oceanNodes.push(source, lfo);
}

function buildOceanSound() {
  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  if (!AudioContextClass) throw new Error("Web Audio is not supported in this browser.");

  audioContext = new AudioContextClass();
  oceanMaster = audioContext.createGain();
  const compressor = audioContext.createDynamicsCompressor();
  const noiseBuffer = createBrownNoiseBuffer(audioContext);

  oceanMaster.gain.value = 0;
  compressor.threshold.value = -24;
  compressor.knee.value = 18;
  compressor.ratio.value = 3;
  compressor.attack.value = 0.08;
  compressor.release.value = 0.8;
  oceanMaster.connect(compressor).connect(audioContext.destination);

  addModulatedOceanLayer({ buffer: noiseBuffer, filterType: "lowpass", frequency: 520, gain: 0.24, lfoRate: 0.075, lfoDepth: 0.1, pan: -0.12 });
  addModulatedOceanLayer({ buffer: noiseBuffer, filterType: "bandpass", frequency: 920, gain: 0.07, lfoRate: 0.13, lfoDepth: 0.055, pan: 0.2 });
  addModulatedOceanLayer({ buffer: noiseBuffer, filterType: "highpass", frequency: 1450, gain: 0.018, lfoRate: 0.21, lfoDepth: 0.014, pan: -0.28 });
}

function updateSoundControl() {
  soundToggle.classList.toggle("is-playing", soundEnabled);
  soundToggle.setAttribute("aria-pressed", String(soundEnabled));
  soundToggle.setAttribute("aria-label", soundEnabled ? "Pause gentle sea sound" : "Play gentle sea sound");
  soundState.textContent = soundEnabled ? "on" : "off";
}

function rampOceanTo(level, duration) {
  if (!audioContext || !oceanMaster) return;
  const now = audioContext.currentTime;
  oceanMaster.gain.cancelScheduledValues(now);
  oceanMaster.gain.setValueAtTime(oceanMaster.gain.value, now);
  oceanMaster.gain.linearRampToValueAtTime(level, now + duration);
}

function markSoundUnavailable() {
  soundEnabled = false;
  soundToggle.disabled = true;
  soundToggle.classList.remove("is-playing");
  soundToggle.setAttribute("aria-pressed", "false");
  soundToggle.setAttribute("aria-label", "Sea sound unavailable");
  soundState.textContent = "unavailable";
}

async function startOceanSound() {
  if (!soundEnabled) return;
  if (!audioContext) buildOceanSound();
  if (audioContext.state === "suspended") await audioContext.resume();
  rampOceanTo(0.14, 1.2);
}

async function unlockOceanSound(event) {
  if (!soundEnabled || event?.target?.closest?.("#sound-toggle")) return;
  try {
    await startOceanSound();
  } catch {
    markSoundUnavailable();
  }
}

async function toggleOceanSound() {
  if (soundEnabled) {
    soundEnabled = false;
    rampOceanTo(0, 0.55);
    updateSoundControl();
    return;
  }

  soundEnabled = true;
  updateSoundControl();
  try {
    await startOceanSound();
  } catch {
    markSoundUnavailable();
  }
}

function fadeOceanOut() {
  rampOceanTo(0, 0.65);
}

async function jsonFetch(url, options = {}) {
  const response = await fetch(url, {
    credentials: "same-origin",
    cache: "no-store",
    ...options,
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const error = new Error(data?.error?.code || `http_${response.status}`);
    error.code = data?.error?.code || `http_${response.status}`;
    error.status = response.status;
    throw error;
  }
  return data;
}

async function loadAuthenticatedCommander() {
  session = await jsonFetch("/api/session/bootstrap");
  [website, workspaceIndex] = await Promise.all([
    jsonFetch("/api/website"),
    jsonFetch("/api/workspaces"),
  ]);
  return website?.profile?.commanderName || null;
}

async function saveCommanderName(name) {
  if (!session) await loadAuthenticatedCommander();
  const result = await jsonFetch("/api/settings/profile.update", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": session.csrfToken,
      "X-Agent-Josh-Contract-Version": String(session.contractVersion),
    },
    body: JSON.stringify({ commander_name: name }),
  });
  website = await jsonFetch("/api/website");
  if (website?.profile?.commanderName !== result.commander_name) {
    throw new Error("commander_profile_not_confirmed");
  }
  return result.commander_name;
}

function setPointerPosition(event) {
  if (reduceMotion.matches || event.pointerType === "touch") return;
  const x = (event.clientX / window.innerWidth - 0.5) * 2;
  const y = (event.clientY / window.innerHeight - 0.5) * 2;
  scene.style.setProperty("--pointer-x", x.toFixed(3));
  scene.style.setProperty("--pointer-y", y.toFixed(3));
}

async function loadOptionalVideo() {
  const source = video.dataset.videoSrc;
  if (!source || reduceMotion.matches) return;

  try {
    const response = await fetch(source, { method: "HEAD", cache: "no-store" });
    if (!response.ok) return;
    video.src = source;
    await video.play();
    document.body.classList.add("has-video");
  } catch {
    document.body.classList.remove("has-video");
  }
}

function revealCommanderForm(message = "") {
  commanderOnboarding.setAttribute("aria-hidden", "false");
  commanderStatus.textContent = message;
  document.body.classList.add("is-name-ready");
  commanderNameInput.focus();
}

function showCommanderWelcome(name, destination, formWasVisible = true) {
  commanderNameForm.setAttribute("aria-hidden", "true");
  commanderNameForm.inert = true;
  const firstRun = destination.startsWith("/app/onboarding");
  commanderWelcome.textContent = firstRun
    ? `Welcome, Commander ${name}.`
    : `Welcome back, Commander ${name}.`;
  document.body.classList.add("has-agent-name");

  const formExitDelay = formWasVisible && !reduceMotion.matches ? 550 : 20;
  window.setTimeout(() => {
    document.body.classList.add("is-welcome-ready");
    const welcomeRevealAndHoldDelay = reduceMotion.matches ? 2000 : 2850;
    window.setTimeout(() => {
      fadeOceanOut();
      document.body.classList.add("is-text-fading");
      const sceneDelay = reduceMotion.matches ? 80 : 650;
      window.setTimeout(() => {
        document.body.classList.add("is-scene-fading");
        const exitDelay = reduceMotion.matches ? 80 : 900;
        window.setTimeout(() => window.location.assign(destination), exitDelay);
      }, sceneDelay);
    }, welcomeRevealAndHoldDelay);
  }, formExitDelay);
}

function revealWorkspaceChooser(name) {
  const workspaces = workspaceIndex?.workspaces || [];
  commanderOnboarding.setAttribute("aria-hidden", "false");
  commanderNameForm.setAttribute("aria-hidden", "true");
  commanderNameForm.inert = true;
  commanderNameForm.hidden = true;
  commanderWelcome.textContent = "";
  landingWorkspaceHeading.textContent = `Welcome back, Commander ${name}.`;
  landingWorkspaceList.innerHTML = workspaces.map((workspace) => `<button class="landing-workspace-option" type="button" data-landing-workspace="${escapeHtml(workspace.workspaceId)}"><strong>${escapeHtml(workspace.displayName)}</strong><span>${workspace.active ? "Current workspace" : "Configured workspace"}</span></button>`).join("");
  landingWorkspaceStatus.textContent = workspaces.length ? "" : "No configured workspace is available. Continue to setup to create one.";
  if (!workspaces.length) {
    landingWorkspaceList.innerHTML = '<a class="landing-workspace-option" href="/app/onboarding"><strong>Continue to setup</strong><span>Create your first workspace</span></a>';
  }
  landingWorkspaceChooser.hidden = false;
  document.body.classList.add("is-name-ready", "has-workspace-choices");
}

async function selectLandingWorkspace(event) {
  const button = event.target.closest("[data-landing-workspace]");
  if (!button) return;
  landingWorkspaceList.querySelectorAll("button").forEach((item) => { item.disabled = true; });
  landingWorkspaceStatus.textContent = "Opening this workspace…";
  try {
    await jsonFetch("/api/workspaces/select", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": session.csrfToken,
        "X-Agent-Josh-Contract-Version": String(session.contractVersion),
      },
      body: JSON.stringify({ workspaceId: button.dataset.landingWorkspace }),
    });
    landingWorkspaceChooser.hidden = true;
    document.body.classList.remove("has-workspace-choices");
    showCommanderWelcome(website.profile.commanderName, "/app/my-work", false);
  } catch (error) {
    landingWorkspaceList.querySelectorAll("button").forEach((item) => { item.disabled = false; });
    landingWorkspaceStatus.textContent = `That workspace could not be opened (${error.code || "request_failed"}).`;
  }
}

function cleanCommanderName(value) {
  return value.trim().replace(/\s+/g, " ").slice(0, 80);
}

async function confirmCommanderName(event) {
  event.preventDefault();
  const name = cleanCommanderName(commanderNameInput.value);
  if (!name) {
    commanderNameInput.setCustomValidity("Enter your commander name.");
    commanderNameInput.reportValidity();
    return;
  }

  commanderNameInput.setCustomValidity("");
  const submit = commanderNameForm.querySelector("button[type='submit']");
  submit.disabled = true;
  commanderStatus.textContent = "Saving to your authenticated Agent Josh profile.";
  try {
    const confirmedName = await saveCommanderName(name);
    commanderStatus.textContent = "";
    showCommanderWelcome(confirmedName, "/app/onboarding?first_run=1");
  } catch (error) {
    submit.disabled = false;
    commanderStatus.textContent = error?.status === 401
      ? "Sign in to continue. Your commander name has not been saved."
      : "The secure profile could not be updated. Nothing has been saved in this browser.";
  }
}

function enterAgentJosh() {
  if (isEntering) return;
  isEntering = true;
  document.body.classList.add("is-naming");
  enterButton.disabled = true;
  enterButton.setAttribute("aria-hidden", "true");
  interactionHint.setAttribute("aria-hidden", "true");

  const delay = reduceMotion.matches ? 20 : 620;
  window.setTimeout(async () => {
    try {
      const existingName = await loadAuthenticatedCommander();
      if (existingName) {
        revealWorkspaceChooser(existingName);
        return;
      }
      revealCommanderForm();
    } catch (error) {
      revealCommanderForm(error?.status === 401 ? "Sign in is required when you continue." : "Your secure profile will be checked when you continue.");
    }
  }, delay);
}

window.addEventListener("pointermove", setPointerPosition, { passive: true });
window.addEventListener("pointerdown", unlockOceanSound, { capture: true, passive: true });
window.addEventListener("keydown", unlockOceanSound, { capture: true });
enterButton.addEventListener("click", enterAgentJosh);
commanderNameInput.addEventListener("input", () => commanderNameInput.setCustomValidity(""));
commanderNameForm.addEventListener("submit", confirmCommanderName);
landingWorkspaceList.addEventListener("click", selectLandingWorkspace);
soundToggle.addEventListener("click", toggleOceanSound);
video.addEventListener("playing", () => document.body.classList.add("has-video"));
video.addEventListener("error", () => document.body.classList.remove("has-video"));

document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    video.pause();
    if (audioContext?.state === "running") audioContext.suspend().catch(() => {});
  } else {
    if (video.src && !reduceMotion.matches) video.play().catch(() => {});
    if (soundEnabled && audioContext?.state === "suspended") audioContext.resume().catch(() => {});
  }
});

updateSoundControl();
startOceanSound().catch(() => {
  // Autoplay policies may defer sound until the first pointer or keyboard gesture.
});
loadOptionalVideo();
