const scene = document.querySelector(".scene");
const enterButton = document.querySelector("#enter-experience");
const video = document.querySelector("#scene-video");
const soundToggle = document.querySelector("#sound-toggle");
const soundState = document.querySelector("#sound-state");
const interactionHint = document.querySelector("#enter-hint");
const onboarding = document.querySelector("#commander-onboarding");
const commanderNameForm = document.querySelector("#commander-name-form");
const commanderNameInput = document.querySelector("#commander-name");
const commanderWelcome = document.querySelector("#commander-welcome");
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
let isEntering = false;
let audioContext = null;
let oceanMaster = null;
let soundEnabled = true;
let oceanNodes = [];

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

  addModulatedOceanLayer({
    buffer: noiseBuffer,
    filterType: "lowpass",
    frequency: 520,
    gain: 0.24,
    lfoRate: 0.075,
    lfoDepth: 0.1,
    pan: -0.12,
  });
  addModulatedOceanLayer({
    buffer: noiseBuffer,
    filterType: "bandpass",
    frequency: 920,
    gain: 0.07,
    lfoRate: 0.13,
    lfoDepth: 0.055,
    pan: 0.2,
  });
  addModulatedOceanLayer({
    buffer: noiseBuffer,
    filterType: "highpass",
    frequency: 1450,
    gain: 0.018,
    lfoRate: 0.21,
    lfoDepth: 0.014,
    pan: -0.28,
  });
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

function beginCommanderNaming() {
  if (isEntering) return;
  isEntering = true;
  document.body.classList.add("is-naming");
  enterButton.disabled = true;
  enterButton.setAttribute("aria-hidden", "true");
  enterButton.setAttribute("aria-label", "Commander name requested");
  interactionHint.setAttribute("aria-hidden", "true");

  const delay = reduceMotion.matches ? 20 : 620;
  window.setTimeout(() => {
    onboarding.setAttribute("aria-hidden", "false");
    document.body.classList.add("is-name-ready");
    commanderNameInput.focus();
  }, delay);
}

function cleanCommanderName(value) {
  return value.trim().replace(/\s+/g, " ").slice(0, 40);
}

function confirmCommanderName(event) {
  event.preventDefault();
  const name = cleanCommanderName(commanderNameInput.value);
  if (!name) {
    commanderNameInput.setCustomValidity("Enter your commander name.");
    commanderNameInput.reportValidity();
    return;
  }

  commanderNameInput.setCustomValidity("");
  try {
    localStorage.setItem("agent-josh-commander-name", name);
    localStorage.removeItem("agent-josh-agent-name");
  } catch {
    // The name still carries through this page when storage is unavailable.
  }

  commanderNameForm.setAttribute("aria-hidden", "true");
  commanderNameForm.inert = true;
  commanderWelcome.textContent = `Welcome, Commander ${name}.`;
  document.body.classList.add("has-commander-name");

  const welcomeDelay = reduceMotion.matches ? 2000 : 2600;
  window.setTimeout(() => {
    fadeOceanOut();
    document.body.classList.add("is-text-fading");

    const sceneDelay = reduceMotion.matches ? 80 : 650;
    window.setTimeout(() => {
      document.body.classList.add("is-scene-fading");
      const exitDelay = reduceMotion.matches ? 80 : 1050;
      window.setTimeout(() => window.location.assign("app.html"), exitDelay);
    }, sceneDelay);
  }, welcomeDelay);
}

window.addEventListener("pointermove", setPointerPosition, { passive: true });
window.addEventListener("pointerdown", unlockOceanSound, { capture: true, passive: true });
window.addEventListener("keydown", unlockOceanSound, { capture: true });
enterButton.addEventListener("click", beginCommanderNaming);
commanderNameInput.addEventListener("input", () => commanderNameInput.setCustomValidity(""));
commanderNameForm.addEventListener("submit", confirmCommanderName);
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
