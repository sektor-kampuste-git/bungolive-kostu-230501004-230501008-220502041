const gallery = document.querySelector(".thread-gallery");
if (gallery) {
  const track = gallery.querySelector(".carousel-track");
  const positionKey = "bungolive-thread-photo:" + window.location.pathname;
  setupCarousel(gallery);
  try {
    const index = Number(sessionStorage.getItem(positionKey));
    if (Number.isInteger(index) && index > 0 && index < track.children.length) {
      track.scrollLeft = track.clientWidth * index;
    }
    track.addEventListener("scroll", () => {
      if (track.clientWidth) {
        sessionStorage.setItem(positionKey, String(Math.round(track.scrollLeft / track.clientWidth)));
      }
    }, { passive: true });
  } catch {
    // The gallery can still be used without browser storage.
  }
}

const historyPanel = document.querySelector('[data-thread-history]');
function scrollToLatest() {
  const transcript = historyPanel?.querySelector('.thread-events');
  if (transcript) transcript.scrollTop = transcript.scrollHeight;
}
scrollToLatest();

const compose = document.querySelector('.thread-compose');
const composeError = document.querySelector('[data-compose-error]');
if (compose) {
  const input = compose.elements.message;
  const send = compose.querySelector('button[type="submit"]');
  compose.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (send.disabled) return;
    const data = new FormData(compose);
    send.disabled = true;
    input.readOnly = true;
    composeError.hidden = true;
    try {
      const response = await fetch(compose.action, { method: 'POST', body: data });
      const page = new DOMParser().parseFromString(await response.text(), 'text/html');
      if (!response.ok) {
        throw new Error(page.querySelector('[data-compose-error]:not([hidden])')?.textContent
          || 'Mesaj gönderilemedi. Tekrar dene.');
      }
      const nextHistory = page.querySelector('[data-thread-history]');
      const nextForm = page.querySelector('.thread-compose');
      if (!nextHistory || !nextForm) throw new Error('Oturumunu kontrol edip tekrar dene.');
      const previousTop = window.scrollY;
      if (response.redirected && new URL(response.url).pathname !== window.location.pathname) {
        window.history.replaceState(null, '', response.url);
      }
      compose.action = nextForm.getAttribute('action');
      compose.elements.message_id.value = nextForm.elements.message_id.value;
      input.value = '';
      historyPanel.replaceChildren(...nextHistory.children);
      scrollToLatest();
      window.scrollTo({ top: previousTop, behavior: 'instant' });
    } catch (error) {
      composeError.textContent = error.message;
      composeError.hidden = false;
    } finally {
      input.readOnly = false;
      send.disabled = false;
      input.focus({ preventScroll: true });
    }
  });
}
