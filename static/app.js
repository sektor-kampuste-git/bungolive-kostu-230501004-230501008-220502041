const filters = document.querySelector("#filters");
const assistant = document.querySelector("#ai-search");
const listingGrid = document.querySelector("#listings");
const status = document.querySelector("#status");
const searchNotice = document.querySelector("#search-notice");
const resultsTitle = document.querySelector("#results-title");
const activeFilters = document.querySelector("#active-filters");
const accountMenu = document.querySelector(".homepage-account");
const comparison = document.querySelector("#comparison");
const comparisonTable = document.querySelector("#comparison-table");
const comparisonControls = document.querySelector("#comparison-controls");
const comparisonCount = document.querySelector("#comparison-count");
const comparisonOpen = document.querySelector("#comparison-open");
const comparisonDifferences = document.querySelector("#comparison-differences");
const comparisonEmpty = document.querySelector("#comparison-empty");
const favoritesToggle = document.querySelector("#favorites");
const listingSort = document.querySelector("#listing-sort");
const listingDialog = document.querySelector("#listing-dialog");
const detailPhotos = document.querySelector("#listing-detail-photos");
const detailReserve = document.querySelector("#listing-detail-reserve");
const detailReviews = document.querySelector("#listing-detail-reviews");
const detailReviewStatus = document.querySelector("#listing-detail-review-status");
const detailWriteReview = document.querySelector("#listing-detail-write-review");
const reservationDialog = document.querySelector("#reservation-dialog");
const reservationForm = document.querySelector("#reservation-form");
const reservationFields = document.querySelector("#reservation-fields");
const reservationIntroduction = document.querySelector("#reservation-introduction");
const reservationUnavailable = document.querySelector("#reservation-unavailable");
const reservationStatus = document.querySelector("#reservation-status");
const reservationAuthNotice = document.querySelector("#reservation-auth-notice");
const reservationRequestsLink = document.querySelector("#reservation-requests-link");
const reservationMessage = reservationForm.elements.message;
const guestCsrf = document.querySelector('meta[name="guest-csrf"]')?.content;
const priceCalendarButton = document.querySelector("#price-calendar-open");
const confirmButton = reservationForm.elements.confirm;
const selected = new Map();
const favorites = new Set();
const favoritesKey = "bungolive-favorites";
const reservationDraftKey = "bungolive-reservation-draft";
try {
  const saved = JSON.parse(localStorage.getItem(favoritesKey) || "[]");
  if (Array.isArray(saved)) saved.forEach((id) => favorites.add(id));
} catch {
  // The current page can still track favorites if storage is unavailable.
}
const money = new Intl.NumberFormat("tr-TR", {
  style: "currency", currency: "TRY", maximumFractionDigits: 0,
});
const calendarDate = new Intl.DateTimeFormat("tr-TR", { dateStyle: "medium", timeZone: "UTC" });
const features = JSON.parse(document.querySelector("#amenities-data").textContent);
let currentRequest;
let currentListings;
let favoriteListings = [];
let appliedFilters = new URLSearchParams();
let reservation;
let inspectedListing;
let reviewRequest;
let quoteTimer;
let quoteRequest;

if (accountMenu) {
  document.addEventListener("click", (event) => {
    if (accountMenu.open && !accountMenu.contains(event.target)) accountMenu.open = false;
  });
  accountMenu.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !accountMenu.open) return;
    accountMenu.open = false;
    accountMenu.querySelector("summary").focus();
  });
}

setupCarousel(document.querySelector(".hero[data-carousel]"));
const resetGallery = setupCarousel(document.querySelector(".detail-gallery"));

function element(tag, content, className) {
  const node = document.createElement(tag);
  node.textContent = content;
  if (className) node.className = className;
  return node;
}

function priceLabel(item) {
  if (!item.nights) return "Gecelik fiyat " + money.format(item.nightly_price);
  return item.total_price === null
    ? "Toplam fiyat eksik"
    : money.format(item.total_price) + " / " + item.nights + " gece";
}

