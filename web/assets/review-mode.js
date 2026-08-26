(() => {
  "use strict";

  document.addEventListener("DOMContentLoaded", () => {
    if (document.querySelector(".review-mode-ribbon")) return;

    const ribbon = document.createElement("aside");
    ribbon.className = "review-mode-ribbon";
    ribbon.setAttribute("aria-label", "Review build status");
    ribbon.innerHTML = `
      <span>Review build · integrated rehearsal · no live calls or writes</span>
      <button type="button" aria-expanded="false" aria-controls="review-mode-guide">Review guide</button>
    `;

    const guide = document.createElement("section");
    guide.className = "review-mode-guide";
    guide.id = "review-mode-guide";
    guide.hidden = true;
    guide.innerHTML = `
      <h2>Usable Administration tool review</h2>
      <p>This is the real Agent Josh product shell and schema-driven tool runtime, using controlled rehearsal responses instead of a live tenant.</p>
      <ol>
        <li>Open <strong>Tools</strong> in the left navigation.</li>
        <li>Choose <strong>ONESOURCE Administration</strong>.</li>
        <li>Find a read operation such as <strong>Get a client</strong> and select <strong>Open tool</strong>.</li>
        <li>Use the client choice loaded through the collection API.</li>
        <li>Run the read, inspect the rendered result, then open <strong>Activity</strong> to see the canonical method, path and audit record.</li>
      </ol>
    `;

    const button = ribbon.querySelector("button");
    button.addEventListener("click", () => {
      const open = guide.hidden;
      guide.hidden = !open;
      button.setAttribute("aria-expanded", String(open));
      button.textContent = open ? "Hide guide" : "Review guide";
    });

    document.body.append(guide, ribbon);
  });
})();
