"use strict";

const $ = (selector) => document.querySelector(selector);
const state = {
  draft: {step_minutes: 15, resources: {}, tasks: []},
  view: "tasks",
  result: null,
  editor: null,
  changed: false,
  revision: 0,
};
const timePattern = "(?:[01][0-9]|2[0-3]):[0-5][0-9]|24:00";

function element(tag, text = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function button(text, className = "") {
  const node = element("button", text, className);
  node.type = "button";
  return node;
}

async function api(path, data) {
  const options = data === undefined ? {} : {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(data),
  };
  const response = await fetch(path, options);
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "The local server returned an error.");
  return payload;
}

function renderSetup() {
  const {draft, view} = state;
  const resources = Object.entries(draft.resources);
  $("#task-count").textContent = draft.tasks.length;
  $("#resource-count").textContent = resources.length;
  document.querySelectorAll("[data-view]").forEach((tab) => {
    tab.setAttribute("aria-pressed", String(tab.dataset.view === view));
  });

  const isTask = view === "tasks";
  $("#add").textContent = isTask ? "+ Add task" : "+ Add resource";
  const list = $("#setup-list");
  list.replaceChildren();
  const entries = isTask ? draft.tasks.map(task => [task.id, task]) : resources;
  if (!entries.length) {
    list.append(element("li", isTask ? "Add a task to start planning." : "Add people, rooms, or equipment.", "empty-row"));
  }
  for (const [id, item] of entries) {
    const row = element("li");
    const edit = button("", "edit-row");
    const identity = element("span");
    const detail = isTask
      ? [item.resources?.join(", "), item.after?.length ? "After " + item.after.join(", ") : ""].filter(Boolean).join(" / ")
      : item.map(([from, to]) => from + "–" + to).join(", ");
    identity.append(element("strong", id));
    if (detail) identity.append(element("small", detail));
    const meta = isTask ? item.duration + " min" : item.length + (item.length === 1 ? " window" : " windows");
    edit.append(identity, element("span", meta));
    edit.addEventListener("click", () => openEditor(view, id));
    row.append(edit);
    list.append(row);
  }
}

function notice(message, kind = "") {
  const node = $("#schedule-status");
  node.textContent = message;
  node.dataset.status = kind;
}

function resetResult(summary) {
  state.result = null;
  $("#schedule").hidden = true;
  $("#download").disabled = true;
  $("#summary").textContent = summary;
  $(".result").setAttribute("aria-busy", "false");
}

function changed(message) {
  state.changed = true;
  state.revision += 1;
  resetResult("Inputs changed");
  $("#build").disabled = false;
  notice("Build the schedule to see the updated timetable.");
  if (message) $("#setup-status").textContent = message;
}

function minutes(time) {
  const [hours, parts] = time.split(":").map(Number);
  return hours * 60 + parts;
}

function clock(value) {
  return String(Math.floor(value / 60)).padStart(2, "0") + ":" + String(value % 60).padStart(2, "0");
}

function drawTimeline(rows) {
  const low = Math.floor(Math.min(...rows.map(row => minutes(row.start))) / 60) * 60;
  const high = Math.max(low + 60, Math.ceil(Math.max(...rows.map(row => minutes(row.end))) / 60) * 60);
  const stride = Math.max(60, Math.ceil((high - low) / (60 * 5)) * 60);
  const marks = [low];
  for (let point = low + stride; point < high; point += stride) {
    if (high - point >= stride / 2) marks.push(point);
  }
  marks.push(high);
  const percentage = (length) => (length / (high - low) * 100) + "%";
  const position = (node, point) => node.style.setProperty("--start", percentage(point - low));

  $("#ticks").replaceChildren(...marks.map(mark => {
    const tick = element("span", clock(mark));
    position(tick, mark);
    return tick;
  }));
  const timeline = $("#timeline-rows");
  const table = $("#schedule-rows");
  timeline.replaceChildren();
  table.replaceChildren();

  for (const row of rows) {
    const start = minutes(row.start);
    const end = minutes(row.end);
    const line = element("div", "", "timeline-row");
    const track = element("div", "", "track");
    for (const mark of marks) {
      const guide = element("span", "", "guide");
      position(guide, mark);
      track.append(guide);
    }
    const range = element("span", "", "bar");
    range.title = row.start + " to " + row.end;
    position(range, start);
    range.style.setProperty("--span", percentage(end - start));
    if ((end - start) / (high - low) > .16) range.append(element("span", row.start));
    track.append(range);
    line.append(element("span", row.id, "timeline-name"), track);
    timeline.append(line);

    const tableRow = element("tr");
    for (const value of [row.id, row.start, row.end, row.resources.join(", ") || "None"]) {
      tableRow.append(element("td", value));
    }
    table.append(tableRow);
  }
}

