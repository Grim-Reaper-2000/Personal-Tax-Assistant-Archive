(() => {
  "use strict";

  document.addEventListener("DOMContentLoaded", () => {
    if (document.querySelector(".review-mode-ribbon")) return;

    const ribbon = document.createElement("aside");
    ribbon.className = "review-mode-ribbon";
    ribbon.setAttribute("aria-label", "Review build status");
    ribbon.innerHTML = `
      <span>Review build · real reads only · unavailable unless connected</span>
      <button type="button" aria-expanded="false" aria-controls="review-mode-guide">Review guide</button>
    `;

    const guide = document.createElement("section");
    guide.className = "review-mode-guide";
    guide.id = "review-mode-guide";
    guide.hidden = true;
    guide.innerHTML = `
      <h2>Usable Administration tool review</h2>
      <p>This review has no sample-data fallback. A tool can run only through an existing live HighQ or ONESOURCE Administration read provider; otherwise the screen explains what is missing.</p>
      <ol>
        <li>Search or expand a product in the tool library.</li>
        <li>Select a tool title to see what it does, whether it can run, and what it still needs.</li>
        <li>For an available read, complete only the business information requested.</li>
        <li>Run it to call the real API and review the result and Audit Trail.</li>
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
