const $ = (id) => document.getElementById(id);
const el = (tag, text, name) => { const e = document.createElement(tag); if (text != null) e.textContent = text; if (name) e.className = name; return e; };
const button = (text, act, name = "btn small") => { const b = el("button", text, name); b.type = "button"; b.onclick = act; return b; };
const ROOT = 33280, DATA = 49664, BLOCK = 2048, ENTRY = 32;
const hex = (n, size = 2) => n.toString(16).toUpperCase().padStart(size, "0");
const start = (block) => DATA + (block - 2) * BLOCK;

/* Reading the disk */
let disk;
const read = (at, size) => Uint8Array.from({ length: size }, (_, i) => disk[at + i] ?? 0);
const text = (bytes) => new TextDecoder("latin1").decode(bytes);
function entry(index) {
  const raw = read(ROOT + index * ENTRY, ENTRY), view = new DataView(raw.buffer);
  const deleted = raw[0] === 0xe5;
  const base = (deleted ? "_" : "") + text(raw.slice(deleted ? 1 : 0, 8)).trim(), ext = text(raw.slice(8, 11)).trim();
  return { name: ext && raw[11] !== 8 ? `${base}.${ext}` : base + ext, deleted, block: view.getUint16(26, true), size: view.getUint32(28, true), used: raw[0] !== 0 };
}
const entries = () => Array.from({ length: 12 }, (_, i) => entry(i)).filter((e) => e.used);
const file = (e) => read(start(e.block), e.size);
async function sha(bytes) { return [...new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))].map((b) => hex(b).toLowerCase()).join(""); }
function unzip(bytes) {
  const v = new DataView(bytes.buffer), name = v.getUint16(26, true), extra = v.getUint16(28, true), at = 30 + name + extra;
  return { name: text(bytes.slice(30, 30 + name)), data: bytes.slice(at, at + v.getUint32(18, true)) };
}

/* The byte viewer */
let view = {}, stage = 0, done = false, hints = 0, began = 0, owner = {};
const columns = () => (innerWidth < 600 ? 8 : 16);
const FIELDS = [[0, "File name"], [8, "File type"], [11, "Kind of entry"], [12, "Not used here"], [14, "Time created"], [18, "Date last opened"], [20, "Not used here"], [22, "Time last changed"], [26, "Block number"], [28, "File size"]];

function open(at, size, title, glow = []) {
  view = { at, size, title, glow };
  $("where").textContent = title;
  const root = $("hex"), bytes = read(at, size), n = columns();
  root.replaceChildren(); root.scrollTop = 0;
  for (let r = 0; r < size; r += n) {
    const line = el("div", null, "line"), cells = el("div", null, "bytes"), row = bytes.slice(r, r + n);
    if (at === ROOT && Math.floor(r / ENTRY) % 2) line.classList.add("odd");
    row.forEach((b, i) => {
      const s = el("span", hex(b), b ? "" : "zero");
      s.dataset.i = r + i; s.tabIndex = r + i ? -1 : 0; s.setAttribute("role", "button");
      if (glow.includes(r + i)) s.classList.add("glow");
      cells.append(s);
    });
    line.append(el("span", hex(at + r, 5)), cells, el("span", [...row].map((b) => (b > 31 && b < 127 ? String.fromCharCode(b) : "·")).join(""), "chars"));
    root.append(line);
  }
  [...$("cells").children].forEach((b) => b.setAttribute("aria-pressed", at === start(Number(b.dataset.n))));
}
const byte = (i) => $("hex").querySelector(`[data-i="${i}"]`);
function inspect(i) {
  $("hex").querySelector(".on")?.classList.remove("on");
  byte(i).classList.add("on");
  const value = read(view.at + i, 1)[0];
  const field = view.at === ROOT && entry(Math.floor(i / ENTRY)).used ? FIELDS.findLast(([from]) => from <= i % ENTRY)[1] : null;
  $("inspect").textContent = `Byte ${hex(view.at + i, 5)}: ${hex(value)}, or ${value} in decimal${field ? `. ${field} of ${entry(Math.floor(i / ENTRY)).name}` : ""}`;
}
$("hex").onclick = (e) => { const i = e.target.dataset?.i; if (i == null) return; inspect(Number(i)); if (!done) MISSIONS[stage]?.byte?.(Number(i)); };
$("hex").onkeydown = (e) => {
  const i = Number(e.target.dataset?.i), n = columns(), move = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -n, ArrowDown: n }[e.key];
  if (Number.isNaN(i)) return;
  if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.target.click(); }
  const next = move && byte(i + move);
  if (next) { e.preventDefault(); e.target.tabIndex = -1; next.tabIndex = 0; next.focus(); }
};
const list = (glow) => open(ROOT, 256, "File list", glow);
function block(n) {
  open(start(n), BLOCK, `Block ${n}`);
  if (!done) MISSIONS[stage]?.block?.(n);
}

