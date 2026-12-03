const $ = (id) => document.getElementById(id);

const esc = (val) =>
  String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");

const safeUrl = (url) => {
  const u = String(url || "").trim();
  return u.startsWith("https://") || u.startsWith("http://") ? u : "#";
};

const readStore = (key) => {
  try {
    return JSON.parse(localStorage.getItem(key)) || [];
  } catch {
    return [];
  }
};

const state = {
  user: null,
  govJobs: [],
  privJobs: [],
  govCategory: "All",
  privCategory: "All",
  activeTab: "applications",
  authMode: "login",
  saved: readStore("cc_v2_saved"),
  applications: readStore("cc_v2_apps"),
};

function saveLocalActivity() {
  localStorage.setItem("cc_v2_saved", JSON.stringify(state.saved));
  localStorage.setItem("cc_v2_apps", JSON.stringify(state.applications));
}

function showToast(message) {
  const toast = $("toast");
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => toast.classList.remove("show"), 2600);
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

function statusClass(status) {
  const s = (status || "").toLowerCase();
  if (s.includes("closing")) return "closing";
  if (s.includes("closed")) return "closed";
  return "";
}

function isSaved(sector, id) {
  return state.saved.some((item) => item.job_sector === sector && item.job_id === id);
}

function renderLogo(logoVal, fallbackLetter, extraClass = "") {
  const val = String(logoVal || "").trim();
  if (val.startsWith("http://") || val.startsWith("https://")) {
    return `<div class="company-logo ${extraClass}"><img src="${esc(val)}" alt="Logo" onerror="this.remove()"></div>`;
  }
  const letter = esc((val || fallbackLetter || "C")[0].toUpperCase());
  return `<div class="company-logo ${extraClass}">${letter}</div>`;
}

// --- Fetch & Render Government Jobs ---

async function loadGovernmentJobs() {
  const params = new URLSearchParams({
    q: $("govSearchInput").value.trim(),
    category: state.govCategory,
    qualification: $("govQualFilter").value,
    sort: $("govSortFilter").value,
  });
  try {
    const data = await api(`/api/jobs/government?${params.toString()}`);
    state.govJobs = data.jobs || [];
    renderGovernmentJobs();
  } catch (err) {
    showToast(err.message);
  }
}

function renderGovernmentJobs() {
  const jobs = state.govJobs;
  $("govCount").textContent = jobs.length;
  $("govGrid").innerHTML = jobs
    .map((job) => {
      const saved = isSaved("gov", job.id);
      return `
      <article class="job-card">
        <div class="job-card-head">
          <div class="card-top-meta">
            ${renderLogo(job.organization, "G", "c4")}
            <span class="sector-badge gov">${esc(job.recruitment_category)}</span>
            <span class="status-badge ${statusClass(job.status)}">${esc(job.status)}</span>
          </div>
          <button class="save-btn ${saved ? "saved" : ""}" data-save-sector="gov" data-save-id="${job.id}" aria-label="Save ${esc(job.title)}" title="Save vacancy">${saved ? "♥" : "♡"}</button>
        </div>
        <h3>${esc(job.title)}</h3>
        <div class="company-name">${esc(job.organization)}</div>
        <div class="job-meta">
          <span>▤ ${esc(job.qualification)}</span>
          <span>✦ ${esc(job.total_vacancies)}</span>
          <span>⌖ ${esc(job.last_date ? "Last: " + job.last_date : job.location)}</span>
        </div>
        <div class="job-card-bottom">
          <span class="salary">${esc(job.salary_pay_scale || "Govt. Pay Scale")}</span>
          <button class="apply-link" data-open-sector="gov" data-open-id="${job.id}">View &amp; Apply →</button>
        </div>
      </article>`;
    })
    .join("");

  $("govEmptyState").classList.toggle("hidden", jobs.length !== 0);
  $("govGrid").classList.toggle("hidden", jobs.length === 0);
}

// --- Fetch & Render Private Jobs ---

async function loadPrivateJobs() {
  const params = new URLSearchParams({
    q: $("privSearchInput").value.trim(),
    category: state.privCategory,
    job_type: $("privTypeFilter").value,
    work_mode: $("privModeFilter").value,
    experience: $("privExpFilter").value,
    sort: $("privSortFilter").value,
  });
  try {
    const data = await api(`/api/jobs/private?${params.toString()}`);
    state.privJobs = data.jobs || [];
    renderPrivateJobs();
  } catch (err) {
    showToast(err.message);
  }
}

