function setupReservationCalendar(dialog, applyDates, operator = null) {
  const months = dialog.querySelector("[data-calendar-months]");
  const previous = dialog.querySelector("[data-calendar-prev]");
  const next = dialog.querySelector("[data-calendar-next]");
  const status = dialog.querySelector("[data-calendar-status]");
  const apply = dialog.querySelector("[data-calendar-apply]");
  const clear = dialog.querySelector("[data-calendar-clear]");
  const title = dialog.querySelector("h2");
  const monthLabel = new Intl.DateTimeFormat("tr-TR", { month: "long", year: "numeric", timeZone: "UTC" });
  const dateLabel = new Intl.DateTimeFormat("tr-TR", { dateStyle: "full", timeZone: "UTC" });
  const priceLabel = new Intl.NumberFormat("tr-TR", { style: "currency", currency: "TRY", maximumFractionDigits: 0 });
  const compactPrice = new Intl.NumberFormat("tr-TR", { notation: "compact", maximumFractionDigits: 1 });
  const weekdays = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"];
  const dayMs = 86400000;
  let generation = 0;
  let today, lastCheckout, calendarMonth, start, end, nights, cleaningFee;
  let cleared, selectingStart;

  function iso(date) {
    return date.toISOString().slice(0, 10);
  }

  function shiftMonth(month, offset) {
    return new Date(Date.UTC(month.getUTCFullYear(), month.getUTCMonth() + offset, 1));
  }

  function available(day) {
    const night = nights.get(day);
    return Boolean(night?.available && night.price !== null);
  }

  function canStay(checkIn, checkOut) {
    if (!checkIn || !checkOut || checkIn < today || checkOut > lastCheckout || !available(checkOut)) return false;
    const first = new Date(checkIn).getTime();
    const last = new Date(checkOut).getTime();
    if (last <= first || last - first > 30 * dayMs) return false;
    for (let day = first; day < last; day += dayMs) {
      if (!available(iso(new Date(day)))) return false;
    }
    return true;
  }

  function selectDate(day) {
    if (operator) {
      start = day;
      render(day);
      operator.select(day, nights.get(day));
      return;
    }
    if (!selectingStart && start && !end && day > start) {
      end = day;
    } else {
      start = day;
      end = "";
    }
    selectingStart = false;
    cleared = false;
    render(day);
  }

  function monthTable(month) {
    const table = document.createElement("table");
    table.className = "price-calendar-month";
    table.createCaption().textContent = monthLabel.format(month);
    const header = table.createTHead().insertRow();
    for (const name of weekdays) {
      const cell = document.createElement("th");
      cell.scope = "col";
      cell.textContent = name;
      header.append(cell);
    }
    const body = table.createTBody();
    const offset = (month.getUTCDay() + 6) % 7;
    const lastDay = new Date(Date.UTC(month.getUTCFullYear(), month.getUTCMonth() + 1, 0)).getUTCDate();
    for (let index = 0; index < Math.ceil((offset + lastDay) / 7) * 7; index++) {
      const row = index % 7 === 0 ? body.insertRow() : body.rows[body.rows.length - 1];
      const cell = row.insertCell();
      const number = index - offset + 1;
      if (number < 1 || number > lastDay) continue;
      const date = new Date(month.getTime() + (number - 1) * dayMs);
      const day = iso(date);
      const night = nights.get(day);
      const price = night?.price != null ? priceLabel.format(night.price) : "";
      const open = day >= today && day <= lastCheckout && available(day);
      const choosingCheckout = !selectingStart && start && !end && day > start;
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.day = day;
      button.disabled = operator ? !night : !open || (choosingCheckout ? !canStay(start, day) : day === lastCheckout);
      if (!open) button.classList.add("unavailable-night");
      const selection = day === start ? (operator ? "Seçili gece" : "Giriş") : day === end ? "Çıkış" : "";
      if (selection) button.classList.add("selected-night");
      else if (start && end && start < day && day < end) button.classList.add("in-stay");
      button.setAttribute("aria-pressed", String(Boolean(selection)));
      const description = [dateLabel.format(date), price, selection, open ? "" : "Konaklamaya kapalı"];
      button.setAttribute("aria-label", description.filter(Boolean).join(", "));
      const dayText = document.createElement("span");
      dayText.textContent = number;
      const priceText = document.createElement("small");
      priceText.textContent = night?.price >= 100000 ? `₺${compactPrice.format(night.price)}` : price;
      if (price) button.title = price;
      button.append(dayText, priceText);
      button.addEventListener("click", () => selectDate(day));
      cell.append(button);
    }
    return table;
  }

  function render(focusDay) {
    const lastMonth = shiftMonth(new Date(lastCheckout), 0);
    const displayed = [calendarMonth];
    if (calendarMonth < lastMonth) displayed.push(shiftMonth(calendarMonth, 1));
    months.replaceChildren(...displayed.map(monthTable));
    previous.disabled = calendarMonth <= shiftMonth(new Date(today), 0);
    next.disabled = calendarMonth >= lastMonth;
    const valid = !operator && canStay(start, end);
    if (apply) apply.disabled = !cleared && !valid;
    if (operator) {
      status.textContent = "Düzenlemek istediğin geceyi seç";
    } else if (valid && !selectingStart) {
      const first = new Date(start).getTime();
      const last = new Date(end).getTime();
      const summary = [dateLabel.format(new Date(start)) + " – " + dateLabel.format(new Date(end)), (last - first) / dayMs + " gece"];
      if (cleaningFee != null) {
        let total = cleaningFee;
        for (let day = first; day < last; day += dayMs) total += nights.get(iso(new Date(day))).price;
        summary.push("Toplam " + priceLabel.format(total));
      }
      status.textContent = summary.join(" · ");
    } else {
      status.textContent = start && !selectingStart ? "Çıkış tarihini seç" : "Giriş tarihini seç";
    }
    if (focusDay) {
      const selected = months.querySelector(`[data-day="${focusDay}"]:not(:disabled)`);
      (selected || apply)?.focus();
    }
  }

  previous.addEventListener("click", () => { calendarMonth = shiftMonth(calendarMonth, -1); render(); });
  next.addEventListener("click", () => { calendarMonth = shiftMonth(calendarMonth, 1); render(); });
  if (operator) {
    ({ today, end: lastCheckout } = operator.data);
    nights = new Map(operator.data.nights.map((night) => [night.night, night]));
    start = operator.selected;
    calendarMonth = shiftMonth(new Date(start || today), 0);
    render();
    if (start) operator.select(start, nights.get(start));
    return;
  }
  clear.addEventListener("click", () => { start = ""; end = ""; cleared = true; selectingStart = true; render(); });
  apply.addEventListener("click", () => { applyDates(start, end); dialog.close(); });
  dialog.querySelector("[data-calendar-close]").addEventListener("click", () => dialog.close());

  return async (listingId, listingName, checkIn, checkOut, field) => {
    const opening = ++generation;
    title.textContent = listingName + " fiyat takvimi";
    months.replaceChildren();
    status.textContent = "Fiyatlar yükleniyor…";
    previous.disabled = next.disabled = apply.disabled = clear.disabled = true;
    cleared = false;
    dialog.showModal();
    try {
      const response = await fetch(`/api/listings/${listingId}/calendar`);
      if (!response.ok) throw new Error("Takvim yüklenemedi. Pencereyi kapatıp tekrar dene.");
      const data = await response.json();
      if (opening !== generation || !dialog.open) return;
      today = data.today;
      lastCheckout = data.end;
      cleaningFee = data.cleaning_fee;
      nights = new Map(data.nights.map((night) => [night.night, night]));
      start = checkIn >= today && checkIn < lastCheckout && available(checkIn) ? checkIn : "";
      const validEnd = canStay(start, checkOut) ? checkOut : "";
      end = field === "check_out" ? "" : validEnd;
      selectingStart = field === "check_in" || !start;
      const anchor = (field === "check_out" && validEnd) || start;
      calendarMonth = shiftMonth(new Date(anchor || today), 0);
      clear.disabled = false;
      render();
    } catch (error) {
      if (opening === generation && dialog.open) status.textContent = error.message;
    }
  };
}