/* Talking to the player */
function reply(message, good, ...extra) {
  const box = $("reply");
  box.className = good ? "" : "no";
  box.replaceChildren(el("p", message), ...extra);
}
function pin(title, note) {
  $("board").querySelector(".none")?.remove();
  const li = el("li"); li.append(el("b", title), note); $("board").append(li);
}
function solve(message, title, note, ...extra) {
  done = true; $("hint").disabled = true;
  if (title) pin(title, note);
  reply(message, true, ...extra, button(stage === MISSIONS.length - 1 ? "Close the case" : "Next clue", () => {
    stage++; stage < MISSIONS.length ? brief() : close();
    const top = $("game").getBoundingClientRect().top;
    if (top < 0 || innerWidth <= 1000) $("game").scrollIntoView();
  }));
}
const mark = (n, name) => $("cells").children[n - 2].classList.add(name);
const wrong = (n) => reply(owner[n] ? `That's block ${n}, which belongs to ${owner[n]}.` : `Block ${n} is empty.`, false);

const MISSIONS = [
  {
    title: "Find a deleted file",
    brief: ["Every file has a 32-byte entry in this list. The shading shows where each one starts.", "Deleting a file doesn't wipe it. The computer just changes the entry's first byte to `E5`.", "Pick the E5 byte that belongs to a deleted CSV file."],
    hint: "Read the text on the right. One name ends in CSV. Its first byte is on the left of the same line.",
    begin: () => list(),
    byte(i) {
      const e = view.at === ROOT && entry(Math.floor(i / ENTRY));
      if (!e || !e.used) return reply("Nothing is recorded there. Go back to the file list.", false);
      if (i % ENTRY || !e.deleted) return reply(e.deleted ? `You're on a deleted file, ${e.name}. Pick its first byte.` : `${e.name} hasn't been deleted.`, false);
      if (!e.name.endsWith("CSV")) return reply(`${e.name} was deleted too, but you're after the CSV.`, false);
      byte(i).classList.add("hit");
      solve("Found it. The E5 covers the first letter, so the name now reads _LIENTS.CSV.", e.name, "Someone deleted this file.");
    },
  },
  {
    title: "Follow it onto the disk",
    brief: ["The entry still says where the file was stored. The two blue bytes are its block number.", "The small byte comes first, so read `0B 00` as `000B`. Turn that into a normal number, then open that block."],
    hint: "In hex, A is 10. That makes B 11.",
    begin: () => list([64 + 26, 64 + 27]),
    block(n) {
      if (n !== entry(2).block) return wrong(n);
      mark(n, "found");
      solve("There it is: a full client list, contracts and all. Nobody erased the contents.", "The client list", `Four clients, recovered from block ${n}.`);
    },
  },
  {
    title: "Read the deleted note",
    brief: ["There's another deleted text file in the list, called _OTES.TXT.", "Do the same again without the blue highlight. Its block number is in the 27th byte of its entry. Open that block."],
    hint: "Pick bytes in the _OTES entry until the line underneath says Block number. It's 0C, so open block 12.",
    begin: () => list(),
    block(n) {
      if (n !== entry(3).block) return n === entry(2).block ? reply("That's the client list again.", false) : wrong(n);
      mark(n, "found");
      solve("The note says a copy was hidden with the photos. So where is it?", "The note", "\"Hid a copy with my photos.\"");
    },
  },
  {
    title: "Spot the fake photo",
    brief: ["There are two photos. SUNSET.PNG starts at block 4 and HOLIDAY.JPG is in block 13.", "A file's first bytes show what it really is. PNG starts with `89 50 4E 47`, JPEG with `FF D8 FF`, and ZIP with `50 4B`.", "Open both, then pick the first byte of the one that's lying."],
    hint: "Block 13 is called a JPG, but it starts with 50 4B.",
    begin: () => list(),
    byte(i) {
      if (view.at === start(4)) return reply("89 50 4E 47. That one really is a PNG.", false);
      if (view.at !== start(13)) return reply("Open block 4 or block 13 first.", false);
      if (i > 3) return reply("Right place. Pick the very first byte.", false);
      byte(0).classList.add("hit"); byte(1).classList.add("hit"); mark(13, "found");
      solve("HOLIDAY.JPG is really a ZIP file with a new name.", "HOLIDAY.JPG", "Not a photo. It's a ZIP file.");
    },
  },
  {
    title: "Prove it's the same list",
    brief: ["A hash is a fingerprint for a file. Change one letter and the whole hash changes.", "Unzip the fake photo and compare its contents with the deleted list."],
    hint: "Use the button under the bytes.",
    begin() {
      open(start(13), 512, "Block 13, HOLIDAY.JPG");
      reply("Your browser will do the real calculation.", true, button("Unzip and compare", async () => {
        const inside = unzip(read(start(13), 512)), a = await sha(file(entry(2))), b = await sha(inside.data);
        if (stage !== 4 || done) return;
        const box = el("div", null, "hashes");
        for (const [name, value] of [[entry(2).name, a], [inside.name, b]]) box.append(el("span", name), value);
        if (a !== b) return reply("The hashes are different.", false, box);
        solve("Every character matches. They're the same file.", "Matching hashes", "The hidden file is an exact copy.", box);
      }));
    },
  },
  {
    title: "One last question",
    brief: ["You've found the list, the note, and the hidden copy. README.TXT says the USB belongs to R. Vance.", "Can the disk prove who did it?"],
    hint: "Think about what each entry stores: a name, times, a block, and a size.",
    begin() {
      open(start(2), 256, "Block 2, README.TXT");
      const no = (why) => () => reply(why, false, ...choices());
      const choices = () => [
        button("Yes, R. Vance did it", no("It's their USB, but anyone could have used it. Owning it isn't proof."), "btn line small"),
        button("Yes, from the deletion time", no("This kind of disk doesn't record when a file was deleted."), "btn line small"),
        button("No, it can't", () => solve("Right. The bytes show what happened, not whose hands were on the keyboard.", null), "btn line small"),
      ];
      reply("Choose your answer.", true, ...choices());
    },
  },
];

