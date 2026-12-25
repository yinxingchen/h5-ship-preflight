const canvas = typeof wx !== 'undefined' && wx.createCanvas ? wx.createCanvas() : { getContext: () => null };
const ctx = canvas.getContext('2d');
if (ctx) {
  ctx.fillStyle = '#22c55e';
  ctx.fillRect(0, 0, 120, 120);
}
