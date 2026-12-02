const t = (key, values = {}) => {
  let text = (window.JRSPEED_TRANSLATIONS || {})[key] || key;
  return text.replace(/\{(\w+)\}/g, (match, name) =>
    Object.prototype.hasOwnProperty.call(values, name) ? values[name] : match
  );
};

(() => {
const el = document.getElementById("tracker");
if (!el) return;
const mode = el.dataset.mode, $ = id => document.getElementById(id);
const val = $("val"), best = $("best"), extra = $("extra"), status = $("status"), gauge = document.querySelector(".gauge");
const MAX = {speed: 40, distance: 10, kick: 120};
let cur = 0, peak = 0, dist = 0, last = null, t0 = 0, watch = null, timer = null, running = false, wakeLock = null;
let resumePending = false;
const storageKey = `jrspeed:measurement:${mode}`;

const hav = (a, b) => { const R = 6371, r = Math.PI / 180, dLa = (b.latitude - a.latitude) * r, dLo = (b.longitude - a.longitude) * r;
  const x = Math.sin(dLa / 2) ** 2 + Math.cos(a.latitude * r) * Math.cos(b.latitude * r) * Math.sin(dLo / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(x)); };
const set = (v, s) => { val.textContent = v.toFixed(mode === "distance" ? 2 : 1); gauge.style.setProperty("--p", Math.min(100, v / MAX[mode] * 100)); if (s) status.textContent = s; };
const fmt = s => String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(Math.floor(s % 60)).padStart(2, "0");

function clearSavedMeasurement() {
  try {
    localStorage.removeItem(storageKey);
  } catch (error) {
    console.warn("Could not clear saved measurement", error);
  }
}

function saveMeasurement() {
  if (!running && !resumePending) return;
  try {
    localStorage.setItem(storageKey, JSON.stringify({mode, startedAt: t0, peak, dist}));
  } catch (error) {
    console.warn("Could not save measurement progress", error);
  }
}

function restoreMeasurement() {
  try {
    const raw = localStorage.getItem(storageKey);
    if (!raw) return null;
    const saved = JSON.parse(raw);
    const limit = mode === "distance" ? 100 : mode === "speed" ? 45 : 150;
    const value = mode === "distance" ? saved.dist : saved.peak;
    if (saved.mode !== mode || !Number.isFinite(saved.startedAt) ||
        saved.startedAt > Date.now() || Date.now() - saved.startedAt > 86400000 ||
        !Number.isFinite(value) || value < 0 || value > limit ||
        !Number.isFinite(saved.peak) || saved.peak < 0 || saved.peak > 150 ||
        !Number.isFinite(saved.dist) || saved.dist < 0 || saved.dist > 100) {
      clearSavedMeasurement();
      return null;
    }
    return saved;
  } catch (error) {
    console.warn("Could not restore saved measurement", error);
    clearSavedMeasurement();
    return null;
  }
}

async function requestWakeLock() {
  if (!navigator.wakeLock || document.visibilityState !== "visible") {
    status.textContent = t("Ekranni yoqilgan saqlash uchun sahifani ochiq qoldiring.");
    return;
  }
  try {
    wakeLock = await navigator.wakeLock.request("screen");
    wakeLock.addEventListener("release", () => { wakeLock = null; }, {once: true});
  } catch (error) {
    console.warn("Screen wake lock unavailable", error);
    status.textContent = t("Ekran o'chmasligi uchun sahifani ochiq qoldiring.");
  }
}

function releaseWakeLock() {
  if (!wakeLock) return;
  const lock = wakeLock;
  wakeLock = null;
  lock.release().catch(error => console.error("Could not release screen wake lock", error));
}

function onPos(p) {
  const c = p.coords;
  if (c.accuracy > 35) { status.textContent = t("GPS signal zaif..."); return; }
  if (mode === "speed") {
    let v = c.speed != null ? c.speed * 3.6 : 0;
    if (c.speed == null && last) v = hav(last.c, c) / ((p.timestamp - last.t) / 3.6e6);
    if (v < 0.5) v = 0; cur = Math.min(v, 45); peak = Math.max(peak, cur); best.textContent = peak.toFixed(1); set(cur, t("O'lchanmoqda..."));
  } else {
    if (last) { const d = hav(last.c, c); if (d > 0.003 && d < 0.1) dist += d; }
    extra.textContent = t("Vaqt: {time}", {time: fmt((Date.now() - t0) / 1000)}); set(dist, t("Masofa hisoblanmoqda..."));
  }
  last = {c, t: p.timestamp};
  saveMeasurement();
}
function onMotion(e) {
  const a = e.acceleration && e.acceleration.x != null ? e.acceleration : e.accelerationIncludingGravity; if (!a) return;
  let m = Math.hypot(a.x || 0, a.y || 0, a.z || 0); if (!e.acceleration || e.acceleration.x == null) m = Math.max(0, m - 9.8);
  const v = Math.min(150, m * 0.9);               // taxminiy baho: pik tezlanish -> km/h
  if (v > peak) { peak = v; best.textContent = peak.toFixed(1); set(peak, t("Zarba qayd etildi!")); }
  saveMeasurement();
}
async function start() {
  const resuming = resumePending;
  if (resuming) {
    last = null;
  } else {
    peak = dist = 0; last = null; t0 = Date.now(); best.textContent = "0.0"; set(0);
  }
  if (mode === "kick") {
    if (typeof DeviceMotionEvent === "undefined") return alert(t("Qurilmangizda sensor yo'q. Qo'lda kiriting."));
    if (DeviceMotionEvent.requestPermission && (await DeviceMotionEvent.requestPermission()) !== "granted") return;
    addEventListener("devicemotion", onMotion); status.textContent = t("Tepishga tayyor — zarba bering!");
  } else {
    if (!navigator.geolocation) return alert(t("GPS qo'llab-quvvatlanmaydi."));
    watch = navigator.geolocation.watchPosition(onPos, e => status.textContent = t("GPS xatosi: {error}", {error: e.message}), {enableHighAccuracy: true, maximumAge: 0, timeout: 15000});
    status.textContent = t("GPS qidirilmoqda...");
  }
  resumePending = false; running = true; status.classList.add("live"); $("start").disabled = true; $("stop").disabled = false;
  saveMeasurement();
  await requestWakeLock();
}
async function send(v, clearAfterSave = false) {
  if (el.dataset.auth !== "1") { status.textContent = t("Saqlash uchun tizimga kiring."); return; }
  try {
    const r = await fetch("/api/result", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({mode, value: v})});
    const j = await r.json();
    if (!r.ok || !j.ok) throw new Error(j.error || t("Xatolik"));
    if (clearAfterSave) clearSavedMeasurement();
    status.textContent = t("Saqlandi ✓ Reytingdagi o'rningiz: #{rank}", {rank: j.rank});
    setTimeout(() => location.reload(), 1400);
  } catch (error) {
    status.textContent = error.message || t("Xatolik");
  }
}
function stop() {
  if (watch != null) navigator.geolocation.clearWatch(watch);
  releaseWakeLock();
  removeEventListener("devicemotion", onMotion); running = false; status.classList.remove("live");
  resumePending = false; $("start").disabled = false; $("start").textContent = t("Boshlash"); $("stop").disabled = true;
  const v = mode === "distance" ? dist : peak;
  if (v > 0) send(+v.toFixed(2), true);
  else { clearSavedMeasurement(); status.textContent = t("Natija yo'q."); }
}
$("start").onclick = start; $("stop").onclick = stop;
const ms = $("msave"); if (ms) ms.onclick = () => { const v = parseFloat($("mv").value); if (v > 0) send(v); };
const saved = restoreMeasurement();
if (saved) {
  t0 = saved.startedAt; peak = saved.peak; dist = saved.dist; resumePending = true;
  best.textContent = peak.toFixed(1);
  set(mode === "distance" ? dist : peak);
  if (mode === "distance") extra.textContent = t("Vaqt: {time}", {time: fmt((Date.now() - t0) / 1000)});
  status.textContent = t("O'lchov qayta tiklandi. Davom ettirish uchun Boshlashni bosing.");
  $("start").textContent = t("Davom ettirish");
  $("stop").disabled = false;
}
timer = setInterval(() => {
  if (!running && !resumePending) return;
  if (mode === "distance") extra.textContent = t("Vaqt: {time}", {time: fmt((Date.now() - t0) / 1000)});
  saveMeasurement();
}, 1000);
document.addEventListener("visibilitychange", () => {
  if (!running) return;
  last = null;
  if (document.visibilityState === "visible") {
    if (mode !== "kick" && navigator.geolocation) {
      if (watch != null) navigator.geolocation.clearWatch(watch);
      watch = navigator.geolocation.watchPosition(onPos, e => status.textContent = t("GPS xatosi: {error}", {error: e.message}), {enableHighAccuracy: true, maximumAge: 0, timeout: 15000});
    }
    requestWakeLock();
  } else {
    saveMeasurement();
    releaseWakeLock();
  }
});
window.addEventListener("pagehide", () => {
  saveMeasurement();
  releaseWakeLock();
});
})();

