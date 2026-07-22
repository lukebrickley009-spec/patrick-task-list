document.addEventListener("DOMContentLoaded", () => {
  const recurs = document.getElementById("recurs");
  const detailWrap = document.getElementById("recur-detail-wrap");
  if (!recurs || !detailWrap) return;

  const sync = () => {
    detailWrap.classList.toggle("d-none", !recurs.checked);
  };
  recurs.addEventListener("change", sync);
  sync();
});