function listingPhotos(item) {
  if (item.photos.length) return item.photos.map((src, index) => [src, "Fotoğraf " + (index + 1)]);
  if (!item.demo_photos) return [];
  const base = "/static/images/cabin-" + item.id;
  return [[base + ".webp", "Temsili dış görünüm"], [base + "-interior.webp", "Temsili iç mekân"]];
}

async function loadListingReviews(item) {
  reviewRequest?.abort();
  const pending = new AbortController();
  reviewRequest = pending;
  detailReviews.replaceChildren();
  detailWriteReview.hidden = true;
  detailWriteReview.removeAttribute("href");
  detailReviewStatus.textContent = "Yorumlar yükleniyor…";
  try {
    const response = await fetch(item.reviews_url, { signal: pending.signal });
    if (!response.ok) throw new Error("Yorumlar alınamadı.");
    const { reviews, review_url } = await response.json();
    if (pending !== reviewRequest || !listingDialog.open) return;
    detailReviewStatus.textContent = reviews.length ? "" : "Bu ilan için henüz yorum yok.";
    if (review_url) {
      detailWriteReview.href = review_url;
      detailWriteReview.hidden = false;
    }
    detailReviews.replaceChildren(...reviews.map((review) => {
      const row = element("li", "");
      const heading = element("div", "");
      const date = element("time", calendarDate.format(new Date(review.date)));
      date.dateTime = review.date;
      heading.append(element("strong", review.author), date);
      row.append(heading, element("p", review.body));
      if (review.reply_body) {
        const reply = element("blockquote", "", "stay-review-reply");
        reply.append(element("strong", review.reply_author + " · Ev sahibinin cevabı"), element("p", review.reply_body));
        row.append(reply);
      }
      return row;
    }));
  } catch (error) {
    if (error.name !== "AbortError" && pending === reviewRequest && listingDialog.open) {
      detailReviewStatus.textContent = "Yorumlar şu anda yüklenemedi.";
    }
  }
}

function openListing(item) {
  inspectedListing = item;
  const photos = listingPhotos(item);
  detailPhotos.replaceChildren(...photos.map(([src, description]) => {
    const photo = element("img", "");
    photo.src = src;
    photo.alt = item.name + " · " + description;
    return photo;
  }));
  document.querySelector("#listing-detail-area").textContent = item.area;
  document.querySelector("#listing-detail-title").textContent = item.name;
  document.querySelector("#listing-detail-description").textContent = item.description;
  const photoNote = photos.length && !item.photos.length ? " · Temsili fotoğraflar" : "";
  document.querySelector("#listing-detail-source").textContent = item.source + photoNote + " · " + item.updated_on;
  const facts = [
    ["Kapasite", item.capacity + " kişi"],
    ["Fiyat", priceLabel(item)],
    ...Object.entries(features).map(([key, label]) => [
      label, item[key] === null ? "Bilinmiyor" : item[key] ? "Var" : "Yok",
    ]),
  ];
  document.querySelector("#listing-detail-facts").replaceChildren(...facts.map(([name, value]) => {
    const group = element("div", "");
    group.append(element("dt", name), element("dd", value));
    return group;
  }));
  listingDialog.showModal();
  resetGallery();
  loadListingReviews(item);
}

listingDialog.addEventListener("close", () => {
  if (!listingDialog.open) reviewRequest?.abort();
});

detailReserve.addEventListener("click", () => {
  listingDialog.close();
  reserveListing(inspectedListing);
});

function updateReservationDates() {
  for (const button of reservationForm.querySelectorAll("[data-reservation-date]")) {
    const value = reservationForm.elements[button.dataset.reservationDate].value;
    button.firstElementChild.textContent = value
      ? new Date(value).toLocaleDateString("tr-TR", { dateStyle: "medium", timeZone: "UTC" })
      : "Tarih seç";
  }
}

function reservationTerms() {
  const { check_in, check_out, guests } = reservationForm.elements;
  return { listing_id: reservation.listingId, check_in: check_in.value, check_out: check_out.value, guests: Number(guests.value) };
}