function renderPrivateJobs() {
  const jobs = state.privJobs;
  $("privCount").textContent = jobs.length;
  $("privGrid").innerHTML = jobs
    .map((job) => {
      const saved = isSaved("private", job.id);
      return `
      <article class="job-card">
        <div class="job-card-head">
          <div class="card-top-meta">
            ${renderLogo(job.company_logo, job.company_name, "c2")}
            <span class="sector-badge">${esc(job.source_platform)}</span>
            <span class="status-badge ${statusClass(job.status)}">${esc(job.status)}</span>
          </div>
          <button class="save-btn ${saved ? "saved" : ""}" data-save-sector="private" data-save-id="${job.id}" aria-label="Save ${esc(job.title)}" title="Save role">${saved ? "♥" : "♡"}</button>
        </div>
        <h3>${esc(job.title)}</h3>
        <div class="company-name">${esc(job.company_name)}</div>
        <div class="job-meta">
          <span>⌖ ${esc(job.location)}</span>
          <span>▤ ${esc(job.job_type)} · ${esc(job.work_mode)}</span>
          <span>★ ${esc(job.experience_required)}</span>
        </div>
        <div class="job-card-bottom">
          <span class="salary">${esc(job.salary_stipend || "As per company")}</span>
          <button class="apply-link" data-open-sector="private" data-open-id="${job.id}">View &amp; Apply →</button>
        </div>
      </article>`;
    })
    .join("");

  $("privEmptyState").classList.toggle("hidden", jobs.length !== 0);
  $("privGrid").classList.toggle("hidden", jobs.length === 0);
}

// --- Job Details & Official Redirect Modal ---

function detailItem(label, value) {
  return `<div class="detail-item"><small>${esc(label)}</small><strong>${esc(value || "Not specified")}</strong></div>`;
}

function openJobDetail(sector, id) {
  const list = sector === "gov" ? state.govJobs : state.privJobs;
  const job = list.find((j) => j.id === Number(id));
  if (!job) return;

  if (sector === "gov") {
    $("detailBadges").innerHTML = `
      <span class="sector-badge gov">Government · ${esc(job.recruitment_category)}</span>
      <span class="status-badge ${statusClass(job.status)}">${esc(job.status)}</span>`;
    $("detailTitle").textContent = job.title;
    $("detailSubtitle").textContent = `${job.organization}${job.department ? " · " + job.department : ""}`;
    $("detailBody").innerHTML = `
      <div class="detail-grid">
        ${detailItem("Post Name", job.post_name)}
        ${detailItem("Total Vacancies", job.total_vacancies)}
        ${detailItem("Educational Qualification", job.qualification)}
        ${detailItem("Age Limit", job.age_limit)}
        ${detailItem("Application Start Date", job.start_date)}
        ${detailItem("Last Date to Apply", job.last_date)}
        ${detailItem("Application Fee", job.application_fee)}
        ${detailItem("Salary / Pay Scale", job.salary_pay_scale)}
        ${detailItem("Selection Process", job.selection_process)}
        ${detailItem("Job Location", job.location)}
        ${detailItem("Source Website", job.source_website)}
        ${detailItem("Last Verified Date", job.last_verified_date)}
      </div>`;
    $("detailFooter").innerHTML = `
      <span class="sort-label">Official link verified on ${esc(job.last_verified_date)}</span>
      <div class="detail-actions">
        <a class="btn-secondary-link" href="${safeUrl(job.official_notification_url)}" target="_blank" rel="noopener noreferrer">Official Notification ↗</a>
        <a class="btn-apply-now" href="${safeUrl(job.official_apply_url)}" target="_blank" rel="noopener noreferrer" data-track-sector="gov" data-track-id="${job.id}">APPLY NOW ↗</a>
      </div>`;
  } else {
    $("detailBadges").innerHTML = `
      <span class="sector-badge">${esc(job.source_platform)} · ${esc(job.category)}</span>
      <span class="status-badge ${statusClass(job.status)}">${esc(job.status)}</span>`;
    $("detailTitle").textContent = job.title;
    $("detailSubtitle").textContent = `${job.company_name} · ${job.location} (${job.work_mode})`;
    $("detailBody").innerHTML = `
      <div class="detail-desc">${esc(job.description || "Visit the original job posting for full role responsibilities.")}</div>
      <div class="detail-grid">
        ${detailItem("Required Skills", job.skills)}
        ${detailItem("Educational Qualification", job.qualification)}
        ${detailItem("Experience Required", job.experience_required)}
        ${detailItem("Salary / Stipend", job.salary_stipend)}
        ${detailItem("Job Type", job.job_type)}
        ${detailItem("Work Mode", job.work_mode)}
        ${detailItem("Posted Date", job.posted_date)}
        ${detailItem("Application Deadline", job.deadline || "Open until filled")}
        ${detailItem("Source Platform", job.source_platform)}
        ${detailItem("Last Verified Date", job.last_verified_date)}
      </div>`;
    $("detailFooter").innerHTML = `
      <span class="sort-label">Verified on ${esc(job.last_verified_date)}</span>
      <div class="detail-actions">
        <a class="btn-apply-now" href="${safeUrl(job.original_posting_url)}" target="_blank" rel="noopener noreferrer" data-track-sector="private" data-track-id="${job.id}">APPLY NOW ↗</a>
      </div>`;
  }

  $("detailModal").classList.remove("hidden");
}

