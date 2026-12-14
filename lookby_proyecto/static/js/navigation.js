(function () {
    'use strict';

    var navbar = document.querySelector('.navbar');
    var button = document.querySelector('.menu-toggle');
    var panel = document.getElementById('nav-panel');

    if (!navbar || !button || !panel) {
        return;
    }

    navbar.classList.add('has-menu');

    function setMenuOpen(open) {
        navbar.classList.toggle('is-open', open);
        button.setAttribute('aria-expanded', String(open));
        button.setAttribute(
            'aria-label',
            open ? 'Cerrar menú de navegación' : 'Abrir menú de navegación'
        );
    }

    button.addEventListener('click', function () {
        setMenuOpen(button.getAttribute('aria-expanded') !== 'true');
    });

    document.addEventListener('click', function (event) {
        if (!navbar.contains(event.target)) {
            setMenuOpen(false);
        }
    });

    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape' && navbar.classList.contains('is-open')) {
            setMenuOpen(false);
            button.focus();
        }
    });

    panel.addEventListener('click', function (event) {
        if (event.target.closest('a')) {
            setMenuOpen(false);
        }
    });
}());
