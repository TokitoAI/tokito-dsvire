const canvas = document.getElementById("evidence-walkthrough");
const note = document.getElementById("walkthrough-status");

if (canvas && note) {
  try {
    const { default: init } = await import("../walkthrough/pkg/dsvire_website_walkthrough.js");
    await init();
  } catch {
    canvas.hidden = true;
    note.hidden = false;
  }
}
