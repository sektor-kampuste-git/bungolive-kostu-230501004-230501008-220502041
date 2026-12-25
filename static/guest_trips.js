const reviewButtons = document.querySelectorAll("[data-trip-review]");

function setReviewForm(button, open) {
  const form = document.getElementById(button.getAttribute("aria-controls"));
  form.hidden = !open;
  button.setAttribute("aria-expanded", String(open));
  return form;
}

for (const button of reviewButtons) {
  button.hidden = false;
  setReviewForm(button, "#" + button.getAttribute("aria-controls") === window.location.hash);
  button.addEventListener("click", () => {
    const open = button.getAttribute("aria-expanded") !== "true";
    const form = setReviewForm(button, open);
    if (open) form.querySelector("textarea").focus();
  });
}
