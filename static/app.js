document.addEventListener("DOMContentLoaded", () => {
  const recurrenceType = document.getElementById("recurrence_type");
  const intervalWrap = document.getElementById("recurrence-interval-wrap");
  if (!recurrenceType || !intervalWrap) return;

  const sync = () => {
    intervalWrap.classList.toggle("d-none", recurrenceType.value !== "every_n_days");
  };
  recurrenceType.addEventListener("change", sync);
  sync();
});
