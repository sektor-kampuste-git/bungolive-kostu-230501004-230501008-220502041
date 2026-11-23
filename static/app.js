const filters = document.querySelector("#filters");
const assistant = document.querySelector("#ai-search");
const listingGrid = document.querySelector("#listings");
const status = document.querySelector("#status");
const comparison = document.querySelector("#comparison");
const comparisonTable = document.querySelector("#comparison-table");
const selected = new Map();
const money = new Intl.NumberFormat("tr-TR", {
  style: "currency", currency: "TRY", maximumFractionDigits: 0,
});
const features = {
  private_pool: "Özel havuz",
  heated_pool: "Isıtmalı havuz",
  pets_allowed: "Evcil hayvan kabulü",
};
let currentRequest;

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

function updateComparison() {
  const items = [...selected.values()];
  comparison.hidden = items.length === 0;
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
    const row = body.insertRow();
    const heading = element("th", label);
    heading.scope = "row";
    row.append(heading, ...items.map((item) => element("td", value(item))));
  }
  comparisonTable.replaceChildren(table);
}

function renderListings(items) {
  selected.clear();
  updateComparison();
  const cards = items.map((item) => {
    const card = element("article", "", "card");
    const location = element("div", item.area, "card-location");
    const body = element("div", "", "card-body");
    const tags = element("ul", "", "features");
    tags.append(element("li", item.capacity + " kişi"));
    for (const [key, label] of Object.entries(features)) {
      if (item[key] === 1) tags.append(element("li", label));
    }
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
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
      status.textContent = items.length + " ilan bulundu.";
      updateComparison();
    });
    body.append(element("h3", item.name), element("p", item.description), tags,
      element("strong", priceLabel(item)), element("small", item.source + " · " + item.updated_on), compareLabel);
    card.append(location, body);
    return card;
  });
  listingGrid.replaceChildren(...cards);
}

async function search(url, options = {}) {
  currentRequest?.abort();
  const request = new AbortController();
  currentRequest = request;
  status.textContent = "İlanlar aranıyor…";
  renderListings([]);
  try {
    const response = await fetch(url, { ...options, signal: request.signal });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Arama tamamlanamadı.");
    if (data.question) {
      status.textContent = data.question;
      return;
    }
    renderListings(data.listings);
    status.textContent = data.listings.length
      ? data.listings.length + " ilan bulundu."
      : "Bu koşullara uygun ilan bulunamadı.";
  } catch (error) {
    if (error.name !== "AbortError") status.textContent = error.message;
  }
}

filters.addEventListener("submit", (event) => {
  event.preventDefault();
  search("/api/listings?" + new URLSearchParams(new FormData(filters)));
});
filters.addEventListener("reset", () => search("/api/listings"));
assistant.addEventListener("submit", (event) => {
  event.preventDefault();
  search("/api/ai-search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message: new FormData(assistant).get("message") }),
  });
});
search("/api/listings");