function closeDetailModal() {
  $("detailModal").classList.add("hidden");
}

// --- Saved & Application Tracking ---

async function toggleSave(sector, id) {
  const numId = Number(id);
  if (state.user) {
    try {
      const res = await api("/api/user/save", {
        method: "POST",
        body: JSON.stringify({ job_sector: sector, job_id: numId }),
      });
      await syncUserActivity();
      showToast(res.saved ? "Saved to your account." : "Removed from saved jobs.");
    } catch (err) {
      showToast(err.message);
    }
  } else {
    const exists = isSaved(sector, numId);
    state.saved = exists
      ? state.saved.filter((i) => !(i.job_sector === sector && i.job_id === numId))
      : [{ job_sector: sector, job_id: numId, created_at: new Date().toISOString() }, ...state.saved];
    saveLocalActivity();
    showToast(exists ? "Removed from saved jobs." : "Saved locally.");
  }
  renderGovernmentJobs();
  renderPrivateJobs();
  renderDashboard();
}

async function trackApply(sector, id) {
  const numId = Number(id);
  if (state.user) {
    api("/api/user/apply", {
      method: "POST",
      body: JSON.stringify({ job_sector: sector, job_id: numId }),
    })
      .then(syncUserActivity)
      .then(renderDashboard)
      .catch(() => {});
  } else {
    if (!state.applications.some((a) => a.job_sector === sector && a.job_id === numId)) {
      state.applications.unshift({
        job_sector: sector,
        job_id: numId,
        status: "Redirected to Official Portal",
        applied_at: new Date().toISOString(),
      });
      saveLocalActivity();
      renderDashboard();
    }
  }
  showToast("Opening official application portal...");
}

function findJob(sector, id) {
  const list = sector === "gov" ? state.govJobs : state.privJobs;
  return list.find((j) => j.id === Number(id));
}

