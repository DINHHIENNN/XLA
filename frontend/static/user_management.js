document.addEventListener('DOMContentLoaded', () => {
    const backdrop = document.getElementById('userModalBackdrop');
    const titleEl = document.getElementById('userModalTitle');
    const closeBtn = document.getElementById('userModalClose');
    const cancelBtn = document.getElementById('userModalCancel');
    const saveBtn = document.getElementById('userModalSave');
    const form = document.getElementById('userEditForm');

    const usernameInput = document.getElementById('modalUsername');
    const emailInput = document.getElementById('modalEmail');
    const fullNameInput = document.getElementById('modalFullName');
    const roleSelect = document.getElementById('modalRole');
    const statusSelect = document.getElementById('modalStatus');
    const createdInput = document.getElementById('modalCreated');

    function openModal(mode, data) {
        if (!backdrop || !form) return;

        usernameInput.value = data.username || '';
        emailInput.value = data.email || '';
        fullNameInput.value = data.fullName || '';
        roleSelect.value = data.role || 'user';
        statusSelect.value = data.status || 'active';
        createdInput.value = data.created || '';

        const isView = mode === 'view';
        titleEl.textContent = isView ? 'Thông tin người dùng' : 'Chỉnh sửa người dùng';

        emailInput.disabled = isView;
        fullNameInput.disabled = isView;
        roleSelect.disabled = isView;
        statusSelect.disabled = isView;
        saveBtn.style.display = isView ? 'none' : 'inline-block';

        if (!isView) {
            form.action = `/edit_user/${encodeURIComponent(data.id)}`;
        } else {
            form.action = '#';
        }

        backdrop.classList.add('active');
    }

    function closeModal() {
        if (!backdrop) return;
        backdrop.classList.remove('active');
    }

    document.querySelectorAll('.view-user').forEach(btn => {
        btn.addEventListener('click', () => {
            const data = {
                id: btn.getAttribute('data-id'),
                username: btn.getAttribute('data-username'),
                email: btn.getAttribute('data-email'),
                fullName: btn.getAttribute('data-fullname'),
                role: btn.getAttribute('data-role'),
                status: btn.getAttribute('data-status'),
                created: btn.getAttribute('data-created'),
            };
            openModal('view', data);
        });
    });

    document.querySelectorAll('.edit-user').forEach(btn => {
        btn.addEventListener('click', () => {
            const data = {
                id: btn.getAttribute('data-id'),
                username: btn.getAttribute('data-username'),
                email: btn.getAttribute('data-email'),
                fullName: btn.getAttribute('data-fullname'),
                role: btn.getAttribute('data-role'),
                status: btn.getAttribute('data-status'),
                created: btn.getAttribute('data-created'),
            };
            openModal('edit', data);
        });
    });

    if (closeBtn) closeBtn.addEventListener('click', closeModal);
    if (cancelBtn) cancelBtn.addEventListener('click', closeModal);
    if (backdrop) {
        backdrop.addEventListener('click', (e) => {
            if (e.target === backdrop) closeModal();
        });
    }
});
