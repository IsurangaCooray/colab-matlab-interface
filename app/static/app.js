const statusBadge = document.getElementById("status-badge");
const filenameInput = document.getElementById("filename-input");
const codeEditor = document.getElementById("code-editor");
const consoleOutput = document.getElementById("console-output");
const elapsedLabel = document.getElementById("elapsed-label");
const plotsContainer = document.getElementById("plots-container");
const plotCount = document.getElementById("plot-count");
const fileList = document.getElementById("file-list");
const wsBody = document.getElementById("ws-body");

const runBtn = document.getElementById("run-btn");
const saveBtn = document.getElementById("save-btn");
const clearWsBtn = document.getElementById("clear-ws-btn");
const refreshFilesBtn = document.getElementById("refresh-files-btn");
const refreshWsBtn = document.getElementById("refresh-ws-btn");
const uploadInput = document.getElementById("upload-input");

async function apiFetch(url, options = {}) {
  const res = await fetch(url, options);
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json();
}

async function loadStatus() {
  try {
    const data = await apiFetch("api/status");
    if (data.mode === "demo") {
      statusBadge.textContent = "Demo Mode (No MATLAB)";
      statusBadge.className = "badge badge-demo";
    } else if (data.connected) {
      statusBadge.textContent = `MATLAB ${data.release}`;
      statusBadge.className = "badge badge-ok";
    } else {
      statusBadge.textContent = "MATLAB Disconnected";
      statusBadge.className = "badge badge-err";
      if (data.error) {
        consoleOutput.textContent = `MATLAB connection error:\n${data.error}`;
      }
    }
  } catch (err) {
    statusBadge.textContent = "Server Error";
    statusBadge.className = "badge badge-err";
  }
}

async function runCode() {
  runBtn.disabled = true;
  runBtn.textContent = "Running...";
  consoleOutput.textContent = "Executing...";
  elapsedLabel.textContent = "";
  const startedAt = Date.now();

  try {
    const startData = await apiFetch("api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code: codeEditor.value }),
    });

    let data = startData;
    while (data.status === "running") {
      const secs = Math.floor((Date.now() - startedAt) / 1000);
      consoleOutput.textContent = `Executing... (${secs}s)`;
      await new Promise((r) => setTimeout(r, 1000));
      data = await apiFetch(`api/jobs/${encodeURIComponent(startData.job_id)}`);
    }

    let text = data.stdout || "";
    if (data.stderr) {
      text += (text ? "\n" : "") + "[Error]\n" + data.stderr;
    }
    consoleOutput.textContent = text || "(No text output)";
    elapsedLabel.textContent = `${data.elapsed_ms} ms`;

    renderPlots(data.plots || []);
    renderWorkspace(data.workspace || []);
    if (data.success) {
      loadStatus();
    }
  } catch (err) {
    consoleOutput.textContent = `Request failed: ${err.message}`;
  } finally {
    runBtn.disabled = false;
    runBtn.textContent = "Run";
  }
}