function renderDashboard() {
  $("savedCount").textContent = state.saved.length;
  $("appliedCount").textContent = state.applications.length;
  $("activityCount").textContent = state.saved.length + state.applications.length;
  $("dashboardNote").textContent = state.user
    ? `Signed in as ${state.user.name} (${state.user.email}) — synced with database.`
    : "Guest mode: saved in this browser. Sign in to sync across devices.";

  const list = state.activeTab === "applications" ? state.applications : state.saved;
  if (!list.length) {
    $("activityList").innerHTML = `<div class="activity-empty">${
      state.activeTab === "applications"
        ? "No applications tracked yet. Click APPLY NOW on any verified role to get started."
        : "No saved jobs yet. Tap ♡ on any Government or Private listing."
    }</div>`;
    return;
  }

  $("activityList").innerHTML = list
    .map((item) => {
      const job = findJob(item.job_sector, item.job_id);
      if (!job) return "";
      const org = item.job_sector === "gov" ? job.organization : job.company_name;
      const loc = job.location || "India";
      const badge = item.job_sector === "gov" ? '<span class="sector-badge gov">Govt</span>' : '<span class="sector-badge">Private</span>';
      return `
      <div class="activity-row">
        ${renderLogo(item.job_sector === "gov" ? org : job.company_logo, org, item.job_sector === "gov" ? "c4" : "c2")}
        <div class="activity-info">
          <b>${esc(job.title)} ${badge}</b>
          <small>${esc(org)} · ${esc(loc)}</small>
        </div>
        <div class="activity-actions">
          <button class="apply-link" data-open-sector="${item.job_sector}" data-open-id="${job.id}">Details →</button>
          ${
            state.activeTab === "applications"
              ? `<span class="status-pill">${esc(item.status || "Tracked")}</span>`
              : `<button class="remove-btn" data-save-sector="${item.job_sector}" data-save-id="${job.id}" aria-label="Remove saved job">×</button>`
          }
        </div>
      </div>`;
    })
    .join("");
}

// --- Auth ---

async function syncUserActivity() {
  if (!state.user) return;
  const data = await api("/api/user/activity");
  state.saved = data.saved || [];
  state.applications = data.applications || [];
}

async function checkAuth() {
  try {
    const data = await api("/api/auth/me");
    state.user = data.user;
    if (state.user) await syncUserActivity();
  } catch {
    state.user = null;
  }
  updateAuthUI();
}

function updateAuthUI() {
  const isAdmin = state.user && state.user.role === "admin";
  $("adminNavBtn").classList.toggle("hidden", !isAdmin);
  $("authBtn").innerHTML = state.user
    ? `${esc(state.user.name.split(" ")[0])} · Sign out`
    : `Sign in <span>↗</span>`;
}

function openAuthModal(mode = "login") {
  state.authMode = mode;
  document.querySelectorAll("[data-auth-mode]").forEach((b) => b.classList.toggle("active", b.dataset.authMode === mode));
  $("authNameWrap").classList.toggle("hidden", mode !== "register");
  $("authName").required = mode === "register";
  $("authModalTitle").textContent = mode === "register" ? "Create account" : "Sign in";
  $("authSubmitBtn").innerHTML = mode === "register" ? "Create account <span>→</span>" : "Sign in <span>→</span>";
  $("authModal").classList.remove("hidden");
}

// --- Admin Panel ---

function renderAdminManageList() {
  const govRows = state.govJobs.map((j) => ({ sector: "government", label: "Govt", ...j }));
  const privRows = state.privJobs.map((j) => ({ sector: "private", label: "Private", ...j }));
  const all = [...govRows, ...privRows];
  $("adminListings").innerHTML = all
    .map(
      (j) => `
    <div class="admin-row">
      <div class="admin-row-info">
        <b>[${j.label}] ${esc(j.title)}</b>
        <small>${esc(j.organization || j.company_name)} · Verified: ${esc(j.last_verified_date)}</small>
      </div>
      <div class="admin-row-actions">
        <select data-admin-status="${j.sector}:${j.id}">
          <option ${j.status === "Open" ? "selected" : ""}>Open</option>
          <option ${j.status === "Closing Soon" ? "selected" : ""}>Closing Soon</option>
          <option ${j.status === "Closed" ? "selected" : ""}>Closed</option>
        </select>
        <button type="button" class="remove-btn" data-admin-del="${j.sector}:${j.id}" title="Delete listing">×</button>
      </div>
    </div>`
    )
    .join("");
}

async function inspectUrlInto(urlInputId, formId) {
  const url = $(urlInputId).value.trim();
  if (!url) return showToast("Paste a public URL first.");
  try {
    const info = await api("/api/admin/inspect-url", { method: "POST", body: JSON.stringify({ url }) });
    const form = $(formId);
    if (info.title && !form.elements.title.value) form.elements.title.value = info.title;
    if (info.description && form.elements.description && !form.elements.description.value) {
      form.elements.description.value = info.description;
    }
    showToast("Previewed public page title.");
  } catch (err) {
    showToast(err.message);
  }
}

// --- Event Listeners ---

