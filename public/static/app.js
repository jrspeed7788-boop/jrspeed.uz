(() => {
const el = document.getElementById("tracker");
if (!el) return;
const mode = el.dataset.mode, $ = id => document.getElementById(id);
const val = $("val"), best = $("best"), extra = $("extra"), status = $("status"), gauge = document.querySelector(".gauge");
const MAX = {speed: 40, distance: 10, kick: 120};
let cur = 0, peak = 0, dist = 0, last = null, t0 = 0, watch = null, timer = null, running = false;

const hav = (a, b) => { const R = 6371, r = Math.PI / 180, dLa = (b.latitude - a.latitude) * r, dLo = (b.longitude - a.longitude) * r;
  const x = Math.sin(dLa / 2) ** 2 + Math.cos(a.latitude * r) * Math.cos(b.latitude * r) * Math.sin(dLo / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(x)); };
const set = (v, s) => { val.textContent = v.toFixed(mode === "distance" ? 2 : 1); gauge.style.setProperty("--p", Math.min(100, v / MAX[mode] * 100)); if (s) status.textContent = s; };
const fmt = s => String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(Math.floor(s % 60)).padStart(2, "0");

function onPos(p) {
  const c = p.coords;
  if (c.accuracy > 35) { status.textContent = "GPS signal zaif..."; return; }
  if (mode === "speed") {
    let v = c.speed != null ? c.speed * 3.6 : 0;
    if (c.speed == null && last) v = hav(last.c, c) / ((p.timestamp - last.t) / 3.6e6);
    if (v < 0.5) v = 0; cur = Math.min(v, 45); peak = Math.max(peak, cur); best.textContent = peak.toFixed(1); set(cur, "O'lchanmoqda...");
  } else {
    if (last) { const d = hav(last.c, c); if (d > 0.003 && d < 0.1) dist += d; }
    extra.textContent = "Vaqt: " + fmt((Date.now() - t0) / 1000); set(dist, "Masofa hisoblanmoqda...");
  }
  last = {c, t: p.timestamp};
}
function onMotion(e) {
  const a = e.acceleration && e.acceleration.x != null ? e.acceleration : e.accelerationIncludingGravity; if (!a) return;
  let m = Math.hypot(a.x || 0, a.y || 0, a.z || 0); if (!e.acceleration || e.acceleration.x == null) m = Math.max(0, m - 9.8);
  const v = Math.min(150, m * 0.9);               // taxminiy baho: pik tezlanish -> km/h
  if (v > peak) { peak = v; best.textContent = peak.toFixed(1); set(peak, "Zarba qayd etildi!"); }
}
async function start() {
  peak = dist = 0; last = null; t0 = Date.now(); best.textContent = "0.0"; set(0);
  if (mode === "kick") {
    if (typeof DeviceMotionEvent === "undefined") return alert("Qurilmangizda sensor yo'q. Qo'lda kiriting.");
    if (DeviceMotionEvent.requestPermission && (await DeviceMotionEvent.requestPermission()) !== "granted") return;
    addEventListener("devicemotion", onMotion); status.textContent = "Tepishga tayyor — zarba bering!";
  } else {
    if (!navigator.geolocation) return alert("GPS qo'llab-quvvatlanmaydi.");
    watch = navigator.geolocation.watchPosition(onPos, e => status.textContent = "GPS xatosi: " + e.message, {enableHighAccuracy: true, maximumAge: 0, timeout: 15000});
    status.textContent = "GPS qidirilmoqda...";
  }
  running = true; status.classList.add("live"); $("start").disabled = true; $("stop").disabled = false;
}
async function send(v) {
  if (el.dataset.auth !== "1") { status.textContent = "Saqlash uchun tizimga kiring."; return; }
  const r = await fetch("/api/result", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({mode, value: v})});
  const j = await r.json();
  if (j.ok) { status.textContent = "Saqlandi ✓ Reytingdagi o'rningiz: #" + j.rank; setTimeout(() => location.reload(), 1400); }
  else status.textContent = j.error || "Xatolik";
}
function stop() {
  if (watch != null) navigator.geolocation.clearWatch(watch);
  removeEventListener("devicemotion", onMotion); running = false; status.classList.remove("live");
  $("start").disabled = false; $("stop").disabled = true;
  const v = mode === "distance" ? dist : peak;
  if (v > 0) send(+v.toFixed(2)); else status.textContent = "Natija yo'q.";
}
$("start").onclick = start; $("stop").onclick = stop;
const ms = $("msave"); if (ms) ms.onclick = () => { const v = parseFloat($("mv").value); if (v > 0) send(v); };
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
    dot.setAttribute("aria-label", user.online ? "Online" : "Offline");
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
      media.alt = "Yuborilgan rasm";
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
    if (!response.ok) throw new Error(data.error || "Xabarlarni yuklab bo'lmadi.");
    data.messages.forEach(message => {
      renderMessage(message);
      lastId = Math.max(lastId, message.id);
    });
    presence.classList.toggle("online", data.online);
    presence.classList.toggle("offline", !data.online);
    presence.lastChild.textContent = data.online ? "Online" : "Offline";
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
    if (!response.ok) throw new Error(result.error || "Xabar yuborilmadi.");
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
    error.textContent = "Bu brauzer ovoz yozishni qo'llab-quvvatlamaydi.";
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
    error.textContent = "Mikrofonga ruxsat berilmadi: " + exception.message;
  }
});

loadMessages();
setInterval(loadMessages, 2500);
})();
