const filters = document.querySelector("#filters");
const assistant = document.querySelector("#ai-search");
const listingGrid = document.querySelector("#listings");
const status = document.querySelector("#status");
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
const reservationDialog = document.querySelector("#reservation-dialog");
const reservationForm = document.querySelector("#reservation-form");
const reservationFields = document.querySelector("#reservation-fields");
const reservationStatus = document.querySelector("#reservation-status");
const guestCsrf = document.querySelector('meta[name="guest-csrf"]')?.content;
const quoteButton = reservationForm.elements.quote;
const confirmButton = reservationForm.elements.confirm;
const selected = new Map();
const favorites = new Set();
const favoritesKey = "bungolive-favorites";
try {
  const saved = JSON.parse(localStorage.getItem(favoritesKey) || "[]");
  if (Array.isArray(saved)) saved.forEach((id) => favorites.add(id));
} catch {
  // The current page can still track favorites if storage is unavailable.
}
const money = new Intl.NumberFormat("tr-TR", {
  style: "currency", currency: "TRY", maximumFractionDigits: 0,
});
const features = JSON.parse(document.querySelector("#amenities-data").textContent);
let currentRequest;
let currentListings = [];
let searching = false;
let reservation;
let inspectedListing;

function setupCarousel(root) {
  const track = root.querySelector(".carousel-track");
  const previous = root.querySelector("[data-prev]");
  const next = root.querySelector("[data-next]");
  const count = root.querySelector("[data-count]");
  let index = 0;

  function update() {
    const length = track.children.length;
    count.parentElement.hidden = length < 2;
    count.textContent = length ? `${index + 1} / ${length}` : "";
    previous.disabled = index <= 0;
    next.disabled = index >= length - 1;
  }

  function move(direction) {
    const target = Math.max(0, Math.min(index + direction, track.children.length - 1));
    const behavior = matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth";
    track.scrollTo({ left: target * track.clientWidth, behavior });
  }

  previous.addEventListener("click", () => move(-1));
  next.addEventListener("click", () => move(1));
  track.addEventListener("scroll", () => {
    if (!track.clientWidth) return;
    index = Math.round(track.scrollLeft / track.clientWidth);
    update();
  }, { passive: true });
  track.addEventListener("keydown", (event) => {
    if (event.target !== track || !["ArrowLeft", "ArrowRight"].includes(event.key)) return;
    event.preventDefault();
    move(event.key === "ArrowLeft" ? -1 : 1);
  });
  update();
  return () => {
    index = 0;
    track.scrollLeft = 0;
    update();
  };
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
  if (!item.nights) return money.format(item.nightly_price) + " / baz gece";
  return item.total_price === null
    ? "Toplam fiyat eksik"
    : money.format(item.total_price) + " / " + item.nights + " gece";
}

function listingPhotos(item) {
  if (item.photos.length) return item.photos.map((src, index) => [src, "Fotoğraf " + (index + 1)]);
  if (![1, 2, 3, 4].includes(item.id)) return [];
  const base = "/static/images/cabin-" + item.id;
  return [[base + ".webp", "Temsili dış görünüm"], [base + "-interior.webp", "Temsili iç mekân"]];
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
}

detailReserve.addEventListener("click", () => {
  listingDialog.close();
  openReservation(inspectedListing);
});

function openReservation(item) {
  reservationForm.reset();
  reservation = { listingId: item.id, quote: null };
  document.querySelector("#reservation-listing").textContent = item.name;
  reservationForm.elements.guests.max = item.capacity;
  reservationForm.elements.guests.value = Math.min(Number(filters.elements.guests.value) || 1, item.capacity);
  for (const key of ["check_in", "check_out"]) {
    reservationForm.elements[key].value = filters.elements[key].value;
  }
  reservationFields.disabled = false;
  quoteButton.disabled = false;
  quoteButton.hidden = false;
  confirmButton.disabled = false;
  confirmButton.hidden = true;
  reservationStatus.textContent = "";
  reservationDialog.showModal();
}

