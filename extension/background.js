// background.js — runs behind the scenes in Chrome
// Its only job here: open the side panel when you click the extension icon

chrome.action.onClicked.addListener((tab) => {
  chrome.sidePanel.open({ windowId: tab.windowId });
});

// Allow the panel to open on any page
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true });