function brief() {
  const m = MISSIONS[stage];
  done = false;
  $("count").textContent = `Clue ${stage + 1} of ${MISSIONS.length}`;
  $("title").textContent = m.title;
  $("brief").replaceChildren(...m.brief.map((line) => { const p = el("p"); line.split("`").forEach((t, i) => p.append(i % 2 ? el("code", t) : t)); return p; }));
  $("hint").disabled = false; $("hint").hidden = false; $("hinttext").hidden = true;
  $("inspect").textContent = "Pick a byte to see what it is.";
  $("reply").replaceChildren(); $("reply").className = "";
  m.begin();
}
$("hint").onclick = () => { hints++; $("hint").hidden = true; $("hinttext").textContent = MISSIONS[stage].hint; $("hinttext").hidden = false; };
$("list").onclick = () => list(stage === 1 ? [90, 91] : []);

function reveal() { $("solved").hidden = false; $("skip").hidden = true; }
function close() {
  const seconds = Math.round((Date.now() - (began || Date.now())) / 1000), time = seconds < 60 ? `${seconds} seconds` : `${Math.floor(seconds / 60)} min ${seconds % 60} s`;
  const box = el("div", null, "closed"), row = el("div", null, "row");
  const link = el("a", "Read the full report", "btn"); link.href = "#evidence";
  row.append(link, button("Play again", () => location.reload(), "btn line"));
  box.append(el("div", "Case closed", "stamp"), el("p", `You recovered a deleted client list, found the copy hidden inside a fake photo, and proved they're the same file. It took you ${time} and ${hints} ${hints === 1 ? "hint" : "hints"}.`), row);
  $("game").replaceChildren(box); reveal();
}
$("answers").onclick = () => { reveal(); $("evidence").scrollIntoView(); };

