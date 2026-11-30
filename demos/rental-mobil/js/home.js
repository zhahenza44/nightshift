(function () {
  "use strict";

  const grid = document.querySelector("#featured-grid");
  if (!grid) return;

  const durationSelect = document.querySelector("#duration");
  if (durationSelect) {
    durationSelect.innerHTML = DURATION_OPTIONS
      .map((days) => '<option value="' + days + '">' + durationLabel(days) + "</option>")
      .join("");
    durationSelect.value = String(DEFAULT_DAYS);
  }

  const featured = ["avanza", "agya", "fortuner"]
    .map((id) => getCarById(id))
    .filter(Boolean);

  grid.innerHTML = featured.map((car) => carCardHtml(car)).join("");
})();
