// Adds hand control to the Jarvis page when it's opened through this PC (http://localhost:8765).
// Hand control runs in its own frame, so the two pages can't get in each other's way.
(() => {
  const bar = document.querySelector(".console .bar"), group = bar && bar.querySelector(".grp");
  if (!group) return;
  const css = document.createElement("style");
  css.textContent = `
    #handPanel{flex:2.2 1 0;min-height:300px;display:flex;border-bottom:1px solid var(--line)}
    #handPanel iframe{flex:1;width:100%;border:0;background:var(--bg)}
    .console.hand .chips{display:none}
    .console.hand .log{min-height:90px}`;
  document.head.append(css);
  const button = document.createElement("button");
  button.className = "toggle"; button.type = "button"; button.id = "handBtn"; button.textContent = "Hand control";
  button.setAttribute("aria-pressed", "false");
  group.prepend(button);

  let panel = null;
  const remember = on => { try { sessionStorage.setItem("handPanel", on ? "on" : ""); if (!on) sessionStorage.setItem("camera", ""); } catch (e) { /* it just won't be remembered */ } };
  const stopHand = () => { if (panel) panel.firstChild.contentWindow.postMessage("stop hand arm", location.origin); };
  function open() {
    if (panel) return;
    panel = document.createElement("div"); panel.id = "handPanel";
    const frame = document.createElement("iframe");
    frame.src = "/hand"; frame.title = "Hand control"; frame.allow = "camera";
    panel.append(frame);
    bar.after(panel);
    document.getElementById("console").classList.add("hand");
    button.setAttribute("aria-pressed", "true"); button.textContent = "Close hand control";
    remember(true);
  }
  function close() {                       // removing the frame turns off its camera and its link to the arm
    if (!panel) return;
    stopHand();
    remember(false);
    panel.remove(); panel = null;
    document.getElementById("console").classList.remove("hand");
    button.setAttribute("aria-pressed", "false"); button.textContent = "Hand control";
  }
  button.onclick = () => (panel ? close() : open());

  // Jarvis's own Stop buttons and Esc also stop hand control.
  for (const id of ["stopArm", "rbStop"]) document.getElementById(id)?.addEventListener("click", stopHand, true);
  addEventListener("keydown", e => { if (e.key === "Escape") stopHand(); });

  // "Open hand control" and "close hand control" also work as a typed message. They never start the arm.
  document.getElementById("form")?.addEventListener("submit", e => {
    const box = document.getElementById("input"), said = /^\s*(?:jarvis,?\s+)?(?:please\s+)?(open|show|close|hide)\s+(?:the\s+)?hand\s+control[.!]?\s*$/i.exec(box.value);
    if (!said) return;
    e.preventDefault(); e.stopImmediatePropagation();
    box.value = "";
    if (/open|show/i.test(said[1])) open(); else close();
  }, true);

  try { if (sessionStorage.getItem("handPanel") === "on") open(); } catch (e) { /* nothing remembered */ }
})();