document.addEventListener("click", (e) => {
  const saveBtn = e.target.closest("[data-save-sector]");
  if (saveBtn) return toggleSave(saveBtn.dataset.saveSector, saveBtn.dataset.saveId);

  const openBtn = e.target.closest("[data-open-sector]");
  if (openBtn) return openJobDetail(openBtn.dataset.openSector, openBtn.dataset.openId);

  const trackLink = e.target.closest("[data-track-sector]");
  if (trackLink) return trackApply(trackLink.dataset.trackSector, trackLink.dataset.trackId);
});

$("govSearchBtn").addEventListener("click", loadGovernmentJobs);
$("govSearchInput").addEventListener("input", loadGovernmentJobs);
$("govQualFilter").addEventListener("change", loadGovernmentJobs);
$("govSortFilter").addEventListener("change", loadGovernmentJobs);
$("govChips").addEventListener("click", (e) => {
  const chip = e.target.closest(".chip");
  if (!chip) return;
  state.govCategory = chip.dataset.category;
  $("govChips").querySelectorAll(".chip").forEach((c) => c.classList.toggle("selected", c === chip));
  loadGovernmentJobs();
});
$("govClearBtn").addEventListener("click", () => {
  $("govSearchInput").value = "";
  $("govQualFilter").value = "";
  $("govSortFilter").value = "latest";
  state.govCategory = "All";
  $("govChips").querySelectorAll(".chip").forEach((c) => c.classList.toggle("selected", c.dataset.category === "All"));
  loadGovernmentJobs();
});

$("privSearchInput").addEventListener("input", loadPrivateJobs);
$("privTypeFilter").addEventListener("change", loadPrivateJobs);
$("privModeFilter").addEventListener("change", loadPrivateJobs);
$("privExpFilter").addEventListener("change", loadPrivateJobs);
$("privSortFilter").addEventListener("change", loadPrivateJobs);
$("privChips").addEventListener("click", (e) => {
  const chip = e.target.closest(".chip");
  if (!chip) return;
  state.privCategory = chip.dataset.category;
  $("privChips").querySelectorAll(".chip").forEach((c) => c.classList.toggle("selected", c === chip));
  loadPrivateJobs();
});
$("privClearBtn").addEventListener("click", () => {
  $("privSearchInput").value = "";
  $("privTypeFilter").value = "";
  $("privModeFilter").value = "";
  $("privExpFilter").value = "";
  $("privSortFilter").value = "latest";
  state.privCategory = "All";
  $("privChips").querySelectorAll(".chip").forEach((c) => c.classList.toggle("selected", c.dataset.category === "All"));
  loadPrivateJobs();
});

document.querySelectorAll(".activity-tab").forEach((btn) =>
  btn.addEventListener("click", () => {
    state.activeTab = btn.dataset.tab;
    document.querySelectorAll(".activity-tab").forEach((b) => b.classList.toggle("active", b === btn));
    renderDashboard();
  })
);

$("closeDetailModal").addEventListener("click", closeDetailModal);
$("detailModal").addEventListener("click", (e) => {
  if (e.target === $("detailModal")) closeDetailModal();
});

$("authBtn").addEventListener("click", async () => {
  if (state.user) {
    await api("/api/auth/logout", { method: "POST" });
    state.user = null;
    state.saved = readStore("cc_v2_saved");
    state.applications = readStore("cc_v2_apps");
    updateAuthUI();
    renderGovernmentJobs();
    renderPrivateJobs();
    renderDashboard();
    showToast("Signed out.");
  } else {
    openAuthModal("login");
  }
});

$("closeAuthModal").addEventListener("click", () => $("authModal").classList.add("hidden"));
$("authModal").addEventListener("click", (e) => {
  if (e.target === $("authModal")) $("authModal").classList.add("hidden");
});
document.querySelectorAll("[data-auth-mode]").forEach((btn) =>
  btn.addEventListener("click", () => openAuthModal(btn.dataset.authMode))
);

