document.addEventListener('click', function (e) {
    const wrapperSelector = '.nav-user-wrapper';
    const toggleSelector = '.nav-user-toggle';

    const wrappers = document.querySelectorAll(wrapperSelector);

    // If click is on a toggle or inside it
    const toggle = e.target.closest(toggleSelector);
    if (toggle) {
        const wrapper = toggle.closest(wrapperSelector);
        if (!wrapper) return;

        const isOpen = wrapper.classList.contains('open');
        wrappers.forEach(w => w.classList.remove('open'));
        if (!isOpen) {
            wrapper.classList.add('open');
        }
        return;
    }

    // Click outside: close all
    const insideWrapper = e.target.closest(wrapperSelector);
    if (!insideWrapper) {
        wrappers.forEach(w => w.classList.remove('open'));
    }
});
