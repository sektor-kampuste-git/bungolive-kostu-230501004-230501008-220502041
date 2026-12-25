const unreadLinks = Array.from(document.querySelectorAll("[data-unread-url]"));
let checkingUnreadMessages = false;

async function updateUnreadLink(link) {
  try {
    const response = await fetch(link.dataset.unreadUrl, { cache: "no-store" });
    if (!response.ok || response.redirected) return;
    const { unread, count } = await response.json();
    link.querySelector("[data-unread-dot]").hidden = !unread;
    const badge = link.querySelector("[data-unread-count]");
    if (badge) {
      badge.textContent = String(count);
      badge.hidden = !unread;
    }
    if (unread) {
      const description = badge ? `${count} okunmamış mesaj` : link.dataset.unreadDescription || "okunmamış mesaj var";
      link.setAttribute("aria-label", (link.dataset.unreadName || "Mesajlar") + ", " + description);
    } else {
      link.removeAttribute("aria-label");
    }
  } catch {
    // Keep the last indicator until the connection recovers.
  }
}

async function refreshUnreadMessages() {
  if (document.hidden || checkingUnreadMessages) return;
  checkingUnreadMessages = true;
  try {
    await Promise.all(unreadLinks.map(updateUnreadLink));
  } finally {
    checkingUnreadMessages = false;
  }
}

if (unreadLinks.length) {
  window.setInterval(refreshUnreadMessages, 10000);
  window.addEventListener("pageshow", refreshUnreadMessages);
  document.addEventListener("visibilitychange", refreshUnreadMessages);
}
