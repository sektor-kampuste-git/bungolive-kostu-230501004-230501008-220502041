const trigger = document.querySelector("#new-listing-trigger");
const editor = document.querySelector("#new-listing-dialog");
const form = editor.querySelector("form");
const submitButton = form.querySelector('button[type="submit"]');
const closeButton = document.querySelector("#new-listing-close");
const error = document.querySelector("#new-listing-error");
const notice = document.querySelector("#new-listing-notice");
let saving = false;

trigger.addEventListener("click", (event) => {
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
      const updated = await fetch(window.location.href, { cache: "no-store" });
      if (!updated.ok || updated.redirected) throw new Error();
      const page = new DOMParser().parseFromString(await updated.text(), "text/html");
      for (const selector of [".dashboard-listing-grid", ".operator-overview"]) {
        const replacement = page.querySelector(selector);
        const current = document.querySelector(selector);
        if (current && !replacement) throw new Error();
        if (current) current.replaceWith(replacement);
      }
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
    submitButton.textContent = "İncelemeye gönder";
  }
});