async function build() {
  if (!$("#step").reportValidity()) return;
  if (!state.draft.tasks.length) {
    resetResult("No tasks yet");
    notice("Add at least one task to build a schedule.");
    return;
  }
  const revision = ++state.revision;
  const button = $("#build");
  button.disabled = true;
  resetResult("Finding a feasible timetable");
  $(".result").setAttribute("aria-busy", "true");
  notice("Checking task order and availability…", "loading");

  try {
    const result = await api("/api/schedule", state.draft);
    if (revision !== state.revision) return;
    if (result.status === "scheduled") {
      state.result = result;
      drawTimeline(result.schedule);
      $("#schedule").hidden = false;
      $("#download").disabled = false;
      const count = result.schedule.length;
      const beginning = result.schedule[0].start;
      const end = result.schedule.map(row => row.end).sort().at(-1);
      $("#summary").textContent = count + (count === 1 ? " task" : " tasks") + " scheduled, " + beginning + "–" + end;
      notice("");
    } else {
      $("#summary").textContent = result.status === "limit" ? "Search limit reached" : "No feasible schedule";
      notice(result.reason, result.status);
    }
  } catch (error) {
    if (revision !== state.revision) return;
    $("#summary").textContent = "Could not build the schedule";
    notice(error.message, "error");
  } finally {
    if (revision === state.revision) {
      button.disabled = false;
      $(".result").setAttribute("aria-busy", "false");
    }
  }
}

function newDraft() {
  if (state.changed && !window.confirm("Replace the current draft with an empty schedule?")) return;
  state.revision += 1;
  state.draft = {step_minutes: 15, resources: {}, tasks: []};
  state.changed = false;
  state.view = "tasks";
  $("#step").value = state.draft.step_minutes;
  $("#build").disabled = false;
  renderSetup();
  resetResult("No tasks yet");
  notice("Add at least one task to build a schedule.");
  $("#add").focus();
}

async function loadExample() {
  if (state.changed && !window.confirm("Replace this draft with the example schedule?")) return;
  const revision = ++state.revision;
  $("#load-example").disabled = true;
  $("#build").disabled = true;
  resetResult("Loading the example");
  notice("Loading example tasks and resources…", "loading");
  try {
    const draft = await api("/api/example");
    if (revision !== state.revision) return;
    state.draft = draft;
    state.view = "tasks";
    state.changed = false;
    $("#step").value = draft.step_minutes;
    renderSetup();
    await build();
  } catch (error) {
    if (revision === state.revision) {
      resetResult("Could not load the example");
      notice(error.message, "error");
      $("#build").disabled = false;
    }
  } finally {
    $("#load-example").disabled = false;
  }
}

function inputField(label, id, value = "", props = {}) {
  const field = element("label", label, "field");
  const input = Object.assign(element("input"), {id, name: id, value, ...props});
  field.append(input);
  return field;
}

function checks(title, key, names, selection) {
  const group = element("fieldset");
  group.append(element("legend", title));
  if (!names.length) {
    group.append(element("small", "None available"));
    return group;
  }
  const options = element("div", "", "options");
  for (const name of names) {
    const option = element("label", "", "check");
    const input = Object.assign(element("input"), {
      type: "checkbox", name: key, value: name, checked: selection.includes(name),
    });
    option.append(input, element("span", name));
    options.append(option);
  }
  group.append(options);
  return group;
}

function addWindow(list, from = "", to = "", focus = false) {
  const row = element("div", "", "window-row");
  const number = (Number(list.dataset.next) || 0) + 1;
  list.dataset.next = String(number);
  const start = inputField("From", "window-from-" + number, from, {pattern: timePattern, placeholder: "09:00", required: true});
  const end = inputField("To", "window-to-" + number, to, {pattern: timePattern, placeholder: "17:00", required: true});
  const remove = button("Remove");
  remove.setAttribute("aria-label", "Remove availability window " + number);
  remove.addEventListener("click", () => {
    row.remove();
    document.getElementById("add-window").focus();
  });
  row.append(start, end, remove);
  list.append(row);
  if (focus) start.lastElementChild.focus();
}

