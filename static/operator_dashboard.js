const trigger = document.querySelector("#new-listing-trigger");
const editor = document.querySelector("#new-listing-dialog");
const form = editor.querySelector("form");
const submitButton = form.querySelector('button[type="submit"]');
const submitLabel = submitButton.textContent;
const closeButton = document.querySelector("#new-listing-close");
const error = document.querySelector("#new-listing-error");
const notice = document.querySelector("#new-listing-notice");
let saving = false;

const actionDialog = document.querySelector("#operator-action-dialog");
const actionTitle = document.querySelector("#operator-action-title");
const actionContent = actionDialog.querySelector(".operator-action-content");
const actionError = actionDialog.querySelector(".operator-action-error");
const actionClose = actionDialog.querySelector(".dialog-close");
let actionUrl;
let actionBusy = false;

document.querySelector("#dashboard-month")?.addEventListener("change", (event) => {
  event.target.form.requestSubmit();
});

async function refreshDashboard() {
  const updated = await fetch(window.location.href, { cache: "no-store" });
  if (!updated.ok || updated.redirected) throw new Error();
  const page = new DOMParser().parseFromString(await updated.text(), "text/html");
  for (const selector of [".dashboard-listing-grid", ".operator-overview", ".dashboard-account"]) {
    const current = document.querySelector(selector);
    if (!current) continue;
    const replacement = page.querySelector(selector);
    if (!replacement) throw new Error();
    current.replaceWith(replacement);
  }
}

async function loadAction(url, options = {}) {
  actionBusy = true;
  actionClose.disabled = true;
  actionError.hidden = true;
  try {
    const response = await fetch(url, options);
    if (new URL(response.url).pathname.endsWith("/giris")) {
      throw new Error("Oturumun sona erdi. Paneli yenileyip tekrar giriş yap.");
    }
    if (response.status === 413) throw new Error("Yüklenen fotoğraflar izin verilen boyutu aşıyor.");
    if (!response.ok && response.status !== 400) throw new Error("İşlem tamamlanamadı. Tekrar dene.");
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    const main = page.querySelector("main");
    const heading = main?.querySelector("h1");
    if (!heading) throw new Error("İşlem açılmadı. Paneli yenileyip tekrar dene.");
    if (response.status === 400 && options.method === "POST") {
      throw new Error(main.querySelector('[role="alert"]')?.textContent || "Alanları kontrol edip tekrar dene.");
    }
    actionUrl = response.url;
    actionTitle.textContent = heading.textContent;
    heading.remove();
    actionContent.replaceChildren(...main.children);
    setupOperatorEditors(actionContent);
    actionDialog.scrollTop = 0;
    if (options.method === "POST") {
      try {
        await refreshDashboard();
      } catch {
        actionError.textContent = "Değişiklik kaydedildi. Panelde görmek için sayfayı yenile.";
        actionError.hidden = false;
      }
    }
  } catch (problem) {
    actionError.textContent = problem.message;
    actionError.hidden = false;
    actionDialog.scrollTop = 0;
  } finally {
    actionBusy = false;
    actionClose.disabled = false;
  }
}

document.addEventListener("click", (event) => {
  const link = event.target.closest("[data-panel-dialog]");
  if (!link || actionDialog.open || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  link.closest("details")?.removeAttribute("open");
  actionTitle.textContent = link.textContent;
  actionContent.textContent = "Yükleniyor…";
  actionDialog.showModal();
  loadAction(link.href);
});
actionClose.addEventListener("click", () => actionDialog.close());
actionDialog.addEventListener("cancel", (event) => {
  if (actionBusy) event.preventDefault();
});
actionDialog.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (actionBusy) return;
  const actionForm = event.target;
  const url = new URL(actionForm.getAttribute("action") || actionUrl, actionUrl);
  const data = new FormData(actionForm);
  const submit = event.submitter;
  if (submit) submit.disabled = true;
  if (actionForm.method === "get") {
    url.search = new URLSearchParams(data).toString();
    await loadAction(url);
  } else {
    await loadAction(url, { method: "POST", body: data });
  }
  if (submit) submit.disabled = false;
});

trigger?.addEventListener("click", (event) => {
  event.preventDefault();
  editor.showModal();
});
closeButton.addEventListener("click", () => editor.close());
editor.addEventListener("cancel", (event) => {
  if (saving) event.preventDefault();
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (saving) return;
  error.hidden = true;
  notice.hidden = true;
  saving = true;
  submitButton.disabled = true;
  closeButton.disabled = true;
  submitButton.textContent = "Gönderiliyor…";
  try {
    const response = await fetch(form.action, {
      method: "POST",
      headers: { Accept: "application/json" },
      body: new FormData(form),
    });
    if (response.redirected) throw new Error("Oturumun sona erdi. Paneli yenileyip tekrar giriş yap.");
    if (response.status === 413) throw new Error("En fazla dört fotoğraf yükle. Her dosya 3 MB veya daha küçük olmalı.");
    const data = response.headers.get("Content-Type")?.includes("application/json") && await response.json();
    if (!response.ok || !data) throw new Error(data?.error || "İlan gönderilemedi. Tekrar dene.");

    form.reset();
    editor.close();
    notice.textContent = data.message;
    notice.hidden = false;
    try {
      await refreshDashboard();
    } catch {
      notice.textContent += " Listeyi görmek için sayfayı yenile.";
    }
  } catch (problem) {
    error.textContent = problem.message;
    error.hidden = false;
    editor.scrollTop = 0;
  } finally {
    saving = false;
    submitButton.disabled = false;
    closeButton.disabled = false;
    submitButton.textContent = submitLabel;
  }
});