function openReservation(item, terms = {}) {
  reservationForm.reset();
  reservation = { listingId: item.id, listingName: item.name, requestable: item.requestable, quote: null };
  reservationIntroduction.hidden = !item.requestable;
  reservationUnavailable.hidden = item.requestable;
  reservationMessage.closest("label").hidden = !item.requestable;
  document.querySelector("#reservation-listing").textContent = item.name;
  reservationForm.elements.guests.max = item.capacity;
  reservationForm.elements.guests.value = Math.min(Number(terms.guests) || 1, item.capacity);
  reservationMessage.value = typeof terms.message === "string" ? terms.message : "";
  reservationMessage.disabled = false;
  for (const key of ["check_in", "check_out"]) {
    reservationForm.elements[key].value = terms[key] || "";
  }
  reservationFields.disabled = false;
  priceCalendarButton.disabled = false;
  priceCalendarButton.hidden = false;
  confirmButton.disabled = false;
  confirmButton.hidden = false;
  reservationRequestsLink.hidden = true;
  reservationAuthNotice.hidden = true;
  reservationStatus.textContent = "";
  reservationDialog.showModal();
  scheduleReservationQuote();
}

for (const link of reservationForm.querySelectorAll("[data-reservation-auth]")) {
  link.addEventListener("click", () => {
    try {
      sessionStorage.setItem(reservationDraftKey, JSON.stringify({
        ...reservationTerms(), message: reservationMessage.value,
      }));
    } catch {
      // Login remains available when browser storage is disabled.
    }
  });
}

function resumeReservation() {
  const url = new URL(window.location.href);
  if (!guestCsrf || url.searchParams.get("devam") !== "rezervasyon") return;
  url.searchParams.delete("devam");
  history.replaceState(null, "", url);
  try {
    const draft = JSON.parse(sessionStorage.getItem(reservationDraftKey) || "null");
    sessionStorage.removeItem(reservationDraftKey);
    if (!draft) return;
    const item = currentListings.find((listing) => listing.id === draft.listing_id);
    if (item) {
      openReservation(item, draft);
    } else {
      showSearchNotice("Seçtiğin ilan artık bulunamıyor.");
    }
  } catch {
    // A missing or invalid draft leaves the regular discovery page open.
  }
}

document.querySelector("#reservation-close").addEventListener("click", () => reservationDialog.close());
reservationDialog.addEventListener("close", () => {
  if (!reservationDialog.open) cancelReservationQuote();
});
function showReservationSignIn() {
  reservationAuthNotice.hidden = false;
  reservationAuthNotice.querySelector("a").focus({ preventScroll: true });
  reservationAuthNotice.scrollIntoView({ block: "nearest" });
}

function cancelReservationQuote() {
  clearTimeout(quoteTimer);
  quoteRequest?.abort();
  quoteRequest = undefined;
}

function scheduleReservationQuote(notice = "") {
  cancelReservationQuote();
  updateReservationDates();
  const current = reservation;
  current.quote = null;
  const terms = reservationTerms();
  if (!terms.check_in || !terms.check_out || !reservationForm.checkValidity()) {
    reservationStatus.textContent = notice;
    return;
  }
  const request = new AbortController();
  quoteRequest = request;
  reservationStatus.textContent = "Toplam fiyat hesaplanıyor…";
  quoteTimer = setTimeout(async () => {
    try {
      const response = await fetch("/api/reservation-quote", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(terms),
        signal: request.signal,
      });
      const result = await response.json();
      if (quoteRequest !== request || reservation !== current || !reservationDialog.open) return;
      if (!response.ok) throw new Error(result.error || "Fiyat bilgisi alınamadı.");
      current.quote = { quoted_total: result.quoted_total, reference: result.reference };
      reservationStatus.textContent = (notice ? notice + " " : "") + "Konaklama toplamı " + money.format(result.quoted_total);
    } catch (error) {
      if (quoteRequest === request && reservationDialog.open) {
        reservationStatus.textContent = error.message;
      }
    } finally {
      if (quoteRequest === request) quoteRequest = undefined;
    }
  }, 180);
}

