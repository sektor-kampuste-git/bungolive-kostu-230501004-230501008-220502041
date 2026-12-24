function setupOperatorEditors(container) {
  for (const calendar of container.querySelectorAll('[data-operator-calendar]')) {
    const form = calendar.querySelector('.operator-calendar-edit');
    const date = calendar.querySelector('[data-edit-date]');
    const notice = calendar.querySelector('[data-reserved-night]');
    const formatter = new Intl.DateTimeFormat('tr-TR', { dateStyle: 'full', timeZone: 'UTC' });
    setupReservationCalendar(calendar, null, {
      data: JSON.parse(calendar.dataset.calendar),
      selected: calendar.dataset.selectedNight,
      select(day, entry) {
        date.textContent = formatter.format(new Date(day));
        form.elements.night.value = day;
        form.elements.price.value = entry.price ?? '';
        form.elements.available.value = String(entry.available);
        form.elements.available.options[0].disabled = Boolean(entry.reserved);
        notice.hidden = !entry.reserved;
        form.hidden = false;
      },
    });
  }
  for (const editor of container.querySelectorAll('[data-photo-editor]')) setupPhotoEditor(editor);
}

function setupPhotoEditor(editor) {
  const list = editor.querySelector('[data-photo-list]');
  const picker = editor.querySelector('input[type=file]');
  const status = editor.querySelector('[data-photo-status]');
  const order = editor.querySelector('[name=photo_order]');
  const pending = new Map();

  function update() {
    Array.from(list.children).forEach((item, index) => {
      const label = index === 0 ? 'Kapak fotoğrafı' : `Fotoğraf ${index + 1}`;
      item.querySelector('img').alt = label;
      item.querySelector('[data-photo-label]').textContent = label;
      item.querySelector('[data-photo-action="up"]').disabled = index === 0;
      item.querySelector('[data-photo-action="down"]').disabled = index === list.children.length - 1;
      for (const button of item.querySelectorAll('button')) {
        button.setAttribute('aria-label', `${label}, ${button.textContent}`);
      }
    });
    status.hidden = false;
    status.textContent = `${list.children.length} / 4 fotoğraf`;
  }

  function addControls(item) {
    const label = document.createElement('strong');
    label.dataset.photoLabel = '';
    const actions = document.createElement('div');
    actions.className = 'listing-photo-actions';
    for (const [key, text] of [['up', 'Öne al'], ['down', 'Geri al'], ['remove', 'Kaldır']]) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'secondary';
      button.dataset.photoAction = key;
      button.textContent = text;
      actions.append(button);
    }
    item.append(label, actions);
  }

  Array.from(list.children).forEach(addControls);
  update();
  list.addEventListener('click', (event) => {
    const button = event.target.closest('[data-photo-action]');
    if (!button) return;
    const item = button.closest('li');
    if (button.dataset.photoAction === 'up') list.insertBefore(item, item.previousElementSibling);
    if (button.dataset.photoAction === 'down') list.insertBefore(item.nextElementSibling, item);
    if (button.dataset.photoAction === 'remove') {
      pending.delete(item);
      item.remove();
      picker.focus();
    }
    update();
    if (item.isConnected) (button.disabled ? item.querySelector('button:not(:disabled)') : button).focus();
  });
  picker.addEventListener('change', () => {
    const files = Array.from(picker.files);
    picker.value = '';
    if (list.children.length + files.length > 4 || files.some((file) => file.size > 3 * 1024 * 1024)) {
      status.textContent = 'En fazla 4 fotoğraf ekle. Her fotoğraf 3 MB veya daha küçük olmalı.';
      return;
    }
    for (const file of files) {
      const item = document.createElement('li');
      const image = document.createElement('img');
      const url = URL.createObjectURL(file);
      const release = () => URL.revokeObjectURL(url);
      image.addEventListener('load', release, { once: true });
      image.addEventListener('error', release, { once: true });
      image.src = url;
      item.append(image);
      addControls(item);
      list.append(item);
      pending.set(item, file);
    }
    update();
  });
  editor.closest('form').addEventListener('formdata', (event) => {
    const data = event.formData;
    data.delete(picker.name);
    let index = 0;
    const keys = Array.from(list.children, (item) => {
      const file = pending.get(item);
      if (!file) return item.dataset.photoId;
      data.append(picker.name, file);
      return `new:${index++}`;
    });
    data.set(order.name, JSON.stringify(keys));
  });
}

setupOperatorEditors(document);