(() => {
const member = document.body.dataset.member;
if (!member) return;
const search = document.getElementById("contact-search");
const contactList = document.getElementById("contact-list");
const noResults = document.getElementById("contact-no-results");
const noContacts = document.getElementById("contact-empty");
function filterContacts() {
  if (!contactList) return;
  const term = search.value.trim().toLocaleLowerCase();
  const contacts = [...contactList.querySelectorAll(".contact")];
  let visible = 0;
  contacts.forEach(contact => {
    const matches = contact.dataset.search.toLocaleLowerCase().includes(term);
    contact.hidden = !matches;
    if (matches) visible++;
  });
  noResults.hidden = contacts.length === 0 || visible > 0;
  noContacts.hidden = contacts.length > 0;
}
if (search) {
  search.addEventListener("input", filterContacts);
}
function syncContacts(users) {
  if (!contactList || !Array.isArray(users)) return;
  const current = [...contactList.querySelectorAll(".contact")];
  const signature = rows => JSON.stringify(rows.map(user => [user.id, user.first_name, user.last_name, user.avatar_url]));
  const currentRows = current.map(link => ({
    id: Number(link.dataset.userId),
    first_name: link.dataset.firstName,
    last_name: link.dataset.lastName,
    avatar_url: link.dataset.avatarUrl || null,
  }));
  if (signature(currentRows) !== signature(users)) {
    const selectedId = contactList.parentElement.dataset.selectedContactId;
    const fragment = document.createDocumentFragment();
    users.forEach(user => {
      const link = document.createElement("a");
      link.className = "contact" + (String(user.id) === selectedId ? " selected" : "");
      link.href = `/chat/${user.id}`;
      link.dataset.userId = user.id;
      link.dataset.firstName = user.first_name;
      link.dataset.lastName = user.last_name;
      link.dataset.avatarUrl = user.avatar_url || "";
      link.dataset.search = `${user.first_name} ${user.last_name}`;
      if (user.avatar_url) {
        const avatar = document.createElement("img");
        avatar.className = "av s";
        avatar.src = user.avatar_url;
        avatar.alt = "";
        link.appendChild(avatar);
      } else {
        const avatar = document.createElement("span");
        avatar.className = "av s";
        avatar.textContent = user.first_name.charAt(0);
        link.appendChild(avatar);
      }
      const name = document.createElement("span");
      name.className = "contact-name";
      name.textContent = `${user.first_name} ${user.last_name}`;
      link.appendChild(name);
      const dot = document.createElement("span");
      dot.className = "presence-dot";
      link.appendChild(dot);
      fragment.appendChild(link);
    });
    contactList.replaceChildren(fragment);
    filterContacts();
  }
  users.forEach(user => {
    const link = contactList.querySelector(`[data-user-id="${user.id}"]`);
    if (!link) return;
    const dot = link.querySelector(".presence-dot");
    dot.classList.toggle("online", user.online);
    dot.classList.toggle("offline", !user.online);
    dot.setAttribute("aria-label", user.online ? t("Online") : t("Offline"));
  });
}
const pulse = async () => {
  try {
    const response = await fetch("/api/presence", {method: "POST", cache: "no-store"});
    if (!response.ok) throw new Error("Presence update failed");
    const data = await response.json();
    syncContacts(data.contacts);
  } catch (error) {
    console.error("Presence update failed", error);
  }
};
pulse();
setInterval(pulse, 20000);

const chat = document.getElementById("chat");
if (!chat) return;
const id = chat.dataset.contactId, list = document.getElementById("messages");
const form = document.getElementById("chat-form"), input = document.getElementById("chat-body");
const fileInput = document.getElementById("chat-file"), error = document.getElementById("chat-error");
const submit = form.querySelector('button[type="submit"]'), presence = document.getElementById("chat-presence");
let lastId = 0, loading = false;

function renderMessage(message) {
  const nearBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 90;
  const item = document.createElement("article");
  item.className = "message " + (String(message.sender_id) === member ? "mine" : "theirs");
  if (String(message.sender_id) !== member) {
    const author = document.createElement("strong");
    author.textContent = message.name;
    item.appendChild(author);
  }
  if (message.body) {
    const text = document.createElement("p");
    text.textContent = message.body;
    item.appendChild(text);
  }
  if (message.media_url) {
    let media;
    if (message.media_type === "image") {
      media = document.createElement("img");
      media.alt = t("Yuborilgan rasm");
      media.loading = "lazy";
    } else {
      media = document.createElement(message.media_type === "video" ? "video" : "audio");
      media.controls = true;
      media.preload = "metadata";
    }
    media.src = message.media_url;
    media.className = "message-media";
    item.appendChild(media);
  }
  const time = document.createElement("time");
  time.textContent = message.created;
  item.appendChild(time);
  list.appendChild(item);
  if (nearBottom) list.scrollTop = list.scrollHeight;
}

async function loadMessages() {
  if (loading) return;
  loading = true;
  try {
    const response = await fetch(`/api/chat/${id}?after=${lastId}`, {cache: "no-store"});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || t("Xabarlarni yuklab bo'lmadi."));
    data.messages.forEach(message => {
      renderMessage(message);
      lastId = Math.max(lastId, message.id);
    });
    presence.classList.toggle("online", data.online);
    presence.classList.toggle("offline", !data.online);
    presence.lastChild.textContent = data.online ? t("Online") : t("Offline");
    error.textContent = "";
  } catch (exception) {
    error.textContent = exception.message;
  } finally {
    loading = false;
  }
}

async function sendMessage(bodyOverride, attachedFile) {
  const body = bodyOverride === undefined ? input.value.trim() : bodyOverride;
  const file = attachedFile || fileInput.files[0];
  if (!body && !file) return;
  const data = new FormData();
  data.append("body", body);
  if (file) data.append("media", file);
  submit.disabled = true;
  error.textContent = "";
  try {
    const response = await fetch(`/api/chat/${id}`, {method: "POST", body: data});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || t("Xabar yuborilmadi."));
    input.value = "";
    fileInput.value = "";
    await loadMessages();
  } catch (exception) {
    error.textContent = exception.message;
  } finally {
    submit.disabled = false;
  }
}