reservationFields.addEventListener("input", () => scheduleReservationQuote());
const openPriceCalendar = setupReservationCalendar(document.querySelector("#price-calendar"), (start, end) => {
  reservationForm.elements.check_in.value = start;
  reservationForm.elements.check_out.value = end;
  scheduleReservationQuote();
});
function showReservationCalendar(field) {
  const { check_in, check_out } = reservationTerms();
  openPriceCalendar(reservation.listingId, reservation.listingName, check_in, check_out, field);
}
priceCalendarButton.addEventListener("click", () => showReservationCalendar());
for (const button of reservationForm.querySelectorAll("[data-reservation-date]")) {
  button.addEventListener("click", () => showReservationCalendar(button.dataset.reservationDate));
}

reservationForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (event.submitter !== confirmButton || confirmButton.disabled) return;
  const current = reservation;
  if (!guestCsrf) {
    showReservationSignIn();
    return;
  }
  if (!current.requestable) {
    reservationStatus.textContent = "Bu ilan şu anda rezervasyon isteği almıyor.";
    return;
  }
  if (!reservationForm.reportValidity()) return;
  const terms = reservationTerms();
  if (!terms.check_in || !terms.check_out) {
    showReservationCalendar(terms.check_in ? "check_out" : "check_in");
    return;
  }
  if (!current.quote) {
    if (!quoteRequest) scheduleReservationQuote();
    return;
  }
  reservationAuthNotice.hidden = true;
  const payload = { ...terms, ...current.quote, confirmed: true, message: reservationMessage.value };
  reservationFields.disabled = true;
  reservationMessage.disabled = true;
  priceCalendarButton.disabled = true;
  confirmButton.disabled = true;
  reservationStatus.textContent = "Talep gönderiliyor…";
  let submitted = false;
  let refreshPrice = false;
  try {
    const response = await fetch("/api/reservation-requests", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Guest-CSRF": guestCsrf },
      body: JSON.stringify(payload),
    });
    const result = await response.json();
    if (reservation !== current || !reservationDialog.open) return;
    if (!response.ok) {
      refreshPrice = response.status === 409;
      if (response.status === 401) {
        reservationStatus.textContent = "";
        showReservationSignIn();
        return;
      }
      throw new Error(result.error || "İşlem tamamlanamadı.");
    }
    submitted = true;
    confirmButton.hidden = true;
    priceCalendarButton.hidden = true;
    reservationRequestsLink.href = result.thread_url;
    reservationRequestsLink.hidden = false;
    const statuses = { pending: "Onay bekliyor", accepted: "Kabul edildi", rejected: "Reddedildi", cancelled: "İptal edildi" };
    reservationStatus.textContent = "Rezervasyon isteği gönderildi. " + statuses[result.status] + ".";
  } catch (error) {
    if (reservation === current && reservationDialog.open) reservationStatus.textContent = error.message;
  } finally {
    if (reservation === current && reservationDialog.open) {
      reservationFields.disabled = submitted;
      reservationMessage.disabled = submitted;
      priceCalendarButton.disabled = submitted;
      confirmButton.disabled = submitted;
      if (refreshPrice) scheduleReservationQuote(reservationStatus.textContent);
    }
  }
});

function updateComparisonControls() {
  comparisonControls.hidden = selected.size === 0;
  comparisonOpen.disabled = selected.size < 2;
  comparisonCount.textContent = selected.size === 1
    ? "Karşılaştırmak için bir ilan daha seç."
    : selected.size + " ilan seçildi";
}

function renderComparison() {
  const items = [...selected.values()];
  const table = document.createElement("table");
  const header = table.createTHead().insertRow();
  for (const label of ["Özellik", ...items.map((item) => item.name)]) {
    const cell = element("th", label);
    cell.scope = "col";
    header.append(cell);
  }
  const rows = [
    ["Bölge", (item) => item.area],
    ["Kapasite", (item) => item.capacity + " kişi"],
    ["Fiyat", priceLabel],
    ["Temizlik ücreti", (item) => item.cleaning_fee === null ? "Bilinmiyor" : money.format(item.cleaning_fee)],
    ...Object.entries(features).map(([key, label]) => [
      label, (item) => item[key] === null ? "Bilinmiyor" : item[key] ? "Var" : "Yok",
    ]),
    ["Kaynak", (item) => item.source + " · " + item.updated_on],
  ];
  const body = table.createTBody();
  for (const [label, value] of rows) {
    const values = items.map(value);
    if (comparisonDifferences.checked && values.every((entry) => entry === values[0])) continue;
    const row = body.insertRow();
    const heading = element("th", label);
    heading.scope = "row";
    row.append(heading, ...values.map((entry) => element("td", entry)));
  }
  comparisonTable.hidden = body.rows.length === 0;
  comparisonEmpty.hidden = !comparisonTable.hidden;
  comparisonTable.replaceChildren(table);
  comparisonTable.scrollLeft = 0;
}

