const canvas = document.getElementById("evidence-walkthrough");
const fallback = document.getElementById("walkthrough-status");
const skeleton = document.getElementById("walkthrough-skeleton");

if (canvas && fallback) {
  try {
    const { default: init } = await import("../walkthrough/pkg/dsvire_website_walkthrough.js");
    await init();
    canvas.classList.add("is-ready");
    if (skeleton) skeleton.hidden = true;
  } catch {
    canvas.hidden = true;
    if (skeleton) skeleton.hidden = true;
    fallback.hidden = false;
  }
}