form.addEventListener("submit", event => {
  event.preventDefault();
  sendMessage();
});
form.querySelectorAll("[data-sticker]").forEach(button => {
  button.addEventListener("click", () => sendMessage(button.dataset.sticker));
});

const recordButton = document.getElementById("record-audio");
let recorder, stream;
recordButton.addEventListener("click", async () => {
  if (recorder && recorder.state === "recording") {
    recorder.stop();
    recordButton.textContent = "🎙";
    recordButton.classList.remove("recording");
    return;
  }
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.MediaRecorder) {
    error.textContent = t("Bu brauzer ovoz yozishni qo'llab-quvvatlamaydi.");
    return;
  }
  try {
    stream = await navigator.mediaDevices.getUserMedia({audio: true});
    recorder = new MediaRecorder(stream);
    const chunks = [];
    recorder.addEventListener("dataavailable", event => {
      if (event.data.size) chunks.push(event.data);
    });
    recorder.addEventListener("stop", async () => {
      stream.getTracks().forEach(track => track.stop());
      const blob = new Blob(chunks, {type: recorder.mimeType || "audio/webm"});
      const ext = blob.type.includes("ogg") ? "ogg" : blob.type.includes("mp4") ? "m4a" : "webm";
      await sendMessage("", new File([blob], `voice-${Date.now()}.${ext}`, {type: blob.type}));
    }, {once: true});
    recorder.start();
    recordButton.textContent = "⏹";
    recordButton.classList.add("recording");
  } catch (exception) {
    error.textContent = t("Mikrofonga ruxsat berilmadi: {error}", {error: exception.message});
  }
});

loadMessages();
setInterval(() => {
  if (!document.hidden) loadMessages();
}, 1500);
})();
