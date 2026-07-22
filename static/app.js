document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("[data-recur-toggle]").forEach((checkbox) => {
    const detail = document.querySelector(checkbox.dataset.recurToggle);
    if (!detail) return;

    const sync = () => detail.classList.toggle("d-none", !checkbox.checked);
    checkbox.addEventListener("change", sync);
    sync();
  });
});
