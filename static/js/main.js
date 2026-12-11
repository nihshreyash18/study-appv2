// Cinematic intro (once per session)
try {
  if (!sessionStorage.getItem("intro") && document.querySelector(".hero, .auth")) {
    const i = document.createElement("div");
    i.className = "intro";
    i.innerHTML = "<span>STUDYHUB</span>";
    document.body.appendChild(i);
    setTimeout(() => i.remove(), 3000);
    sessionStorage.setItem("intro", "1");
  }
} catch (e) {}

// Scroll reveal
const io = new IntersectionObserver((es) => es.forEach(e => {
  if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
}), { threshold: 0.12 });
document.querySelectorAll(".reveal").forEach(el => io.observe(el));

// Count-up stats
document.querySelectorAll("[data-count]").forEach(el => {
  const end = +el.dataset.count; let t0;
  const step = (t) => {
    t0 = t0 || t;
    const p = Math.min((t - t0) / 1800, 1);
    el.textContent = Math.round(end * (1 - Math.pow(1 - p, 3)));
    if (p < 1) requestAnimationFrame(step);
  };
  setTimeout(() => requestAnimationFrame(step), 1200);
});

// 3D tilt on cards
document.querySelectorAll(".tilt").forEach(c => {
  c.addEventListener("mousemove", e => {
    const r = c.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5;
    c.style.transform = `perspective(800px) rotateY(${x * 10}deg) rotateX(${-y * 10}deg) translateY(-4px)`;
  });
  c.addEventListener("mouseleave", () => c.style.transform = "");
});

// Starfield with parallax
const cv = document.getElementById("stars"), ctx = cv.getContext("2d");
let W, H, stars = [], mx = 0, my = 0;
function size() {
  W = cv.width = innerWidth; H = cv.height = innerHeight;
  stars = Array.from({ length: Math.min(160, W / 8) }, () => ({
    x: Math.random() * W, y: Math.random() * H,
    z: Math.random() * 1.8 + .2, s: Math.random() * 1.6 + .3
  }));
}
addEventListener("resize", size); size();
addEventListener("mousemove", e => { mx = e.clientX / W - .5; my = e.clientY / H - .5; });
(function draw() {
  ctx.clearRect(0, 0, W, H);
  for (const s of stars) {
    s.y -= s.z * .15; if (s.y < 0) { s.y = H; s.x = Math.random() * W; }
    const x = s.x - mx * 30 * s.z, y = s.y - my * 30 * s.z;
    ctx.globalAlpha = .35 + .45 * Math.abs(Math.sin((s.x + s.y + Date.now() / 900)));
    ctx.fillStyle = s.z > 1.4 ? "#22d3ee" : "#b9a8ff";
    ctx.beginPath(); ctx.arc(x, y, s.s, 0, 7); ctx.fill();
  }
  requestAnimationFrame(draw);
})();
