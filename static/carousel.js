function setupCarousel(root) {
  const track = root.querySelector(".carousel-track");
  const previous = root.querySelector("[data-prev]");
  const next = root.querySelector("[data-next]");
  const count = root.querySelector("[data-count]");
  const markers = root.querySelectorAll("[data-slide-markers] i");
  let index = 0;

  function update() {
    const length = track.children.length;
    count.parentElement.hidden = length < 2;
    count.textContent = length ? `${index + 1} / ${length}` : "";
    markers.forEach((marker, position) => marker.classList.toggle("is-active", position === index));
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
