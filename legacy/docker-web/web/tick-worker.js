// Workers aren't throttled like background tabs, so the timer stays on time when the tab is hidden.
setInterval(() => postMessage(0), 250);
