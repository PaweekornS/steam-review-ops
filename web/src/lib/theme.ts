export const THEME_KEY = "theme";

/** Inlined in <head> so a saved choice applies before first paint, with no flash. */
export const themeScript = `try{var t=localStorage.getItem("${THEME_KEY}");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}`;