document.querySelector("#reservation-close").addEventListener("click", () => reservationDialog.close());
reservationFields.addEventListener("input", () => {
  reservation.quote = null;
  confirmButton.hidden = true;
  reservationStatus.textContent = "";
});
reservationForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (quoteButton.disabled) return;
  const current = reservation;
  const confirmed = event.submitter === confirmButton;
  if (confirmed && !current.quote) return;
  const fields = reservationForm.elements;
  const terms = {
    listing_id: current.listingId,
    check_in: fields.check_in.value,
    check_out: fields.check_out.value,
    guests: Number(fields.guests.value),
  };
  const path = confirmed ? "/api/reservation-requests" : "/api/reservation-quote";
  const payload = confirmed ? { ...terms, ...current.quote, confirmed: true } : terms;
  reservationFields.disabled = true;
  quoteButton.disabled = true;
  confirmButton.disabled = true;
  reservationStatus.textContent = confirmed ? "Talep gönderiliyor…" : "Toplam fiyat hesaplanıyor…";
  let submitted = false;
  try {
    const response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(confirmed && guestCsrf ? { "X-Guest-CSRF": guestCsrf } : {}) },
      body: JSON.stringify(payload),
    });
    const result = await response.json();
    if (reservation !== current || !reservationDialog.open) return;
    if (!response.ok) {
      if (!confirmed || response.status === 409) {
        current.quote = null;
        confirmButton.hidden = true;
      }
      throw new Error(result.error || "İşlem tamamlanamadı.");
    }
    if (confirmed) {
      submitted = true;
      confirmButton.hidden = true;
      quoteButton.hidden = true;
      const statuses = { pending: "Onay bekliyor", accepted: "Kabul edildi", rejected: "Reddedildi" };
      reservationStatus.textContent = statuses[result.status] + ". Referans " + result.reference;
    } else {
      current.quote = { quoted_total: result.quoted_total, reference: result.reference };
      confirmButton.hidden = !guestCsrf;
      reservationStatus.textContent = "Konaklama toplamı " + money.format(result.quoted_total);
    }
  } catch (error) {
    if (reservation === current && reservationDialog.open) reservationStatus.textContent = error.message;
  } finally {
    if (reservation === current && reservationDialog.open) {
      reservationFields.disabled = submitted;
      quoteButton.disabled = submitted;
      confirmButton.disabled = false;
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

function renderListings(items) {
  const showFavorites = favoritesToggle.getAttribute("aria-pressed") === "true";
  const visible = items.filter((item) => !showFavorites || favorites.has(item.id));
  const direction = listingSort.value === "desc" ? -1 : 1;
  visible.sort((left, right) => {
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
      if (showFavorites) renderListings(items);
      else {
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
    const reserveButton = element("button", "Demo talebi oluştur", "reservation-button");
    reserveButton.type = "button";
    reserveButton.addEventListener("click", () => openReservation(item));
    body.append(reserveButton);
    card.append(media, body);
    return card;
  });
  listingGrid.replaceChildren(...cards);
  status.textContent = visible.length ? visible.length + " ilan bulundu."
    : showFavorites ? "Bu sonuçlarda favori ilan bulunamadı." : "Bu koşullara uygun ilan bulunamadı.";
}

async function search(url, options = {}) {
  currentRequest?.abort();
  const request = new AbortController();
  currentRequest = request;
  searching = true;
  currentListings = [];
  selected.clear();
  updateComparisonControls();
  listingGrid.replaceChildren();
  status.textContent = "İlanlar aranıyor…";
  try {
    const response = await fetch(url, { ...options, signal: request.signal });
    const data = await response.json();
    if (request !== currentRequest) return;
    if (!response.ok) throw new Error(data.error || "Arama tamamlanamadı.");
    if (data.question) {
      status.textContent = data.question;
      return;
    }
    currentListings = data.listings;
    renderListings(currentListings);
  } catch (error) {
    if (request === currentRequest && error.name !== "AbortError") status.textContent = error.message;
  } finally {
    if (request === currentRequest) searching = false;
  }
}

filters.addEventListener("submit", (event) => {
  event.preventDefault();
  search("/api/listings?" + new URLSearchParams(new FormData(filters)));
});
filters.addEventListener("reset", () => search("/api/listings"));
favoritesToggle.addEventListener("click", () => {
  favoritesToggle.setAttribute("aria-pressed", String(favoritesToggle.getAttribute("aria-pressed") !== "true"));
  if (!searching) renderListings(currentListings);
  listingGrid.closest("section").scrollIntoView();
});
listingSort.addEventListener("change", () => {
  if (!searching && currentListings.length) renderListings(currentListings);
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
    listingGrid.closest("section").scrollIntoView();
  });
}
assistant.addEventListener("submit", (event) => {
  event.preventDefault();
  listingGrid.closest("section").scrollIntoView();
  search("/api/ai-search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message: new FormData(assistant).get("message") }),
  });
});
search("/api/listings");