$("authForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const endpoint = state.authMode === "register" ? "/api/auth/register" : "/api/auth/login";
    const payload = {
      name: $("authName").value.trim(),
      email: $("authEmail").value.trim(),
      password: $("authPassword").value,
    };
    const data = await api(endpoint, { method: "POST", body: JSON.stringify(payload) });
    state.user = data.user;
    await syncUserActivity();
    updateAuthUI();
    renderGovernmentJobs();
    renderPrivateJobs();
    renderDashboard();
    $("authModal").classList.add("hidden");
    $("authForm").reset();
    showToast(`Welcome, ${state.user.name}!`);
  } catch (err) {
    showToast(err.message);
  }
});

$("adminNavBtn").addEventListener("click", () => {
  renderAdminManageList();
  $("adminModal").classList.remove("hidden");
});
$("closeAdminModal").addEventListener("click", () => $("adminModal").classList.add("hidden"));
$("adminModal").addEventListener("click", (e) => {
  if (e.target === $("adminModal")) $("adminModal").classList.add("hidden");
});

document.querySelectorAll("[data-admin-tab]").forEach((btn) =>
  btn.addEventListener("click", () => {
    const tab = btn.dataset.adminTab;
    document.querySelectorAll("[data-admin-tab]").forEach((b) => b.classList.toggle("active", b === btn));
    $("adminGovForm").classList.toggle("hidden", tab !== "gov");
    $("adminPrivForm").classList.toggle("hidden", tab !== "priv");
    $("adminManagePanel").classList.toggle("hidden", tab !== "manage");
    if (tab === "manage") renderAdminManageList();
  })
);

$("govInspectBtn").addEventListener("click", () => inspectUrlInto("govInspectUrl", "adminGovForm"));
$("privInspectBtn").addEventListener("click", () => inspectUrlInto("privInspectUrl", "adminPrivForm"));

$("syncPrivateBtn").addEventListener("click", async () => {
  $("syncStatusText").textContent = "Syncing permitted feeds...";
  try {
    const res = await api("/api/admin/sync-private", { method: "POST" });
    $("syncStatusText").textContent = `${res.summary} (Added ${res.added})`;
    await loadPrivateJobs();
    renderAdminManageList();
    showToast(`Synced ${res.added} new private listings.`);
  } catch (err) {
    $("syncStatusText").textContent = err.message;
  }
});

$("adminGovForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = Object.fromEntries(new FormData(e.target).entries());
  try {
    await api("/api/admin/jobs/government", { method: "POST", body: JSON.stringify(payload) });
    e.target.reset();
    await loadGovernmentJobs();
    showToast("Verified government vacancy published!");
  } catch (err) {
    showToast(err.message);
  }
});

$("adminPrivForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = Object.fromEntries(new FormData(e.target).entries());
  try {
    await api("/api/admin/jobs/private", { method: "POST", body: JSON.stringify(payload) });
    e.target.reset();
    await loadPrivateJobs();
    showToast("Verified private job published!");
  } catch (err) {
    showToast(err.message);
  }
});

$("adminListings").addEventListener("change", async (e) => {
  const sel = e.target.closest("[data-admin-status]");
  if (!sel) return;
  const [sector, id] = sel.dataset.adminStatus.split(":");
  try {
    await api(`/api/admin/jobs/${sector}/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status: sel.value }),
    });
    await Promise.all([loadGovernmentJobs(), loadPrivateJobs()]);
    showToast("Status updated.");
  } catch (err) {
    showToast(err.message);
  }
});

$("adminListings").addEventListener("click", async (e) => {
  const del = e.target.closest("[data-admin-del]");
  if (!del) return;
  const [sector, id] = del.dataset.adminDel.split(":");
  try {
    await api(`/api/admin/jobs/${sector}/${id}`, { method: "DELETE" });
    await Promise.all([loadGovernmentJobs(), loadPrivateJobs()]);
    renderAdminManageList();
    showToast("Listing deleted.");
  } catch (err) {
    showToast(err.message);
  }
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    closeDetailModal();
    $("authModal").classList.add("hidden");
    $("adminModal").classList.add("hidden");
  }
});

$("menuToggle").addEventListener("click", () => $("mainNav").classList.toggle("open"));
document.querySelectorAll("#mainNav a").forEach((link) =>
  link.addEventListener("click", () => $("mainNav").classList.remove("open"))
);

// --- Initial Boot ---
(async function init() {
  await checkAuth();
  await Promise.all([loadGovernmentJobs(), loadPrivateJobs()]);
  renderDashboard();
})();
