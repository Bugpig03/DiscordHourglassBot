/* Néo Arène: the top bar gets its background back only once the page has scrolled. */
(function () {
    const header = document.querySelector('.app-header');
    if (!header) return;
    const update = function () { header.classList.toggle('is-scrolled', window.scrollY > 4); };
    window.addEventListener('scroll', update, { passive: true });
    update();
})();