function renderPlots(plots) {
  plotCount.textContent = `${plots.length} figure${plots.length === 1 ? "" : "s"}`;
  if (plots.length === 0) {
    plotsContainer.innerHTML =
      '<p class="empty-note">No figures generated in this run.</p>';
    return;
  }
  plotsContainer.innerHTML = "";
  plots.forEach((url, idx) => {
    const cleanUrl = url.replace(/^\//, "");
    const card = document.createElement("div");
    card.className = "plot-card";

    const bar = document.createElement("div");
    bar.className = "plot-card-bar";

    const label = document.createElement("span");
    label.className = "hint";
    label.textContent = `Figure ${idx + 1}`;

    const dl = document.createElement("a");
    dl.href = cleanUrl;
    dl.download = `matlab_figure_${idx + 1}.png`;
    dl.className = "btn-mini plot-dl-btn";
    dl.textContent = "Download PNG";

    bar.appendChild(label);
    bar.appendChild(dl);

    const img = document.createElement("img");
    img.src = cleanUrl;
    img.alt = `MATLAB Figure ${idx + 1}`;

    card.appendChild(bar);
    card.appendChild(img);
    plotsContainer.appendChild(card);
  });
}

function renderWorkspace(vars) {
  wsBody.innerHTML = "";
  if (vars.length === 0) {
    wsBody.innerHTML = '<tr><td colspan="3" class="hint">Empty workspace</td></tr>';
    return;
  }
  for (const v of vars) {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${escapeHtml(v.name)}</td><td>${escapeHtml(v.size)}</td><td>${escapeHtml(v.class)}</td>`;
    wsBody.appendChild(tr);
  }
}

async function loadFiles() {
  try {
    const data = await apiFetch("api/files");
    fileList.innerHTML = "";
    if (!data.files.length) {
      fileList.innerHTML = '<li class="hint">No files yet</li>';
      return;
    }
    for (const f of data.files) {
      const li = document.createElement("li");
      const nameSpan = document.createElement("span");
      nameSpan.className = "file-name";
      nameSpan.textContent = f.is_dir ? `[dir] ${f.name}` : f.name;
      li.appendChild(nameSpan);

      if (!f.is_dir) {
        li.addEventListener("click", () => openFile(f.name));
        li.addEventListener("contextmenu", (e) => {
          e.preventDefault();
          deleteFile(f.name);
        });

        const delBtn = document.createElement("button");
        delBtn.className = "file-del-btn";
        delBtn.title = `Delete ${f.name}`;
        delBtn.textContent = "×";
        delBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          deleteFile(f.name);
        });
        li.appendChild(delBtn);
      }
      fileList.appendChild(li);
    }
  } catch (err) {
    consoleOutput.textContent = `Failed to list files: ${err.message}`;
  }
}

async function openFile(name) {
  try {
    const data = await apiFetch(`api/files/read?path=${encodeURIComponent(name)}`);
    filenameInput.value = data.path;
    codeEditor.value = data.content;
  } catch (err) {
    consoleOutput.textContent = `Could not open ${name}: ${err.message}`;
  }
}

async function saveFile() {
  const path = filenameInput.value.trim() || "script.m";
  try {
    await apiFetch("api/files/save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path, content: codeEditor.value }),
    });
    await loadFiles();
  } catch (err) {
    consoleOutput.textContent = `Save failed: ${err.message}`;
  }
}

async function deleteFile(name) {
  if (!confirm(`Delete "${name}"?`)) return;
  try {
    await apiFetch(`api/files?path=${encodeURIComponent(name)}`, {
      method: "DELETE",
    });
    await loadFiles();
  } catch (err) {
    consoleOutput.textContent = `Delete failed: ${err.message}`;
  }
}

async function clearWorkspace() {
  try {
    await apiFetch("api/workspace/clear", { method: "POST" });
    renderWorkspace([]);
    consoleOutput.textContent = "Workspace cleared.";
  } catch (err) {
    consoleOutput.textContent = `Clear failed: ${err.message}`;
  }
}

async function refreshWorkspace() {
  try {
    const data = await apiFetch("api/workspace");
    renderWorkspace(data.variables || []);
  } catch (err) {
    consoleOutput.textContent = `Workspace refresh failed: ${err.message}`;
  }
}

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

runBtn.addEventListener("click", runCode);
saveBtn.addEventListener("click", saveFile);
clearWsBtn.addEventListener("click", clearWorkspace);
refreshFilesBtn.addEventListener("click", loadFiles);
refreshWsBtn.addEventListener("click", refreshWorkspace);

uploadInput.addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const formData = new FormData();
  formData.append("file", file);
  try {
    await apiFetch("api/files/upload", { method: "POST", body: formData });
    await loadFiles();
  } catch (err) {
    consoleOutput.textContent = `Upload failed: ${err.message}`;
  } finally {
    uploadInput.value = "";
  }
});

codeEditor.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
    e.preventDefault();
    runCode();
  } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
    e.preventDefault();
    saveFile();
  } else if (e.key === "Tab") {
    e.preventDefault();
    const start = codeEditor.selectionStart;
    const end = codeEditor.selectionEnd;
    codeEditor.value =
      codeEditor.value.substring(0, start) + "  " + codeEditor.value.substring(end);
    codeEditor.selectionStart = codeEditor.selectionEnd = start + 2;
  }
});

loadStatus();
loadFiles();
refreshWorkspace();
