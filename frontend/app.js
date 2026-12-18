// Avi Ginun: login, an employee's tasks, and the admin's customers and tasks.
// Permissions are enforced by the API and the database. This file only decides what to show.

const API = window.API_URL;
const PAGE = 50;
const STATUS = { todo: "לביצוע", in_progress: "בביצוע", done: "הושלמה", cancelled: "בוטלה" };
const app = document.getElementById("app");
const notice = document.getElementById("notice");

// Kept for this browser tab only. Closing the tab signs out.
const session = {
  get: () => JSON.parse(sessionStorage.getItem("session") ?? "null"),
  set: (value) => sessionStorage.setItem("session", JSON.stringify(value)),
  clear: () => sessionStorage.removeItem("session"),
};

/** Build an element. Text always goes in as text, never as HTML, so saved data cannot run as code. */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (typeof value === "boolean") node.toggleAttribute(name, value);
    else if (value != null) node.setAttribute(name, value);
  }
  node.append(...children.flat().filter((child) => child != null));
  return node;
}

let noticeTimer;
function say(text) {
  notice.textContent = text;
  notice.hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { notice.hidden = true; }, 5000);
}

async function api(path, { method = "GET", body } = {}) {
  const token = session.get()?.token;
  let response;
  try {
    response = await fetch(API + path, {
      method,
      headers: { ...(body && { "Content-Type": "application/json" }), ...(token && { Authorization: `Bearer ${token}` }) },
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new Error("אין חיבור לשרת. כדאי לבדוק את האינטרנט ולנסות שוב.");
  }
  const data = await response.json().catch(() => ({}));
  if (response.ok) return data;
  if (token && (response.status === 401 || (response.status === 403 && path === "/me"))) {
    session.clear();
    showLogin("החיבור הסתיים. יש להתחבר מחדש.");
  }
  throw new Error(typeof data.detail === "string" ? data.detail : "משהו השתבש. כדאי לנסות שוב.");
}

/** Every row of a list, for looking up names. */
async function all(path) {
  const rows = [];
  for (;;) {
    const page = await api(`${path}?limit=200&offset=${rows.length}`);
    rows.push(...page);
    if (page.length < 200) return rows;
  }
}

const showDate = (iso) => iso.split("-").reverse().map(Number).join(".");
const today = () => new Date().toLocaleDateString("sv"); // YYYY-MM-DD, local time
const isOpen = (task) => task.status === "todo" || task.status === "in_progress";
const badge = (status) => el("span", { class: `badge ${status}` }, STATUS[status]);
const phoneLink = (phone) => el("a", { href: `tel:${phone.replace(/[^\d+]/g, "")}`, dir: "ltr" }, phone);

function due(task) {
  if (!task.due_date) return el("span", { class: "due" }, "ללא תאריך");
  const late = isOpen(task) && task.due_date < today();
  return el("span", { class: late ? "due late" : "due" }, showDate(task.due_date) + (late ? ", באיחור" : ""));
}

/** Run an action with its button disabled, and tell the user if it failed. */
const action = (run) => async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  try {
    await run();
  } catch (error) {
    say(error.message);
  } finally {
    button.disabled = false;
  }
};

/** Fill `box` with what `load` returns. An older, slower answer never replaces a newer one. */
async function fill(box, load) {
  const turn = (box.turn = (box.turn ?? 0) + 1);
  box.setAttribute("aria-busy", "true");
  if (!box.hasChildNodes()) box.append(el("p", { class: "quiet" }, "טוען…"));
  let content;
  try {
    content = await load();
  } catch (error) {
    content = [el("p", { class: "error", role: "alert" }, error.message),
      el("button", { type: "button", onclick: () => fill(box, load) }, "לנסות שוב")];
  }
  if (turn !== box.turn) return;
  box.replaceChildren(...[content].flat());
  box.removeAttribute("aria-busy");
}

// ---------- Login ----------

function showLogin(message = "") {
  const error = el("p", { class: "error", role: "alert" }, message);
  const button = el("button", { class: "primary", type: "submit" }, "כניסה");
  const email = el("input", { id: "email", name: "email", type: "email", dir: "ltr", autocomplete: "username", required: true });
  const password = el("input", { id: "password", name: "password", type: "password", dir: "ltr", autocomplete: "current-password", required: true });
  const form = el("form", {
    class: "login",
    onsubmit: async (event) => {
      event.preventDefault();
      error.textContent = "";
      button.disabled = true;
      try {
        const result = await api("/auth/login", { method: "POST", body: { email: email.value.trim(), password: password.value } });
        session.set({ token: result.access_token, user: result.user });
        showHome();
      } catch (problem) {
        error.textContent = problem.message;
        password.value = "";
        password.focus();
      } finally {
        button.disabled = false;
      }
    },
  },
  el("h1", {}, "אבי גינון"),
  el("p", { class: "quiet" }, "כניסה לצוות"),
  el("label", { for: "email" }, "מייל"), email,
  el("label", { for: "password" }, "סיסמה"), password,
  error, button);
  app.replaceChildren(el("main", { class: "center" }, form));
  email.focus();
}

// ---------- Frame and tabs ----------

function showHome() {
  const { user } = session.get();
  const tabs = user.role === "admin"
    ? { "לקוחות": showCustomers, "משימות": showAllTasks }
    : { "פתוחות": (box) => showMyTasks(box, true), "הסתיימו": (box) => showMyTasks(box, false) };
  const main = el("main", {});
  const buttons = Object.entries(tabs).map(([name, show]) => el("button", {
    type: "button",
    onclick: (event) => {
      buttons.forEach((button) => button.setAttribute("aria-pressed", String(button === event.currentTarget)));
      const box = el("section", { "aria-label": name });
      main.replaceChildren(box);
      show(box);
    },
  }, name));
  app.replaceChildren(
    el("header", {},
      el("strong", { class: "brand" }, "אבי גינון"),
      el("nav", { "aria-label": user.role === "admin" ? "ניהול" : "המשימות שלי" }, buttons),
      el("div", { class: "user" }, el("span", {}, user.full_name),
        el("button", { type: "button", class: "link", onclick: () => { session.clear(); showLogin(); } }, "יציאה"))),
    main);
  buttons[0].click();
}

// ---------- Employee ----------

function showMyTasks(box, open) {
  const reload = () => fill(box, async () => {
    const tasks = (await all("/tasks")).filter((task) => isOpen(task) === open);
    if (tasks.length === 0) return el("p", { class: "empty" }, open ? "אין לך משימות פתוחות." : "עוד אין משימות שהסתיימו.");
    return el("ul", { class: "cards" }, tasks.map((task) => myTask(task, reload)));
  });
  return reload();
}

function myTask(task, reload) {
  const move = (status) => action(async () => {
    await api(`/tasks/${task.id}`, { method: "PATCH", body: { status } });
    say(`"${task.title}": ${STATUS[status]}`);
    await reload();
  });
  const buttons = el("div", { class: "actions" });
  const ask = () => {
    buttons.replaceChildren(
      el("p", {}, "לסיים את המשימה? רק המנהל יוכל לפתוח אותה מחדש."),
      el("button", { type: "button", class: "primary", onclick: move("done") }, "כן, הסתיימה"),
      el("button", { type: "button", onclick: offer }, "עוד לא"));
    buttons.querySelector("button").focus();
  };
  const offer = () => buttons.replaceChildren(
    ...(task.status === "todo" ? [el("button", { type: "button", class: "primary", onclick: move("in_progress") }, "התחלת עבודה")] : []),
    el("button", { type: "button", class: task.status === "todo" ? "" : "primary", onclick: ask }, "סיום משימה"));
  if (isOpen(task)) offer();

  // Customer details are available only while a task is open, and are fetched only when asked for.
  const details = el("div", {});
  const customer = isOpen(task) && el("details", {
    ontoggle: (event) => {
      if (event.currentTarget.open && !details.hasChildNodes()) {
        fill(details, async () => {
          const { customer: c } = await api(`/tasks/${task.id}`);
          if (!c) return el("p", { class: "quiet" }, "פרטי הלקוח אינם זמינים.");
          return el("dl", {},
            el("dt", {}, "שם"), el("dd", {}, c.full_name),
            el("dt", {}, "טלפון"), el("dd", {}, phoneLink(c.phone)),
            el("dt", {}, "כתובת"), el("dd", {}, c.address),
            c.access_notes && [el("dt", {}, "הגעה"), el("dd", {}, c.access_notes)]);
        });
      }
    },
  }, el("summary", {}, "פרטי לקוח"), details);

  return el("li", { class: "card" },
    el("div", { class: "top" }, el("h2", {}, task.title), badge(task.status)),
    due(task),
    task.instructions && el("p", { class: "text" }, task.instructions),
    task.employee_note && el("p", { class: "text quiet" }, `הערה: ${task.employee_note}`),
    customer || null, buttons);
}

// ---------- Admin ----------

/** A table that loads more rows on request. `load(offset)` returns one page, `row` draws one line. */
function pagedTable(box, names, load, row, emptyText) {
  return fill(box, async () => {
    const body = el("tbody", {});
    const more = el("button", { type: "button", class: "more", onclick: action(() => next()) }, "להציג עוד");
    const next = async () => {
      const page = await load(body.childElementCount);
      body.append(...page.map(row));
      more.hidden = page.length < PAGE;
    };
    await next();
    if (body.childElementCount === 0) return el("p", { class: "empty" }, emptyText);
    return [el("table", {}, el("thead", {}, el("tr", {}, names.map((name) => el("th", { scope: "col" }, name)))), body), more];
  });
}

const cell = (name, ...content) => el("td", { "data-name": name }, ...content);

function showCustomers(box) {
  const list = el("div", {});
  const search = el("input", { id: "search", type: "search", maxlength: "100", autocomplete: "off" });
  const load = () => pagedTable(list, ["שם", "טלפון", "כתובת", "הערות הגעה"], (offset) => {
    const query = new URLSearchParams({ limit: PAGE, offset });
    if (search.value.trim()) query.set("search", search.value.trim());
    return api(`/customers?${query}`);
  }, (c) => el("tr", {}, cell("שם", el("strong", {}, c.full_name)), cell("טלפון", phoneLink(c.phone)),
    cell("כתובת", c.address), cell("הערות הגעה", c.access_notes ?? "אין")), "לא נמצאו לקוחות.");
  let timer;
  search.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(load, 300); });
  box.append(el("h1", {}, "לקוחות"), el("div", { class: "filter" }, el("label", { for: "search" }, "חיפוש לפי שם או טלפון"), search), list);
  return load();
}