comparisonOpen.addEventListener("click", () => {
  comparisonDifferences.checked = false;
  renderComparison();
  comparison.showModal();
});
comparisonDifferences.addEventListener("change", renderComparison);

function showingFavorites() {
  return favoritesToggle.getAttribute("aria-pressed") === "true";
}

function clearComparison() {
  selected.clear();
  updateComparisonControls();
}

function reserveListing(item) {
  openReservation(item, showingFavorites() ? {} : Object.fromEntries(appliedFilters));
}

function renderListings(items) {
  const showFavorites = showingFavorites();
  const visible = items.filter((item) => !showFavorites || favorites.has(item.id));
  const direction = listingSort.value === "desc" ? -1 : 1;
  if (listingSort.value !== "relevance" || !visible.some(item => item.rag_sources)) visible.sort((left, right) => {
    const leftPrice = left.nights ? left.total_price : left.nightly_price;
    const rightPrice = right.nights ? right.total_price : right.nightly_price;
    if (leftPrice === null) return rightPrice === null ? 0 : 1;
    if (rightPrice === null) return -1;
    return direction * (leftPrice - rightPrice);
  });
  const cards = visible.map((item) => {
    const card = element("article", "", "card");
    const location = element("div", item.area, "card-location");
    const media = element("div", "", "card-media");
    const cover = listingPhotos(item)[0];
    if (cover) {
      const photo = element("img", "");
      photo.src = cover[0];
      photo.alt = "";
      photo.loading = "lazy";
      photo.addEventListener("error", () => { photo.hidden = true; });
      media.append(photo);
    }
    const favorite = element("button", favorites.has(item.id) ? "♥" : "♡", "favorite");
    favorite.type = "button";
    favorite.setAttribute("aria-label", item.name + " favori");
    favorite.setAttribute("aria-pressed", String(favorites.has(item.id)));
    favorite.addEventListener("click", () => {
      if (favorites.has(item.id)) favorites.delete(item.id);
      else favorites.add(item.id);
      try {
        localStorage.setItem(favoritesKey, JSON.stringify([...favorites]));
      } catch {
        // Keep the selection in memory when the browser blocks persistence.
      }
      if (showFavorites) {
        selected.delete(item.id);
        updateComparisonControls();
        renderListings(items);
        resultsTitle.focus({ preventScroll: true });
      } else {
        favorite.textContent = favorites.has(item.id) ? "♥" : "♡";
        favorite.setAttribute("aria-pressed", String(favorites.has(item.id)));
      }
    });
    media.append(favorite);
    const body = element("div", "", "card-body");
    const tags = element("ul", "", "features");
    tags.append(element("li", item.capacity + " kişi"));
    for (const [, label] of Object.entries(features).filter(([key]) => item[key] === 1).slice(0, 3)) {
      tags.append(element("li", label));
    }
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = selected.has(item.id);
    checkbox.setAttribute("aria-label", item.name + " ilanını karşılaştır");
    const compareLabel = element("label", "Karşılaştır", "compare");
    compareLabel.prepend(checkbox);
    checkbox.addEventListener("change", () => {
      if (checkbox.checked && selected.size >= 3) {
        checkbox.checked = false;
        status.textContent = "En fazla üç ilan karşılaştırabilirsin.";
        return;
      }
      if (checkbox.checked) selected.set(item.id, item);
      else selected.delete(item.id);
      status.textContent = visible.length + " ilan bulundu.";
      updateComparisonControls();
    });
    const title = element("h3", "");
    const details = element("button", item.name, "card-detail-trigger");
    details.type = "button";
    details.setAttribute("aria-label", item.name + " ayrıntılarını incele");
    details.setAttribute("aria-haspopup", "dialog");
    details.addEventListener("click", () => openListing(item));
    title.append(details);
    body.append(location, title, element("p", item.description), tags,
      element("strong", priceLabel(item)), element("small", item.source + " · " + item.updated_on), compareLabel);
    if (item.rag_sources?.length) {
      body.append(element("p", item.rag_explanation));
      for (const source of item.rag_sources) {
        body.append(element("small", `Kaynak: ilan_id=${source.ilan_id}, parça ${source.parca_no} · ${source.kaynak} · ${source.guncelleme_tarihi}`));
      }
    }
    const reserveButton = element("button", "Rezervasyon yap", "reservation-button");
    reserveButton.type = "button";
    reserveButton.addEventListener("click", () => reserveListing(item));
    const messageLink = element("a", "Mesaj", "action-link secondary");
    messageLink.href = item.message_url;
    messageLink.setAttribute("aria-label", item.name + " hakkında mesaj gönder");
    const actions = element("div", "", "listing-actions");
    actions.append(reserveButton, messageLink);
    body.append(actions);
    card.append(media, body);
    return card;
  });
  listingGrid.replaceChildren(...cards);
  status.textContent = visible.length ? visible.length + " ilan bulundu."
    : showFavorites ? "Favori ilan bulunamadı. Bir ilanın kalp düğmesiyle onu buraya ekleyebilirsin."
      : "Bu koşullara uygun ilan bulunamadı. Tarihi veya filtreleri değiştirip tekrar dene.";
}