function openEditor(kind, id = null) {
  state.editor = {kind, id};
  const fields = $("#editor-fields");
  const task = kind === "tasks";
  const label = task ? "task" : "resource";
  $("#editor-title").textContent = (id === null ? "Add " : "Edit ") + label;
  $("#remove").hidden = id === null;
  $("#editor-error").hidden = true;
  fields.replaceChildren(inputField(task ? "Task name" : "Resource name", "edit-name", id ?? "", {required: true}));
  if (task) {
    const record = state.draft.tasks.find(candidate => candidate.id === id);
    const window = element("fieldset");
    const row = element("div", "", "fields-row");
    row.append(
      inputField("From", "task-from", record?.window?.[0] ?? "", {pattern: timePattern, placeholder: "09:00"}),
      inputField("To", "task-to", record?.window?.[1] ?? "", {pattern: timePattern, placeholder: "17:00"}),
    );
    window.append(element("legend", "Task window (optional)"), row);
    fields.append(
      inputField("Duration (minutes)", "edit-duration", record?.duration ?? 30, {type: "number", min: 1, max: 1440, required: true}),
      checks("Resources", "resources", Object.keys(state.draft.resources), record?.resources ?? []),
      checks("Must follow", "after", state.draft.tasks.map(item => item.id).filter(name => name !== id), record?.after ?? []),
      window,
    );
  } else {
    const group = element("fieldset");
    const head = element("div", "", "group-head");
    const add = button("+ Add window");
    add.id = "add-window";
    const list = element("div");
    list.id = "windows";
    add.addEventListener("click", () => addWindow(list, "", "", true));
    head.append(element("small", "24-hour time, such as 09:00"), add);
    const windows = id === null ? [["09:00", "17:00"]] : state.draft.resources[id];
    windows.forEach(([from, to]) => addWindow(list, from, to));
    group.append(element("legend", "Availability"), head, list);
    fields.append(group);
  }
  $("#editor").showModal();
  $("#edit-name").focus();
}

function changeReference(field, oldId, newId) {
  for (const task of state.draft.tasks) {
    if (!task[field]) continue;
    task[field] = task[field].flatMap(name => name !== oldId ? [name] : newId === null ? [] : [newId]);
  }
}

function editorError(message) {
  const error = $("#editor-error");
  error.textContent = message;
  error.hidden = false;
}

function saveEditor(event) {
  event.preventDefault();
  const {kind, id} = state.editor;
  const data = new FormData(event.currentTarget);
  const name = data.get("edit-name").trim();
  const isTask = kind === "tasks";
  const names = isTask ? state.draft.tasks.map(task => task.id) : Object.keys(state.draft.resources);
  if (!name || (name !== id && names.includes(name))) {
    editorError(!name ? "Enter a name." : "That name is already in use.");
    return;
  }

  if (isTask) {
    const from = data.get("task-from");
    const to = data.get("task-to");
    if ((from || to) && (!from || !to || from >= to)) {
      editorError("Enter both window times, with the start before the end.");
      return;
    }
    const task = {
      id: name, duration: Number(data.get("edit-duration")),
      resources: data.getAll("resources"), after: data.getAll("after"),
    };
    if (from) task.window = [from, to];
    const index = state.draft.tasks.findIndex(item => item.id === id);
    if (index < 0) state.draft.tasks.push(task);
    else {
      state.draft.tasks[index] = task;
      if (id !== name) changeReference("after", id, name);
    }
  } else {
    const windows = Array.from(document.querySelectorAll("#windows .window-row"), row =>
      Array.from(row.querySelectorAll("input"), input => input.value));
    if (windows.some(([from, to]) => from >= to)) {
      editorError("Each availability window must start before it ends.");
      return;
    }
    const resources = Object.entries(state.draft.resources);
    const index = resources.findIndex(([key]) => key === id);
    if (index < 0) resources.push([name, windows]);
    else resources[index] = [name, windows];
    state.draft.resources = Object.fromEntries(resources);
    if (id !== null && id !== name) changeReference("resources", id, name);
  }

  $("#editor").close();
  renderSetup();
  $("#add").focus();
  changed(name + " saved.");
}

function removeEditor() {
  const {kind, id} = state.editor;
  if (id === null || !window.confirm("Delete “" + id + "” and remove its references from other tasks?")) return;
  if (kind === "tasks") {
    state.draft.tasks = state.draft.tasks.filter(task => task.id !== id);
    changeReference("after", id, null);
  } else {
    delete state.draft.resources[id];
    changeReference("resources", id, null);
  }
  $("#editor").close();
  renderSetup();
  $("#add").focus();
  changed(id + " deleted.");
}

function download() {
  if (!state.result) return;
  const url = URL.createObjectURL(new Blob([JSON.stringify(state.result, null, 2) + "\n"], {type: "application/json"}));
  const anchor = Object.assign(element("a"), {href: url, download: "day-slot-schedule.json"});
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

document.querySelectorAll("[data-view]").forEach(tab => tab.addEventListener("click", () => {
  state.view = tab.dataset.view;
  renderSetup();
}));
$("#add").addEventListener("click", () => openEditor(state.view));
$("#close-editor").addEventListener("click", () => $("#editor").close());
$("#cancel").addEventListener("click", () => $("#editor").close());
$("#remove").addEventListener("click", removeEditor);
$("#edit-form").addEventListener("submit", saveEditor);
$("#step").addEventListener("input", () => {
  state.draft.step_minutes = $("#step").valueAsNumber;
  changed();
});
$("#build").addEventListener("click", build);
$("#load-example").addEventListener("click", loadExample);
$("#new-draft").addEventListener("click", newDraft);
$("#download").addEventListener("click", download);
renderSetup();
loadExample();