let width = columns();
addEventListener("resize", () => { if (columns() !== width && $("hex")) { width = columns(); if (view.size) open(view.at, view.size, view.title, view.glow); } });

/* The full report */
const LABEL = { live: "File", recovered: "Recovered", overwritten: "Overwritten" };
function report(d) {
  const same = (p) => { const m = d.identical.find((m) => m.paths.some((x) => x === p || x.startsWith(p + " > "))); return m && m.paths.find((x) => x !== p && !x.startsWith(p + " > ")); };
  const say = (f) => {
    const m = same(f.path);
    if (f.state === "overwritten") return "Deleted, and its space was then used by another file. Only the name, size and times are left.";
    if (f.really) return `The name says photo, but the first bytes say ${f.really}. Inside is ${f.contains.map((c) => c.name).join(", ")}${m ? `, identical to ${m}` : ""}.`;
    if (f.state === "recovered") return `Deleted, but every byte was still on the disk.${m ? ` Identical to ${m.split(" > ").reverse().join(", hidden inside ")}.` : ""}`;
    return "Nothing unusual. The contents match the file's name.";
  };
  const show = (i) => {
    const f = d.files[i], dl = el("dl");
    [...$("files").children].forEach((li, k) => li.firstChild.setAttribute("aria-pressed", k === i));
    for (const [k, v] of [["Last modified", f.modified], ["Size", f.size.toLocaleString("en-US") + " bytes"], ["Disk blocks", f.clusters.join(", ")], ["SHA-256", f.sha256 || "Not available"]]) dl.append(el("dt", k), el("dd", v));
    $("detail").replaceChildren(el("h3", f.path), el("p", say(f)), dl);
  };
  d.files.forEach((f, i) => { const li = el("li"), b = button("", () => show(i), ""); b.append(el("span", f.path), el("span", f.really ? "Not a photo" : LABEL[f.state])); li.append(b); $("files").append(li); });
  show(Math.max(0, d.files.findIndex((f) => f.state === "recovered")));
}

const get = (path) => fetch(path).then((r) => { if (!r.ok) throw new Error(path); return r; });
Promise.all([get("disk.bin").then((r) => r.arrayBuffer()), get("results.json").then((r) => r.json())]).then(([bytes, results]) => {
  disk = new Uint8Array(bytes);
  results.files.filter((f) => !f.deleted).forEach((f) => f.clusters.forEach((n) => { owner[n] = f.path.split("/").pop(); }));
  owner[3] = "the PHOTOS folder"; owner[11] = "a deleted file"; owner[12] = "a deleted file";
  for (let n = 2; n < 34; n++) {
    const b = button(n, () => block(n), results.allocated.includes(n) ? "" : "free");
    b.dataset.n = n; b.setAttribute("aria-label", `Block ${n}`); $("cells").append(b);
  }
  read(ROOT + ENTRY, 132).forEach((b) => $("wall").append(el("i", hex(b), b === 0xe5 ? "hot" : "")));
  report(results); brief();
  $("game").addEventListener("click", () => { began ||= Date.now(); });
}).catch(() => { $("count").textContent = "The disk didn't load. Refresh the page to try again."; });