function showSearchNotice(message) {
  searchNotice.textContent = message;
  searchNotice.hidden = !message;
}

function syncFilterForm(params) {
  for (const field of filters.elements) {
    if (!field.name) continue;
    if (field.type === "checkbox") field.checked = params.get(field.name) === "1";
    else field.value = params.get(field.name) || (field.name === "budget_type" ? "nightly" : "");
  }
}

function renderActiveFilters() {
  const chips = [];
  const start = appliedFilters.get("check_in");
  const end = appliedFilters.get("check_out");
  const budget = appliedFilters.get("budget");
  const budgetType = appliedFilters.get("budget_type");
  const guests = appliedFilters.get("guests");
  function addChip(label, keys) {
    const button = element("button", label + " ×", "secondary");
    button.type = "button";
    button.setAttribute("aria-label", label + " filtresini kaldır");
    button.addEventListener("click", () => {
      const params = new URLSearchParams(appliedFilters);
      for (const key of keys) params.delete(key);
      syncFilterForm(params);
      resultsTitle.focus({ preventScroll: true });
      searchCatalog(params);
    });
    chips.push(button);
  }

  if (start && end) {
    const label = [start, end].map((day) => {
      const date = new Date(day);
      return Number.isNaN(date.getTime()) ? day : calendarDate.format(date);
    }).join(" – ");
    const keys = budgetType === "total" ? ["check_in", "check_out", "budget", "budget_type"] : ["check_in", "check_out"];
    addChip(budgetType === "total" && budget ? label + " ve toplam bütçe" : label, keys);
  }
  if (guests) addChip(guests + " kişi", ["guests"]);
  if (budget) addChip(money.format(Number(budget)) + (budgetType === "total" ? " toplam" : " / gece"), ["budget", "budget_type"]);
  for (const [key, label] of Object.entries(features)) {
    if (appliedFilters.get(key) === "1") addChip(label, [key]);
  }
  activeFilters.replaceChildren(...chips);
  activeFilters.hidden = showingFavorites() || chips.length === 0;
}

function setFavoritesView(active) {
  favoritesToggle.setAttribute("aria-pressed", String(active));
  resultsTitle.textContent = active ? "Favori bungalovlar" : "Sapanca bungalovları";
  clearComparison();
  renderActiveFilters();
}

