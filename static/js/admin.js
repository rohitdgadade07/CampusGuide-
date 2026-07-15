/**
 * admin.js — CampusGuide Admin Dashboard
 * ==========================================
 * Features:
 *  - Section navigation (SPA-style)
 *  - PDF drag-and-drop upload with progress
 *  - Delete document with confirmation modal
 *  - Rebuild knowledge base
 *  - Test AI connection
 *  - Live stats refresh
 *  - Mobile sidebar toggle
 *  - Toast notifications
 */

(function () {
  "use strict";

  /* ── Section navigation ───────────────────────────────── */
  const sections = ["dashboard", "upload", "documents", "settings"];

  window.showSection = function (name) {
    sections.forEach((s) => {
      const sec = document.getElementById("sec-" + s);
      if (sec) sec.classList.toggle("d-none", s !== name);
    });
    document.querySelectorAll(".cg-admin-link").forEach((link) => {
      link.classList.toggle("active", link.dataset.section === name);
    });
    const titles = {
      dashboard: "Dashboard",
      upload:    "Upload Documents",
      documents: "Manage Documents",
      settings:  "AI Settings",
    };
    const pt = document.getElementById("pageTitle");
    if (pt) pt.textContent = titles[name] || name;
  };

  document.querySelectorAll(".cg-admin-link[data-section]").forEach((link) => {
    link.addEventListener("click", (e) => {
      e.preventDefault();
      showSection(link.dataset.section);
    });
  });

  /* ── Mobile sidebar ───────────────────────────────────── */
  const adminSidebar = document.getElementById("adminSidebar");
  const adminOverlay = document.getElementById("adminOverlay");

  document.getElementById("openSidebarAdmin")?.addEventListener("click", () => {
    adminSidebar?.classList.add("open");
    adminOverlay?.classList.add("active");
  });
  document.getElementById("closeSidebarAdmin")?.addEventListener("click", closeSidebar);
  adminOverlay?.addEventListener("click", closeSidebar);

  function closeSidebar() {
    adminSidebar?.classList.remove("open");
    adminOverlay?.classList.remove("active");
  }

  /* ── Toast helper ─────────────────────────────────────── */
  function showToast(message, type = "success") {
    const toastEl = document.getElementById("adminToast");
    const toastMsg = document.getElementById("toastMsg");
    if (!toastEl || !toastMsg) return;
    toastEl.className = `toast align-items-center text-white border-0 bg-${type === "success" ? "success" : type === "warning" ? "warning text-dark" : "danger"}`;
    toastMsg.textContent = message;
    const t = new bootstrap.Toast(toastEl, { delay: 3500 });
    t.show();
  }

  /* ── File upload ──────────────────────────────────────── */
  const dropZone       = document.getElementById("dropZone");
  const fileInput      = document.getElementById("pdfFileInput");
  const browseBtn      = document.getElementById("browseBtn");
  const uploadBtn      = document.getElementById("uploadBtn");
  const uploadProgress = document.getElementById("uploadProgress");
  const uploadResult   = document.getElementById("uploadResult");
  const fileNameLabel  = document.getElementById("selectedFileName");

  let selectedFile = null;

  browseBtn?.addEventListener("click", () => fileInput?.click());

  fileInput?.addEventListener("change", () => {
    if (fileInput.files[0]) selectFile(fileInput.files[0]);
  });

  // Drag & drop
  dropZone?.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropZone.classList.add("drag-over");
  });
  dropZone?.addEventListener("dragleave", () => dropZone.classList.remove("drag-over"));
  dropZone?.addEventListener("drop", (e) => {
    e.preventDefault();
    dropZone.classList.remove("drag-over");
    const f = e.dataTransfer.files[0];
    if (f && f.type === "application/pdf") selectFile(f);
    else showToast("Please drop a PDF file.", "danger");
  });
  dropZone?.addEventListener("click", (e) => {
    if (e.target !== browseBtn) fileInput?.click();
  });

  function selectFile(file) {
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      showToast("Only PDF files are accepted.", "danger");
      return;
    }
    selectedFile = file;
    if (fileNameLabel) {
      fileNameLabel.textContent = `📄 ${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
    }
    if (uploadBtn) uploadBtn.disabled = false;
    if (uploadResult) uploadResult.classList.add("d-none");
  }

  uploadBtn?.addEventListener("click", async () => {
    if (!selectedFile) return;

    uploadBtn.disabled = true;
    uploadProgress?.classList.remove("d-none");
    if (uploadResult) uploadResult.classList.add("d-none");

    const form = new FormData();
    form.append("file", selectedFile);
    form.append("category", document.getElementById("docCategory")?.value || "Other");
    form.append("description", document.getElementById("docDescription")?.value || "");

    try {
      const resp = await fetch("/admin/upload", { method: "POST", body: form });
      const data = await resp.json();
      uploadProgress?.classList.add("d-none");
      if (uploadResult) {
        uploadResult.classList.remove("d-none");
        uploadResult.className = `alert ${data.success ? "alert-success" : "alert-danger"} d-block`;
        uploadResult.innerHTML = data.success
          ? `<i class="bi bi-check-circle-fill me-2"></i>${data.message}`
          : `<i class="bi bi-exclamation-circle-fill me-2"></i>${data.error}`;
      }
      if (data.success) {
        showToast(data.message, "success");
        selectedFile = null;
        if (fileNameLabel) fileNameLabel.textContent = "No file selected";
        if (fileInput)     fileInput.value = "";
        // Refresh stats
        refreshStats();
      }
    } catch (err) {
      uploadProgress?.classList.add("d-none");
      if (uploadResult) {
        uploadResult.classList.remove("d-none");
        uploadResult.className = "alert alert-danger d-block";
        uploadResult.textContent = "Upload failed. Please try again.";
      }
    } finally {
      uploadBtn.disabled = false;
    }
  });

  /* ── Delete document ──────────────────────────────────── */
  let pendingDeleteFilename = null;
  const deleteModal    = new bootstrap.Modal(document.getElementById("deleteModal"));
  const deleteFilename = document.getElementById("deleteFilename");

  window.deleteDoc = function (filename) {
    pendingDeleteFilename = filename;
    if (deleteFilename) deleteFilename.textContent = filename;
    deleteModal.show();
  };

  document.getElementById("confirmDeleteBtn")?.addEventListener("click", async () => {
    if (!pendingDeleteFilename) return;
    deleteModal.hide();

    try {
      const resp = await fetch("/admin/delete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename: pendingDeleteFilename }),
      });
      const data = await resp.json();
      if (data.success) {
        showToast(data.message, "success");
        // Remove row from both tables
        removeDocRow(pendingDeleteFilename);
        refreshStats();
      } else {
        showToast(data.error || "Delete failed.", "danger");
      }
    } catch (err) {
      showToast("Network error. Please try again.", "danger");
    } finally {
      pendingDeleteFilename = null;
    }
  });

  function removeDocRow(filename) {
    document.querySelectorAll("#docsTable tr, #dashDocTable tr").forEach((row) => {
      if (row.textContent.includes(filename)) row.remove();
    });
  }

  /* ── Rebuild knowledge base ───────────────────────────── */
  const rebuildModal    = new bootstrap.Modal(document.getElementById("rebuildModal"));
  const rebuildBtns     = [
    document.getElementById("rebuildBtn"),
    document.getElementById("rebuildBtnSettings"),
  ];

  rebuildBtns.forEach((btn) => btn?.addEventListener("click", () => rebuildModal.show()));

  document.getElementById("confirmRebuildBtn")?.addEventListener("click", async () => {
    rebuildModal.hide();
    showToast("Rebuilding knowledge base… this may take a minute.", "warning");

    const btn = document.getElementById("confirmRebuildBtn");
    if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Rebuilding…'; }

    try {
      const resp = await fetch("/admin/rebuild", { method: "POST" });
      const data = await resp.json();
      showToast(data.message, data.success ? "success" : "danger");
      refreshStats();
    } catch (err) {
      showToast("Rebuild failed. Check server logs.", "danger");
    } finally {
      if (btn) { btn.disabled = false; btn.innerHTML = '<i class="bi bi-arrow-clockwise me-1"></i>Yes, Rebuild'; }
    }
  });

  /* ── Test AI connection ───────────────────────────────── */
  async function testAI(resultEl) {
    if (resultEl) {
      resultEl.classList.remove("d-none");
      resultEl.innerHTML = '<div class="alert alert-info"><span class="spinner-border spinner-border-sm me-2"></span>Testing connection…</div>';
    }
    try {
      const resp = await fetch("/admin/test-ai");
      const data = await resp.json();
      const ok = data.status === "ok";
      if (resultEl) {
        resultEl.innerHTML = `<div class="alert ${ok ? "alert-success" : "alert-danger"}">
          <i class="bi ${ok ? "bi-check-circle-fill" : "bi-exclamation-circle-fill"} me-2"></i>
          ${ok ? "IBM Watsonx.ai connected successfully." : "Connection failed: " + (data.message || "Unknown error")}
        </div>`;
      }
      showToast(ok ? "AI connection OK!" : "AI connection failed.", ok ? "success" : "danger");
    } catch (err) {
      if (resultEl) {
        resultEl.innerHTML = `<div class="alert alert-danger"><i class="bi bi-exclamation-circle-fill me-2"></i>Network error.</div>`;
      }
    }
  }

  document.getElementById("testAiBtn")?.addEventListener("click", () => {
    testAI(document.getElementById("aiTestResult"));
  });
  document.getElementById("testAiBtnSettings")?.addEventListener("click", () => {
    testAI(document.getElementById("settingsTestResult"));
  });

  /* ── Refresh stats ────────────────────────────────────── */
  async function refreshStats() {
    try {
      const resp = await fetch("/admin/stats");
      const data = await resp.json();

      const sd = document.getElementById("statDocs");
      const sc = document.getElementById("statChunks");
      const sds = document.getElementById("settingsDocs");
      const scs = document.getElementById("settingsChunks");

      if (sd)  sd.textContent  = data.total_documents ?? "—";
      if (sc)  sc.textContent  = data.total_chunks ?? "—";
      if (sds) sds.textContent = data.total_documents ?? "—";
      if (scs) scs.textContent = data.total_chunks ?? "—";
    } catch (_) { /* ignore */ }
  }

  document.getElementById("refreshDocsBtn")?.addEventListener("click", refreshStats);
})();
