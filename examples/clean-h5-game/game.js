(function () {
  const canvas = document.getElementById('stage');
  const ctx = canvas.getContext('2d');
  let x = 40;
  function tick() {
    ctx.fillStyle = '#0f172a';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = '#38bdf8';
    ctx.fillRect(x, 140, 48, 48);
    x = (x + 2) % canvas.width;
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
})();