async function search(url, { options = {}, params = new URLSearchParams(), fromAI = false, favoritesOnly = false } = {}) {
  currentRequest?.abort();
  const request = new AbortController();
  currentRequest = request;
  showSearchNotice(favoritesOnly ? "Favoriler yükleniyor…" : "İlanlar aranıyor…");
  try {
    const response = await fetch(url, { ...options, signal: request.signal });
    const data = await response.json();
    if (request !== currentRequest) return;
    if (!response.ok) throw new Error(data.error || "Arama tamamlanamadı.");
    if (data.question) {
      showSearchNotice(data.question);
      return;
    }
    if (favoritesOnly) {
      favoriteListings = data.listings;
    } else {
      currentListings = data.listings;
      appliedFilters = fromAI ? new URLSearchParams(
        Object.entries(data.filters).filter(([, value]) => value !== null && value !== false)
          .map(([key, value]) => [key, value === true ? "1" : String(value)]),
      ) : params;
      if (fromAI) syncFilterForm(appliedFilters);
      renderActiveFilters();
    }
    const hasRag = fromAI && !favoritesOnly &&
      data.listings.some((item) => item.rag_sources?.length);
    listingSort.querySelector('option[value="relevance"]').disabled = !hasRag;
    if (hasRag) {
      listingSort.value = "relevance";
    } else if (listingSort.value === "relevance") {
      listingSort.value = "asc";
    }

    clearComparison();
    renderListings(data.listings);
    showSearchNotice("");
    return true;
  } catch (error) {
    if (request === currentRequest && error.name !== "AbortError") showSearchNotice(error.message);
  }
}

function searchCatalog(params = new URLSearchParams()) {
  if (showingFavorites()) {
    setFavoritesView(false);
    renderListings(currentListings || []);
  }
  return search("/api/listings?" + params, { params });
}

filters.addEventListener("submit", (event) => {
  event.preventDefault();
  searchCatalog(new URLSearchParams(new FormData(filters)));
});
filters.addEventListener("reset", () => searchCatalog());
function showDiscovery() {
  currentRequest?.abort();
  currentRequest = undefined;
  setFavoritesView(false);
  if (!currentListings) {
    searchCatalog();
    return;
  }
  showSearchNotice("");
  renderListings(currentListings);
}

for (const link of document.querySelectorAll('a[href="#kesfet"]')) {
  link.addEventListener("click", () => {
    if (showingFavorites()) showDiscovery();
  });
}
favoritesToggle.addEventListener("click", () => {
  if (showingFavorites()) {
    showDiscovery();
    resultsTitle.scrollIntoView();
    return;
  }
  setFavoritesView(true);
  if (favorites.size) {
    favoriteListings = [];
    listingGrid.replaceChildren();
    status.textContent = "";
    search("/api/listings", { favoritesOnly: true });
  } else {
    currentRequest?.abort();
    currentRequest = undefined;
    showSearchNotice("");
    renderListings([]);
  }
  resultsTitle.scrollIntoView();
});
listingSort.addEventListener("change", () => {
  renderListings(showingFavorites() ? favoriteListings : currentListings || []);
});
for (const button of assistant.querySelectorAll("[data-filter]")) {
  button.addEventListener("click", () => {
    const fields = filters.elements;
    switch (button.dataset.filter) {
      case "weekend": {
        const saturday = new Date();
        saturday.setDate(saturday.getDate() + (6 - saturday.getDay() + 7) % 7);
        const monday = new Date(saturday);
        monday.setDate(monday.getDate() + 2);
        fields.check_in.value = saturday.toLocaleDateString("sv-SE");
        fields.check_out.value = monday.toLocaleDateString("sv-SE");
        break;
      }
      case "guests":
        fields.guests.value = "2";
        break;
      case "heated_pool":
        fields.heated_pool.checked = true;
        break;
      case "budget":
        fields.budget.value = "6000";
        fields.budget_type.value = "nightly";
        break;
    }
    filters.requestSubmit();
    resultsTitle.scrollIntoView();
  });
}
assistant.addEventListener("submit", (event) => {
  event.preventDefault();
  if (showingFavorites()) {
    setFavoritesView(false);
    renderListings(currentListings || []);
  }
  resultsTitle.scrollIntoView();
  search("/api/ai-search", {
    fromAI: true,
    options: {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: new FormData(assistant).get("message") }),
    },
  });
});
searchCatalog().then((loaded) => {
  if (loaded) resumeReservation();
});
