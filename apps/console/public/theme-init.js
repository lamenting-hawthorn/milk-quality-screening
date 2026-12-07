// Set the theme before first paint, so the page does not flash.
// This file is a separate script because the Content Security Policy blocks inline scripts.
;(function () {
  try {
    var pref = localStorage.getItem('console.theme') || 'dark'
    var dark = pref === 'dark' || (pref === 'system' && matchMedia('(prefers-color-scheme: dark)').matches)
    document.documentElement.classList.toggle('dark', dark)
  } catch {
    document.documentElement.classList.add('dark')
  }
})()