function showAllTasks(box) {
  const list = el("div", {});
  const status = el("select", { id: "status" }, el("option", { value: "" }, "כל המשימות"),
    Object.entries(STATUS).map(([value, name]) => el("option", { value }, name)));
  let names;
  const load = () => pagedTable(list, ["משימה", "לקוח", "עובד", "תאריך", "מצב"], async (offset) => {
    names ??= Promise.all([all("/customers"), api("/users")])
      .then((lists) => new Map(lists.flat().map((row) => [row.id, row.full_name])));
    const query = new URLSearchParams({ limit: PAGE, offset });
    if (status.value) query.set("status", status.value);
    try {
      const [page, lookup] = await Promise.all([api(`/tasks?${query}`), names]);
      return page.map((task) => ({ ...task, customer: lookup.get(task.customer_id), employee: lookup.get(task.assigned_to) }));
    } catch (error) {
      names = undefined; // so that trying again asks for the names again
      throw error;
    }
  }, (t) => el("tr", {}, cell("משימה", el("strong", {}, t.title)), cell("לקוח", t.customer ?? "לא ידוע"),
    cell("עובד", t.employee ?? "לא שובץ"), cell("תאריך", due(t)), cell("מצב", badge(t.status))), "אין משימות להצגה.");
  status.addEventListener("change", load);
  box.append(el("h1", {}, "משימות"), el("div", { class: "filter" }, el("label", { for: "status" }, "מצב"), status), list);
  return load();
}

// ---------- Start ----------

if (session.get()) showHome();
else showLogin();
